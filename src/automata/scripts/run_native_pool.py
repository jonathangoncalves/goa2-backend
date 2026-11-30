"""Run one bootstrap Gen1 generation over a hero pool, playing games in parallel.

Each game draws its heroes from the pool (no fixed matchup) and its format from
``--formats``, which cycles: ``3v3,3v3,2v2`` plays two 3v3 for every 2v2. One
``run_native_one`` run then indexes the games, trains, validates and exports.

Example:
    PYTHONPATH=src uv run python -m automata.scripts.run_native_pool \\
        --out /abs/path/runs/pilot-1 --train-games 32 --validation-games 8 --workers 15
"""

from __future__ import annotations

import argparse
import hashlib
import os
import random
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from automata.search.config import SearchConfig
from automata.search.contracts import LeafMode
from automata.training.native_generation import NativeGenerationGame
from automata.training.native_replay import NativeReplayConfig
from automata.training.native_run import run_native_one
from automata.training.native_run_contracts import (
    NativeRunAuthorities,
    NativeRunConfig,
    NativeRunSearchConfig,
    create_native_run_manifest,
)
from automata.training.native_splits import (
    NativeSeedRange,
    NativeSplitConfig,
    create_native_split_ledger,
    extend_native_split_ledger,
)
from automata.training.native_trainer import NativeTrainerConfig, NativeTrainerInitialization

# The 11 most picked heroes in the group's Guardzin matches (half of all picks).
DEFAULT_POOL = "Min,Wasp,Tigerclaw,Garrus,Brogan,Silverarrow,Swift,Xargatha,Gydion,Misa,Wuk"
TRAINING_SEEDS = (0, 1_000_000)
VALIDATION_SEEDS = (1_000_000, 1_010_000)


def _source_identity() -> tuple[str, str]:
    # A copy without .git (another machine helping with self-play) names its
    # source explicitly.
    if revision := os.environ.get("GOA2_SOURCE_REVISION"):
        return revision, os.environ.get("GOA2_DIRTY_TREE_HASH", "copied")

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout

    revision = git("rev-parse", "HEAD").strip()
    dirty = git("status", "--porcelain") + git("diff", "HEAD")
    return revision, hashlib.sha256(dirty.encode()).hexdigest()[:16] if dirty else "clean"


def _games(args: argparse.Namespace, split: NativeSplitConfig) -> tuple[NativeGenerationGame, ...]:
    pool = [hero.strip() for hero in args.pool.split(",") if hero.strip()]
    formats = [int(item.split("v")[0]) for item in args.formats.split(",")]
    if any(2 * size > len(pool) for size in formats):
        raise SystemExit("the pool needs at least twice as many heroes as the biggest team")

    candidates = range(TRAINING_SEEDS[0], TRAINING_SEEDS[0] + max(100, 3 * args.train_games))
    ledger = extend_native_split_ledger(create_native_split_ledger(split), candidates)
    train_seeds = [entry.world_seed for entry in ledger.assignments if entry.split == "train"]
    planned = [(seed, "training") for seed in train_seeds[: args.train_games]] + [
        (VALIDATION_SEEDS[0] + index, "validation") for index in range(args.validation_games)
    ]
    games = []
    for index, (seed, purpose) in enumerate(planned):
        size = formats[index % len(formats)]
        heroes = random.Random(f"{args.namespace}:{seed}").sample(pool, 2 * size)
        games.append(
            NativeGenerationGame(
                world_seed=seed,
                seed_purpose=purpose,  # type: ignore[arg-type]
                map_id="forgotten_island",
                game_type=args.game_type,
                red_composition=tuple(heroes[:size]),
                blue_composition=tuple(heroes[size:]),
            )
        )
    return tuple(games)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="new absolute directory")
    parser.add_argument("--train-games", type=int, default=32)
    parser.add_argument("--validation-games", type=int, default=8)
    parser.add_argument("--workers", type=int, default=15)
    parser.add_argument("--iterations", type=int, default=32, help="simulations per decision")
    parser.add_argument("--formats", default="3v3,3v3,2v2")
    parser.add_argument("--pool", default=DEFAULT_POOL)
    parser.add_argument("--game-type", default="LONG", choices=("LONG", "QUICK"))
    parser.add_argument("--max-rounds", type=int, default=40)
    parser.add_argument("--optimizer-steps", type=int, default=50)
    parser.add_argument("--games-per-step", type=int, default=8)
    parser.add_argument("--namespace", default="pool-bootstrap-v1")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="fail the whole run when one game does not finish (default: skip that game)",
    )
    args = parser.parse_args()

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
    games = _games(args, split)
    revision, dirty = _source_identity()
    search = SearchConfig(iterations=args.iterations, leaf_mode=LeafMode.STABLE_TRANSITION)
    config = NativeRunConfig(
        run_id=args.out.name,
        generation_id=f"{args.namespace}:{args.out.name}",
        source_revision=revision,
        dirty_tree_hash=dirty,
        teacher_kind="HEURISTIC_BOOTSTRAP",
        source_model_digest=None,
        search=NativeRunSearchConfig(**asdict(search)),
        split_config=split,
        random_stream_namespace=args.namespace,
        visit_temperature=1.0,
        max_steps=50_000,
        max_rounds=args.max_rounds,
        games=games,
        replay_config=NativeReplayConfig(split_config=split, max_games=len(games)),
        # Model size and optimizer from the fork's earlier joint trainer defaults.
        trainer_config=NativeTrainerConfig(
            seed=7,
            learning_rate=1e-3,
            adam_beta1=0.9,
            adam_beta2=0.999,
            adam_epsilon=1e-8,
            policy_weight=1.0,
            value_weight=1.0,
            entropy_weight=0.0,
            l2_weight=0.0,
            max_gradient_norm=1.0,
            token_width=32,
            state_width=64,
            candidate_width=32,
            message_passing_layers=2,
            dropout=0.0,
        ),
        initialization=NativeTrainerInitialization(
            mode="FRESH_BOOTSTRAP", parent_model_digest=None
        ),
        optimizer_steps=args.optimizer_steps,
        games_per_step=min(args.games_per_step, args.train_games),
        sampling_seeds=tuple(range(1, args.optimizer_steps + 1)),
        index_chunk_size=64,
        allow_uncertified_games=not args.strict,
    )
    manifest = create_native_run_manifest(
        config,
        NativeRunAuthorities(
            output_root=Path(os.path.abspath(args.out)), parent_artifact_path=None
        ),
    )
    for planned in manifest.planned_games:
        game = planned.game
        print(
            f"{planned.ordinal:3d} {planned.split:10s} {game.game_type} "
            f"{'+'.join(game.red_composition)} x {'+'.join(game.blue_composition)}",
            flush=True,
        )
    started = time.perf_counter()
    result = run_native_one(manifest, workers=args.workers)
    skipped = len(result.progress.uncertified_game_ids)
    print(
        f"{result.status} in {(time.perf_counter() - started) / 60:.1f} min, "
        f"{skipped} game(s) skipped -> {args.out}"
    )


if __name__ == "__main__":
    main()
