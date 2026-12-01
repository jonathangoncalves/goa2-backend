"""Arena: a Gen1 model's search against today's bot (heuristic search).

Games come in pairs on the same seed and heroes with sides swapped, so hero
and side advantages cancel out. Both sides get the same time per decision
(``--seconds``), one game per core. The model side searches with the learned
prior, continuation and stable value and plays its most robust move; today's
bot is the classic search with live hints and the evidence rule. 3v3 is the
format that decides (the group's default).

Modes: ``full`` (above); ``value`` (today's search, the net values each stable
transition instead of material); ``hybrid`` (today's search and 2-round
heuristic rollout, the net values where the rollout stops, see HybridLeaf);
``fitted`` (no net: today's search with material weighed as fitted on the
games, wave position included, see FittedMaterialLeafEvaluator).

  PYTHONPATH=src python -m automata.scripts.gen1_arena \\
      --model runs/gen1/g0-model --digest <model digest> --pairs 30 --workers 12
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path
from typing import Any

from automata.scripts.compact_value_arena import DEFAULT_POOL, _agent, _FallBack, _wilson


class HybridLeaf:
    """Leaf for today's BOUNDED search: wherever the 2-round heuristic rollout
    stops, the same heuristic plays on to the next stable boundary (usually
    just the rest of planning) and the Gen1 net values that position. The net
    was trained only on stable boundaries, so it never sees a mid-step state."""

    recipe_id = "bounded-then-stable-learned-value-v1"

    def __init__(self, runtime: Any, policy: Any) -> None:
        from automata.search.continuation import AgentContinuationPolicy
        from automata.search.learned import LearnedStableValueEvaluator

        self._value = LearnedStableValueEvaluator(runtime)
        self._policy = policy
        self._continuation = AgentContinuationPolicy(policy)

    def evaluate(self, context: Any, state: Any) -> Any:
        from dataclasses import replace

        from automata.runtime.clone import clone_state
        from automata.runtime.value_boundary import detect_stable_value_boundary
        from automata.search.contracts import LeafEvaluation, StableValueContext

        # ponytail: borrows the engine's private simulator; promote a public
        # "advance to stable boundary" helper if this mode graduates.
        from automata.search.ismcts.engine import _Simulator, legal_keys, terminal_reward

        boundary = detect_stable_value_boundary(state)
        if boundary is None:
            state = clone_state(state)  # the leaf state stays as the search left it
            decision = context.decision
            if decision.hero is not None:
                decision = replace(decision, hero=state.get_hero(decision.hero.id))
            context = context.for_decision(decision, owner_id=context.current_owner_id)
            legal = tuple(legal_keys(decision))
            key = self._continuation.choose(context, state, decision, legal) if legal else None
            sim = _Simulator(
                state, context.perspective_team, self._policy, owned_hero_ids=frozenset()
            )
            reached, boundary = sim.apply_stable_transition_root(
                decision, key, continuation_policy=self._continuation, context=context
            )
            if reached.is_terminal:
                won = terminal_reward(reached.winner, context.perspective_team, state=state)
                return LeafEvaluation(value=2.0 * won - 1.0)
        return self._value.evaluate_stable_value(
            StableValueContext(context.root_viewer_id, context.perspective_team, boundary), state
        )


def _gen1_agent(seed: int, runtime: Any, *, iterations: int, seconds: float | None) -> Any:
    from automata.agents.heuristic_agent import HeuristicAgent
    from automata.agents.ismcts_agent import ISMCTSAgent
    from automata.search.config import SearchConfig
    from automata.search.continuation import PriorSamplingContinuationPolicy
    from automata.search.contracts import LeafMode
    from automata.search.ismcts.strategy import ISMCTSStrategy
    from automata.search.learned import LearnedSearchPolicy, LearnedStableValueEvaluator

    environment = HeuristicAgent(seed=seed)
    prior = LearnedSearchPolicy(runtime)
    continuation = PriorSamplingContinuationPolicy(prior)
    leaf: Any = LearnedStableValueEvaluator(runtime)  # a stable-value leaf, as in generation
    config = SearchConfig(
        iterations=iterations,
        decision_timeout_seconds=seconds,
        seed=seed,
        leaf_mode=LeafMode.STABLE_TRANSITION,
    )
    strategy = ISMCTSStrategy(
        environment_policy=environment,
        config=config,
        prior=prior,
        leaf_evaluator=leaf,
        continuation_policy=continuation,
    )
    return _FallBack(
        ISMCTSAgent(
            config,
            environment_policy=environment,
            prior=prior,
            leaf_evaluator=leaf,
            continuation_policy=continuation,
            strategy=strategy,
        ),
        environment,
    )


def _runtime(model: str, digest: str, heroes: list[str]) -> Any:
    from automata.models.shared_encoder.gen1_runtime import Gen1SharedEncoderRuntime
    from automata.training.native_gen1 import (
        current_gen1_runtime_requirements,
        load_current_gen1_parent_artifact,
    )

    loaded = load_current_gen1_parent_artifact(model, expected_model_digest=digest)
    return Gen1SharedEncoderRuntime(
        model=loaded.model,
        decision_schema=loaded.decision_schema,
        stable_value_schema=loaded.stable_value_schema,
        requirements=current_gen1_runtime_requirements(
            heroes=tuple(heroes), map_id="forgotten_island", game_type="LONG"
        ),
        supported_heroes=loaded.manifest.supported_heroes,
        supported_maps=loaded.manifest.supported_maps,
        supported_game_types=loaded.manifest.supported_game_types,
        device="cpu",
    )


class _ReplayObserver:
    """Writes the game in the server's replay format, so the game's replay
    viewer (``/replay/<id>``) can show it. Inputs are not marked automatic:
    the harness, unlike the live server, does not freeze rollback first."""

    def __init__(self, game_id: str, setup: dict[str, Any]) -> None:
        from goa2.server.replay import create_replay_recorder

        self.recorder = create_replay_recorder(game_id)
        self.recorder.record_setup(**setup)

    def record_decision(self, state: Any, decision: Any) -> None:
        from automata.runtime.driver import DecisionKind

        rec, hero, r, t = self.recorder, str(decision.hero_id), state.round, state.turn
        if decision.kind is DecisionKind.PLANNING:
            plan = decision.planning
            if plan.card is not None:
                rec.record_commit(hero, plan.card.id, r, t)
            elif plan.kind.value == "FINISH":
                rec.record_finish_planning(hero, r, t)
            else:
                rec.record_pass(hero, r, t)
        else:
            rec.record_input(hero, decision.selection, r, t)

    def record_outcome(self, **_: Any) -> None:
        pass


def play(job: tuple[Any, ...]) -> dict[str, Any]:
    seed, model_is_red, model, digest, pool, size, iterations, seconds, max_rounds, mode = job
    import torch

    torch.set_num_threads(1)
    from automata.harness.game_runner import DEFAULT_MAP, continue_game
    from automata.runtime.effects import register_all_effects
    from automata.search.heuristic import HeuristicLeafEvaluator
    from goa2.domain.models import TeamColor
    from goa2.engine.setup import GameSetup

    # Every hero module, test fixtures included: the canonical Gen1 scope counts them.
    register_all_effects()
    heroes = random.Random(seed).sample(pool.split(","), 2 * size)
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=heroes[:size],
        blue_heroes=heroes[size:],
        game_type="LONG",
        seed=seed,
    )
    model_team = TeamColor.RED if model_is_red else TeamColor.BLUE
    runtime = None if mode == "fitted" else _runtime(model, digest, heroes)
    agents = {}
    for index, hero in enumerate(h for team in state.teams.values() for h in team.heroes):
        if hero.team == model_team and mode == "value":
            # Today's search, with only the position judgement swapped for the net.
            from automata.search.learned import LearnedStableValueEvaluator

            agents[str(hero.id)] = _agent(
                seed * 10 + index,
                iterations,
                LearnedStableValueEvaluator(runtime),
                seconds=seconds,
                leaf_mode="STABLE_TRANSITION",
            )
        elif hero.team == model_team and mode == "fitted":
            from automata.search.heuristic import FittedMaterialLeafEvaluator

            agents[str(hero.id)] = _agent(
                seed * 10 + index, iterations, FittedMaterialLeafEvaluator(), seconds=seconds
            )
        elif hero.team == model_team and mode == "hybrid":
            from automata.agents.heuristic_agent import HeuristicAgent

            leaf_policy = HeuristicAgent(seed=seed * 10 + index, live_hints=True)
            agents[str(hero.id)] = _agent(
                seed * 10 + index, iterations, HybridLeaf(runtime, leaf_policy), seconds=seconds
            )
        elif hero.team == model_team:
            agents[str(hero.id)] = _gen1_agent(
                seed * 10 + index, runtime, iterations=iterations, seconds=seconds
            )
        else:
            agents[str(hero.id)] = _agent(
                seed * 10 + index, iterations, HeuristicLeafEvaluator(), seconds=seconds
            )
    replay_id = hashlib.sha1(
        f"arena:{digest}:{mode}:{seconds}:{seed}:{model_is_red}".encode()
    ).hexdigest()[:12]
    names = {
        str(hero.id): ("Nota nova" if mode == "fitted" else "Rede")
        if hero.team == model_team
        else "Bot de hoje"
        for team in state.teams.values()
        for hero in team.heroes
    }
    observer = _ReplayObserver(
        replay_id,
        {
            "map_name": Path(DEFAULT_MAP).stem,
            "red_heroes": heroes[:size],
            "blue_heroes": heroes[size:],
            "game_type": "LONG",
            "cheats": False,
            "seed": seed,
            "player_names": names,
        },
    )
    started = time.time()
    try:
        result = continue_game(state, agents, max_rounds=max_rounds, decision_observer=observer)
    except Exception as exc:
        return {
            "seed": seed,
            "model_is_red": model_is_red,
            "replay": replay_id,
            "error": f"{type(exc).__name__}: {exc}"[:300],
        }
    fallbacks = {"model": 0, "today": 0}
    for hero in (h for team in state.teams.values() for h in team.heroes):
        side = "model" if hero.team == model_team else "today"
        fallbacks[side] += agents[str(hero.id)].fallbacks
    return {
        "seed": seed,
        "model_is_red": model_is_red,
        "fallbacks": fallbacks,
        "heroes": heroes,
        "winner": result.winner_side,
        "model_won": None if result.winner_side is None else result.winner_side == model_team.value,
        "rounds": result.rounds,
        "minutes": round((time.time() - started) / 60, 1),
        "replay": replay_id,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", help="not needed with --mode fitted")
    parser.add_argument("--digest")
    parser.add_argument("--pairs", type=int, default=30)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--iterations", type=int, default=200, help="cap; time usually binds")
    parser.add_argument("--seconds", type=float, default=3.0, help="per decision, both sides")
    parser.add_argument("--format", default="3v3")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--max-rounds", type=int, default=40)
    parser.add_argument("--first-seed", type=int, default=6_000_000)
    parser.add_argument(
        "--mode",
        choices=("full", "value", "hybrid", "fitted"),
        default="full",
        help="full: the net guides the whole search; value: today's search, net only judges"
        " positions; hybrid: today's search and rollout, net judges where the rollout stops;"
        " fitted: no net, today's search with the material fitted on the games",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.mode != "fitted" and not (args.model and args.digest):
        parser.error("--model and --digest are required unless --mode fitted")

    size = int(args.format.split("v")[0])
    jobs = [
        (
            args.first_seed + pair,
            model_is_red,
            args.model,
            args.digest,
            args.pool,
            size,
            args.iterations,
            args.seconds,
            args.max_rounds,
            args.mode,
        )
        for pair in range(args.pairs)
        for model_is_red in (True, False)
    ]
    results: list[dict[str, Any]] = []
    with ProcessPoolExecutor(args.workers, mp_context=get_context("fork")) as pool:
        for future in as_completed([pool.submit(play, job) for job in jobs]):
            item = future.result()
            results.append(item)
            decided = [r for r in results if r.get("model_won") is not None]
            wins = sum(r["model_won"] for r in decided)
            low, high = _wilson(wins, len(decided))
            print(
                f"{len(results)}/{len(jobs)} games: model won {wins}/{len(decided)}"
                f" ({100 * low:.0f}-{100 * high:.0f}% at 95%), last {item.get('minutes')} min"
                f"{' ERROR ' + item['error'] if 'error' in item else ''}",
                flush=True,
            )
            args.out.write_text(json.dumps(results, indent=1))
    decided = [r for r in results if r.get("model_won") is not None]
    wins = sum(r["model_won"] for r in decided)
    low, high = _wilson(wins, len(decided))
    print(
        json.dumps(
            {
                "games": len(results),
                "decided": len(decided),
                "model_wins": wins,
                "model_win_rate": round(wins / len(decided), 3) if decided else None,
                "ci95": [round(low, 3), round(high, 3)],
                "errors": [r["error"] for r in results if "error" in r][:5],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
