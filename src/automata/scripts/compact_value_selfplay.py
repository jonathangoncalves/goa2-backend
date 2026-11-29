"""Self-play data for the compact value model (automata.search.compact_value).

Heuristic bots play LONG games over a hero pool (a share of their choices at
random, for variety); at the start of every turn the state's features are
recorded from both teams' view, and every row is labelled with whether that
team won. Shards of .npz files land in --out.

  PYTHONPATH=src python -m automata.scripts.compact_value_selfplay \\
      --out runs/compact-value/data --games 2000 --workers 14
"""

from __future__ import annotations

import argparse
import random
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_POOL = "Min,Wasp,Tigerclaw,Garrus,Brogan,Silverarrow,Swift,Xargatha,Gydion,Misa,Wuk"


class _Explorer:
    """The heuristic, with a share of choices picked at random."""

    def __init__(self, seed: int, epsilon: float) -> None:
        from automata.agents.heuristic_agent import HeuristicAgent

        self._agent = HeuristicAgent(seed=seed)
        self._rng = random.Random(seed ^ 0x5EED)
        self._epsilon = epsilon

    def choose_planning(self, state: Any, hero: Any) -> Any:
        from automata.agents.contracts import PlanningDecision

        if hero.hand and self._rng.random() < self._epsilon:
            return PlanningDecision.commit(self._rng.choice(hero.hand))
        return self._agent.choose_planning(state, hero)

    def choose_input(self, state: Any, request: Any, **kwargs: Any) -> Any:
        from goa2.domain.input import selection_value

        options = list(request.options)
        if (
            options
            and request.request_type.value != "UPGRADE_PHASE"
            and self._rng.random() < self._epsilon
        ):
            return selection_value(self._rng.choice(options))
        return self._agent.choose_input(state, request, **kwargs)


class _TurnRecorder:
    def __init__(self) -> None:
        self.rows: list[np.ndarray] = []
        self.teams: list[str] = []
        self._last: tuple[int, int] | None = None

    def record_decision(self, state: Any, decision: Any) -> None:
        from automata.search.compact_value import state_features
        from goa2.domain.models import TeamColor

        key = (state.round, state.turn)
        if key == self._last:
            return
        self._last = key
        for team in (TeamColor.RED, TeamColor.BLUE):
            self.rows.append(state_features(state, team))
            self.teams.append(team.value)

    def record_outcome(self, **_: Any) -> None:
        pass


def play_one(job: tuple[int, str, int, float, str, int]) -> dict[str, Any] | None:
    seed, pool, size, epsilon, game_type, max_rounds = job
    import torch

    torch.set_num_threads(1)
    from automata.harness.game_runner import DEFAULT_MAP, continue_game
    from goa2.bootstrap import register_all_effects
    from goa2.engine.setup import GameSetup

    register_all_effects()
    heroes = random.Random(seed).sample(pool.split(","), 2 * size)
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=heroes[:size],
        blue_heroes=heroes[size:],
        game_type=game_type,
        seed=seed,
    )
    agents = {
        str(hero.id): _Explorer(seed * 31 + index, epsilon)
        for index, hero in enumerate(h for team in state.teams.values() for h in team.heroes)
    }
    recorder = _TurnRecorder()
    try:
        result = continue_game(state, agents, max_rounds=max_rounds, decision_observer=recorder)
    except Exception as exc:  # an engine error ends this game, not the run
        return {"seed": seed, "error": f"{type(exc).__name__}: {exc}"[:300]}
    if result.winner_side is None or not recorder.rows:
        return {"seed": seed, "error": f"no winner ({result.reason})"}
    return {
        "seed": seed,
        "x": np.stack(recorder.rows),
        "y": np.array([team == result.winner_side for team in recorder.teams], dtype=np.float32),
        "rounds": result.rounds,
        "size": size,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--games", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--formats", default="2v2,3v3")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--epsilon", type=float, default=0.1)
    parser.add_argument("--game-type", default="LONG")
    parser.add_argument("--max-rounds", type=int, default=40)
    parser.add_argument("--first-seed", type=int, default=0)
    parser.add_argument("--shard-games", type=int, default=100)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    sizes = [int(item.split("v")[0]) for item in args.formats.split(",")]
    jobs = [
        (
            args.first_seed + index,
            args.pool,
            sizes[index % len(sizes)],
            args.epsilon,
            args.game_type,
            args.max_rounds,
        )
        for index in range(args.games)
    ]
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    games: list[np.ndarray] = []
    done = failed = shard = 0
    start = time.time()

    def flush() -> None:
        nonlocal shard, xs, ys, games
        if not xs:
            return
        path = args.out / f"shard-{args.first_seed:07d}-{shard:04d}.npz"
        np.savez_compressed(
            path, x=np.concatenate(xs), y=np.concatenate(ys), game=np.concatenate(games)
        )
        shard += 1
        xs, ys, games = [], [], []

    with ProcessPoolExecutor(args.workers, mp_context=get_context("fork")) as pool:
        futures = [pool.submit(play_one, job) for job in jobs]
        for future in as_completed(futures):
            item = future.result()
            if item is None or "error" in item:
                failed += 1
                if item and failed <= 20:
                    print(f"seed {item['seed']}: {item['error']}", flush=True)
                continue
            done += 1
            xs.append(item["x"])
            ys.append(item["y"])
            games.append(np.full(len(item["y"]), item["seed"], dtype=np.int64))
            if done % args.shard_games == 0:
                flush()
                elapsed = time.time() - start
                print(
                    f"{done} games ({failed} without a winner/failed) in {elapsed / 60:.1f} min",
                    flush=True,
                )
    flush()
    print(f"done: {done} games, {failed} skipped, {time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
