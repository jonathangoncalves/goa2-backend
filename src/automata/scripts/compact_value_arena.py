"""Arena: the classic bot with the compact value leaf against the same bot with
the material leaf it uses today.

Games come in pairs on the same seed and heroes with sides swapped, so hero
and side advantages cancel out. Both sides search with the same fixed
simulation budget (no clock), one game per core.

  PYTHONPATH=src python -m automata.scripts.compact_value_arena \\
      --model runs/compact-value/model-v1.npz --pairs 50 --workers 14
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path
from typing import Any

DEFAULT_POOL = "Min,Wasp,Tigerclaw,Garrus,Brogan,Silverarrow,Swift,Xargatha,Gydion,Misa,Wuk"


def _agent(
    seed: int,
    iterations: int,
    leaf: Any,
    *,
    seconds: float | None = None,
    leaf_mode: str = "BOUNDED_CONTINUATION",
    card_rules: bool = True,
    exact_root: bool = False,
) -> Any:
    from automata.agents.heuristic_agent import HeuristicAgent
    from automata.agents.ismcts_agent import ISMCTSAgent
    from automata.search.config import PROD_EVIDENCE_Z, SearchConfig
    from automata.search.continuation import AgentContinuationPolicy
    from automata.search.contracts import LeafMode
    from automata.search.heuristic import HeuristicPrior
    from automata.search.ismcts.strategy import ISMCTSStrategy

    policy = HeuristicAgent(seed=seed, live_hints=True, card_rules=card_rules)
    prior = HeuristicPrior(policy)
    continuation = AgentContinuationPolicy(policy)
    config = SearchConfig(
        iterations=iterations,
        decision_timeout_seconds=seconds,
        seed=seed,
        cutoff_limit=2,
        leaf_mode=LeafMode(leaf_mode),
    )
    strategy = ISMCTSStrategy(
        environment_policy=policy,
        config=config,
        prior=prior,
        leaf_evaluator=leaf,
        continuation_policy=continuation,
        evidence_z=PROD_EVIDENCE_Z,
        root_prior=(
            HeuristicPrior(HeuristicAgent(seed=seed, live_hints=True, exact_cards=True))
            if exact_root
            else None
        ),
    )
    return _FallBack(
        ISMCTSAgent(
            config,
            environment_policy=policy,
            prior=prior,
            leaf_evaluator=leaf,
            continuation_policy=continuation,
            strategy=strategy,
        ),
        policy,
    )


class _FallBack:
    """Like the server: a search that completes no simulation in time falls
    back to the heuristic for that decision."""

    def __init__(self, agent: Any, policy: Any) -> None:
        self._agent = agent
        self._policy = policy
        self.fallbacks = 0

    def choose_planning(self, state: Any, hero: Any, **kwargs: Any) -> Any:
        from automata.search.ismcts.engine import SearchDeadlineExceeded

        try:
            return self._agent.choose_planning(state, hero, **kwargs)
        except SearchDeadlineExceeded:
            self.fallbacks += 1
            return self._policy.choose_planning(state, hero)

    def choose_input(self, state: Any, request: Any, **kwargs: Any) -> Any:
        from automata.search.ismcts.engine import SearchDeadlineExceeded

        try:
            return self._agent.choose_input(state, request, **kwargs)
        except SearchDeadlineExceeded:
            self.fallbacks += 1
            return self._policy.choose_input(state, request, **kwargs)


def play(job: tuple[Any, ...]) -> dict[str, Any]:
    seed, model_is_red, model_path, pool, size, iterations, max_rounds, seconds, model_mode = job
    import torch

    torch.set_num_threads(1)
    from automata.harness.game_runner import DEFAULT_MAP, continue_game
    from automata.search.compact_value import CompactValueLeafEvaluator
    from automata.search.heuristic import HeuristicLeafEvaluator
    from goa2.bootstrap import register_all_effects
    from goa2.domain.models import TeamColor
    from goa2.engine.setup import GameSetup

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
    agents = {}
    for index, hero in enumerate(h for team in state.teams.values() for h in team.heroes):
        if hero.team == model_team:
            agents[str(hero.id)] = _agent(
                seed * 10 + index,
                iterations,
                CompactValueLeafEvaluator(model_path),
                seconds=seconds,
                leaf_mode=model_mode,
            )
        else:
            agents[str(hero.id)] = _agent(
                seed * 10 + index, iterations, HeuristicLeafEvaluator(), seconds=seconds
            )
    started = time.time()
    try:
        result = continue_game(state, agents, max_rounds=max_rounds)
    except Exception as exc:
        return {
            "seed": seed,
            "model_is_red": model_is_red,
            "error": f"{type(exc).__name__}: {exc}"[:300],
        }
    fallbacks = {"model": 0, "material": 0}
    for hero in (h for team in state.teams.values() for h in team.heroes):
        side = "model" if hero.team == model_team else "material"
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
    }


def _wilson(wins: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    z = 1.96
    p = wins / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (centre - half, centre + half)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True)
    parser.add_argument("--pairs", type=int, default=20)
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--iterations", type=int, default=8)
    parser.add_argument(
        "--seconds", type=float, default=None, help="time per decision instead of a fixed budget"
    )
    parser.add_argument(
        "--model-leaf-mode",
        default="BOUNDED_CONTINUATION",
        help="IMMEDIATE evaluates right after each action instead of 2 more rounds",
    )
    parser.add_argument("--format", default="2v2")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--max-rounds", type=int, default=40)
    parser.add_argument("--first-seed", type=int, default=5_000_000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    size = int(args.format.split("v")[0])
    jobs = [
        (
            args.first_seed + pair,
            model_is_red,
            args.model,
            args.pool,
            size,
            args.iterations,
            args.max_rounds,
            args.seconds,
            args.model_leaf_mode,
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
                f" ({100 * low:.0f}-{100 * high:.0f}% at 95%), last {item.get('minutes')} min",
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
