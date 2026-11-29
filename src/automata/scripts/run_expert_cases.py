"""Expert cases: situations where a good player knows the right play.

Each case puts the live classic bot (the server's ISMCTS build, search
workers from ``GOA2_SEARCH_WORKERS``) in one situation and checks its choice
against what a good player does. The cases never steer the bot; they measure
it, so a heuristic change or a training generation can be judged without a
40-minute game.

Run from the backend root (PYTHONPATH=src):
  python -m automata.scripts.run_expert_cases [--repeats 3] [--agent ismcts|heuristic]

Add a case when a game shows a play worth checking.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from automata.agents.contracts import Agent, PlanningDecision
from automata.agents.heuristic_agent import HeuristicAgent
from automata.harness.game_runner import DEFAULT_MAP, continue_game
from goa2.domain.input import InputRequest
from goa2.domain.models import TeamColor
from goa2.domain.models.unit import Hero
from goa2.domain.state import GameState
from goa2.engine.setup import GameSetup


@dataclass(frozen=True)
class ExpertCase:
    name: str
    source: str  # who said so, and when
    red: tuple[str, ...]  # the tested hero is red[0]
    blue: tuple[str, ...]
    decision: str  # "CARD" (a planning decision) or an input request type
    expected: frozenset[str]  # acceptable card ids or option ids; empty: any not in wrong
    # hero name -> card id it commits first; the tested hero's next decision
    # of the case's kind is the one checked
    forced_cards: dict[str, str] = field(default_factory=dict)
    wrong: frozenset[str] = frozenset()
    # action the tested hero picks on its card before the checked decision
    forced_action: str | None = None

    def hit(self, choice: str) -> bool:
        return choice in self.expected if self.expected else choice not in self.wrong


_POOL_RED = ("Brogan", "Wuk")
_POOL_BLUE = ("Xargatha", "Garrus", "Min")
_SOURCE_R1 = "Jonathan, 28/11/2026: na R1T1 estes heróis querem a prateada"
_SOURCE_GOLD = "Jonathan, 28/11/2026: jogou a dourada na R1T1, faça viagem rápida com ela"
_SOURCE_GAME = "Jonathan, partida 1482a06e4167 (28/11/2026)"

CASES: tuple[ExpertCase, ...] = (
    ExpertCase(
        "Gydion R1T1: prateada (prepara o livro de magias)",
        _SOURCE_R1,
        ("Gydion", *_POOL_RED),
        _POOL_BLUE,
        "CARD",
        frozenset({"prepare_spells"}),
    ),
    ExpertCase(
        "Snorri R1T1: prateada (runas)",
        _SOURCE_R1,
        ("Snorri", *_POOL_RED),
        _POOL_BLUE,
        "CARD",
        frozenset({"inscribe_the_runes"}),
    ),
    ExpertCase(
        "Silverarrow R1T1: prateada (viagem rápida pela habilidade)",
        _SOURCE_R1,
        ("Silverarrow", *_POOL_RED),
        _POOL_BLUE,
        "CARD",
        frozenset({"trailblazer"}),
    ),
    ExpertCase(
        "Ignatia R1T1: prateada (escolhe o lado da moeda)",
        _SOURCE_R1,
        ("Ignatia", *_POOL_RED),
        _POOL_BLUE,
        "CARD",
        frozenset({"equilibrium"}),
    ),
    ExpertCase(
        "Tigerclaw com a dourada na R1T1: viagem rápida",
        _SOURCE_GOLD,
        ("Tigerclaw", *_POOL_RED),
        _POOL_BLUE,
        "CHOOSE_ACTION",
        frozenset({"FAST_TRAVEL"}),
        forced_cards={"Tigerclaw": "blink_strike"},
    ),
    ExpertCase(
        "Silverarrow com a dourada na R1T1: viagem rápida, não ataque sem alvo",
        _SOURCE_GOLD,
        ("Silverarrow", *_POOL_RED),
        _POOL_BLUE,
        "CHOOSE_ACTION",
        frozenset({"FAST_TRAVEL"}),
        forced_cards={"Silverarrow": "shoot_and_scoot"},
    ),
    ExpertCase(
        "Wuk R1T1: sai da base, não usa a prateada (mudas) lá",
        _SOURCE_GAME + ": pôs os tokens sem sair da base",
        ("Wuk", "Brogan", "Gydion"),
        _POOL_BLUE,
        "CARD",
        frozenset({"toss_away", "gifts_of_nature"}),
    ),
    ExpertCase(
        "Wuk com a verde na R1T1: anda ou faz viagem rápida, não usa a habilidade na base",
        _SOURCE_GAME + ": usou a habilidade na base",
        ("Wuk", "Brogan", "Gydion"),
        _POOL_BLUE,
        "CHOOSE_ACTION",
        frozenset({"FAST_TRAVEL", "MOVEMENT"}),
        forced_cards={"Wuk": "toss_away"},
    ),
    ExpertCase(
        "Silverarrow R1T2, depois da prateada: não gasta carta de ataque para andar",
        _SOURCE_GAME + ": usou as cartas de ataque nos primeiros turnos",
        ("Silverarrow", *_POOL_RED),
        _POOL_BLUE,
        "CARD",
        frozenset({"grasping_roots", "disorient"}),
        forced_cards={"Silverarrow": "trailblazer"},
    ),
    ExpertCase(
        "Wasp R1T1, saindo da base: escolhe um destino, não pula",
        "Jonathan, partida 76c6daf1fb4c: a Wasp ficou na base duas rodadas (pulava o destino)",
        ("Wasp", *_POOL_RED),
        _POOL_BLUE,
        "SELECT_HEX",
        frozenset(),
        forced_cards={"Wasp": "stop_projectiles"},
        wrong=frozenset({"SKIP", "None"}),
        forced_action="FAST_TRAVEL",
    ),
)


class _Captured(Exception):
    def __init__(self, choice: str) -> None:
        self.choice = choice


class _Probe:
    """The tested hero: plays forced cards, otherwise the heuristic, until the
    case's decision, which the bot under test answers."""

    def __init__(self, case: ExpertCase, bot: Agent, seed: int) -> None:
        self._case = case
        self._bot = bot
        self._fallback = HeuristicAgent(seed=seed)
        self._forced_done = False

    def choose_planning(self, state: GameState, hero: Hero, **kwargs: Any) -> PlanningDecision:
        forced = self._case.forced_cards.get(hero.name)
        if forced is not None and not self._forced_done:
            self._forced_done = True
            return PlanningDecision.commit(next(c for c in hero.hand if c.id == forced))
        if self._case.decision == "CARD":
            decision = self._bot.choose_planning(state, hero, **kwargs)
            raise _Captured(decision.card.id if decision.card is not None else str(decision.kind))
        return self._fallback.choose_planning(state, hero)

    def choose_input(self, state: GameState, request: InputRequest, **kwargs: Any) -> Any:
        action = self._case.forced_action
        if (
            action is not None
            and request.request_type.value == "CHOOSE_ACTION"
            and any(option.id == action for option in request.options)
        ):
            return action
        if request.request_type.value == self._case.decision:
            raise _Captured(str(self._bot.choose_input(state, request, **kwargs)))
        return self._fallback.choose_input(state, request, **kwargs)


def _bot(kind: str, seed: int) -> Agent:
    if kind == "heuristic":
        # The heuristic live bots use (agent_for_spec, kind="heuristic").
        return HeuristicAgent(seed=seed, live_hints=True)
    from goa2.server.bot_factory import agent_for_spec
    from goa2.server.bot_models import BotSpec

    return agent_for_spec(BotSpec(kind="ismcts"), seed=seed)


def run_case(case: ExpertCase, *, kind: str, repeat: int) -> str:
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=list(case.red),
        blue_heroes=list(case.blue),
        game_type="LONG",
        seed=repeat,
    )
    tested = next(h for h in state.teams[TeamColor.RED].heroes if h.name == case.red[0])
    agents: dict[str, Any] = {}
    for index, hero in enumerate(h for team in state.teams.values() for h in team.heroes):
        seed = 1000 * repeat + index
        if hero.id == tested.id:
            agents[str(hero.id)] = _Probe(case, _bot(kind, seed), seed)
        elif hero.name in case.forced_cards:
            agents[str(hero.id)] = _Probe(case, HeuristicAgent(seed=seed), seed)
        else:
            agents[str(hero.id)] = HeuristicAgent(seed=seed)
    try:
        continue_game(state, agents, max_rounds=1)
    except _Captured as captured:
        return captured.choice
    return "<decision not reached>"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--agent", choices=("ismcts", "heuristic"), default="ismcts")
    parser.add_argument("--json", help="also write the results here")
    args = parser.parse_args(argv)

    from goa2.bootstrap import register_all_effects

    register_all_effects()
    workers = os.environ.get("GOA2_SEARCH_WORKERS", "1")
    print(f"agent={args.agent} search workers={workers} repeats={args.repeats}")
    if args.agent == "ismcts" and int(workers) > 1:
        from automata.search.ismcts.root_parallel import prewarm_search_pool

        prewarm_search_pool()

    results = []
    hits_total = 0
    for case in CASES:
        choices = [run_case(case, kind=args.agent, repeat=r) for r in range(args.repeats)]
        hits = sum(case.hit(choice) for choice in choices)
        hits_total += hits
        results.append({"case": case.name, "hits": hits, "choices": choices})
        print(f"{hits}/{args.repeats}  {case.name}  -> {', '.join(choices)}")
    total = len(CASES) * args.repeats
    print(f"total: {hits_total}/{total} ({100 * hits_total / total:.0f}%)")
    if args.json:
        with open(args.json, "w") as handle:
            json.dump({"agent": args.agent, "results": results}, handle, indent=2)

    if args.agent == "ismcts" and int(workers) > 1:
        from automata.search.ismcts.root_parallel import shutdown_search_pool

        shutdown_search_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
