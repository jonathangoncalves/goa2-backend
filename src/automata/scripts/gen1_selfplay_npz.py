"""Play Gen1 self-play games over a hero pool and record them as npz tensor chunks.

Moves are sampled from the search visits only in the first round
(``--explore-rounds``), then the best move is played: sampling every move
made games drag to ~20 rounds where real ones end by ~10.

Each game draws its heroes from the pool and its format from ``--formats``,
which cycles (``3v3,3v3,2v2``: two 3v3 for every 2v2, the group's mix). Games
land in ``<out>/train/`` and ``<out>/validation/`` (held-out seeds); a game
already there is skipped, so a run can be resumed. Without ``--parent`` the
teacher is the heuristic search; with it, the parent model guides the search.

With ``--teacher-model``, policy rows come from move values instead of visits
(see automata.training.move_value_teacher): on ``--teacher-fraction`` of the
roots with 2..8 choices an expensive search scores every option, and only
those roots are recorded for the policy. Value rows are unchanged.

Example:
    PYTHONPATH=src .venv/bin/python -m automata.scripts.gen1_selfplay_npz \\
        --out runs/gen1/g0 --games 300 --validation-games 30 --workers 14
"""

from __future__ import annotations

import argparse
import random
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

from automata.scripts.run_native_pool import (
    DEFAULT_POOL,
    TRAINING_SEEDS,
    VALIDATION_SEEDS,
    _source_identity,
)
from automata.search.config import SearchConfig, with_learned_root
from automata.search.contracts import LeafMode
from automata.training.move_value_teacher import MoveValueTeacherSpec
from automata.training.native_generation import (
    NativeGenerationConfig,
    NativeGenerationGame,
    generate_heuristic_npz_game,
    generate_npz_game,
)
from automata.training.native_splits import NativeSeedRange, NativeSplitConfig

_Job = tuple[
    NativeGenerationGame,
    NativeGenerationConfig,
    Path,
    str | None,
    MoveValueTeacherSpec | None,
    bool,
]


def _play(job: _Job) -> str:
    import torch

    from automata.runtime.effects import register_all_effects

    torch.set_num_threads(1)
    # Every hero module, test fixtures included: the canonical Gen1 scope counts them.
    register_all_effects()
    game, config, directory, parent, teacher, heuristic = job
    started = time.perf_counter()
    meta = {
        "red": list(game.red_composition),
        "blue": list(game.blue_composition),
        "split": game.seed_purpose,
        "world_seed": game.world_seed,
    }
    if heuristic:
        outcome = generate_heuristic_npz_game(
            game,
            directory,
            generation_id=config.generation_id,
            source_revision=config.source_revision,
            dirty_tree_hash=config.dirty_tree_hash,
            meta=meta,
            max_rounds=config.max_rounds or 40,
        )
    else:
        outcome = generate_npz_game(
            game, config, directory, parent_artifact_path=parent, meta=meta, teacher=teacher
        ).outcome
    return (
        f"{directory.parent.name}/{directory.name}: {outcome.reason} "
        f"{outcome.winner_side or '-'} in {outcome.rounds} rounds, "
        f"{(time.perf_counter() - started) / 60:.1f} min"
    )


def _games(args: argparse.Namespace) -> list[tuple[NativeGenerationGame, Path]]:
    pool = [hero.strip() for hero in args.pool.split(",") if hero.strip()]
    formats = [int(item.split("v")[0]) for item in args.formats.split(",")]
    if any(2 * size > len(pool) for size in formats):
        raise SystemExit("the pool needs at least twice as many heroes as the biggest team")
    planned = [(TRAINING_SEEDS[0] + args.first_seed + i, "training") for i in range(args.games)]
    planned += [
        (VALIDATION_SEEDS[0] + args.first_seed + i, "validation")
        for i in range(args.validation_games)
    ]
    out = []
    for index, (seed, purpose) in enumerate(planned):
        size = formats[index % len(formats)]
        heroes = random.Random(f"{args.namespace}:{seed}").sample(pool, 2 * size)
        game = NativeGenerationGame(
            world_seed=seed,
            seed_purpose=purpose,  # type: ignore[arg-type]
            map_id="forgotten_island",
            game_type=args.game_type,
            red_composition=tuple(heroes[:size]),
            blue_composition=tuple(heroes[size:]),
        )
        split = "train" if purpose == "training" else "validation"
        out.append((game, args.out / split / f"{seed:07d}-{size}v{size}"))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--games", type=int, default=100, help="training games")
    parser.add_argument("--validation-games", type=int, default=10)
    parser.add_argument("--first-seed", type=int, default=0, help="offset into both seed ranges")
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--iterations", type=int, default=32, help="simulations per decision")
    parser.add_argument("--formats", default="3v3,3v3,2v2")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--game-type", default="LONG", choices=("LONG", "QUICK"))
    parser.add_argument("--max-rounds", type=int, default=40)
    parser.add_argument(
        "--explore-rounds",
        type=int,
        default=1,
        help="sample moves from the visits only up to this round, then play the best (0: always)",
    )
    parser.add_argument("--namespace", default="gen1-npz-v1")
    parser.add_argument(
        "--hybrid",
        action="store_true",
        help="degrau 2 by the arena's hybrid (rule-of-thumb search and 2-round rollout, the "
        "parent net judging where it stops); policy rows = the move it plays",
    )
    parser.add_argument(
        "--heuristic",
        action="store_true",
        help="degrau 1: heuristic vs heuristic, policy rows = the heuristic's pick, no search",
    )
    parser.add_argument("--parent", help="Gen1 artifact that guides the search")
    parser.add_argument("--parent-digest", help="its model digest (required with --parent)")
    parser.add_argument("--teacher-model", help="Gen1 artifact whose value scores moves")
    parser.add_argument("--teacher-digest", help="its model digest (required with it)")
    parser.add_argument("--teacher-fraction", type=float, default=0.1)
    parser.add_argument("--teacher-sims", type=int, default=4, help="simulations per option")
    parser.add_argument("--teacher-beta", type=float, help="target = softmax(beta * win chance)")
    parser.add_argument(
        "--teacher-paired",
        action="store_true",
        help="score every option on the same sampled hidden cards and seeds (less noise)",
    )
    args = parser.parse_args()
    if bool(args.parent) != bool(args.parent_digest):
        raise SystemExit("--parent and --parent-digest go together")
    teacher = None
    if args.teacher_model:
        if not args.teacher_digest or args.teacher_beta is None:
            raise SystemExit("--teacher-model needs --teacher-digest and --teacher-beta")
        teacher = MoveValueTeacherSpec(
            model_path=args.teacher_model,
            model_digest=args.teacher_digest,
            fraction=args.teacher_fraction,
            sims_per_option=args.teacher_sims,
            beta=args.teacher_beta,
            paired=args.teacher_paired,
        )

    split = NativeSplitConfig(
        namespace=args.namespace,
        salt="v1",
        validation_fraction=0.2,
        seed_ranges=(
            NativeSeedRange(purpose="training", start=TRAINING_SEEDS[0], stop=TRAINING_SEEDS[1]),
            NativeSeedRange(
                purpose="validation", start=VALIDATION_SEEDS[0], stop=VALIDATION_SEEDS[1]
            ),
        ),
    )
    revision, dirty = _source_identity()
    config = NativeGenerationConfig(
        generation_id=f"{args.namespace}:{args.out.name}",
        source_revision=revision,
        dirty_tree_hash=dirty,
        teacher_kind="GEN1_PARENT" if args.parent else "HEURISTIC_BOOTSTRAP",
        source_model_digest=args.parent_digest,
        search_config=with_learned_root(
            SearchConfig(iterations=args.iterations, leaf_mode=LeafMode.STABLE_TRANSITION)
        ),
        split_config=split,
        random_stream_namespace=args.namespace,
        visit_temperature=1.0,
        max_steps=50_000,
        max_rounds=args.max_rounds,
        explore_rounds=args.explore_rounds or None,
        generator="HYBRID" if args.hybrid else "SEARCH",
    )
    jobs: list[_Job] = [
        (game, config, directory, args.parent, teacher, args.heuristic)
        for game, directory in _games(args)
        if not directory.exists()
    ]
    print(f"{len(jobs)} games to play with {args.workers} workers -> {args.out}", flush=True)
    started = time.perf_counter()
    done = failed = 0
    hours = 0.0
    with ProcessPoolExecutor(args.workers, mp_context=get_context("fork")) as pool:
        futures = {pool.submit(_play, job): job for job in jobs}
        for future in as_completed(futures):
            try:
                line = future.result()
                done += 1
            except Exception as exc:  # one bad game must not stop the night
                failed += 1
                line = f"{futures[future][2].name}: FAILED {type(exc).__name__}: {exc}"
            hours = (time.perf_counter() - started) / 3600
            print(
                f"[{done + failed}/{len(jobs)} {done / max(hours, 1e-9):.1f}/h] {line}", flush=True
            )
    print(f"done: {done} played, {failed} failed in {hours:.2f} h", flush=True)


if __name__ == "__main__":
    main()
