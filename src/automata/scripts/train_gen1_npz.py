"""Train a Gen1 policy/value model on npz self-play games, on the GPU if present.

Reads ``<data>/train`` and ``<data>/validation`` from one or more generation
directories (``gen1_selfplay_npz``). Each step averages the loss over random
chunks (64 rows) of policy and value rows; held-out games are scored before
and after. The exported artifact can guide the next generation
(``gen1_selfplay_npz --parent <out> --parent-digest <printed digest>``).

Example:
    PYTHONPATH=src .venv/bin/python -m automata.scripts.train_gen1_npz \\
        --data runs/gen1/g0 --out runs/gen1/g0-model --steps 2000
"""

from __future__ import annotations

import argparse
import json
import random
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import torch

from automata.scripts.run_native_pool import _source_identity
from automata.training.native_gen1 import current_gen1_artifact_scope
from automata.training.native_losses import native_policy_loss, native_stable_value_loss
from automata.training.native_npz import NpzGame, decision_batch, iter_games, value_batch
from automata.training.native_trainer import (
    NativeTrainerConfig,
    NativeTrainerInitialization,
    create_native_trainer,
)

_Chunk = tuple[str, Path]  # (head, npz path)


def _chunks(games: list[NpzGame]) -> list[_Chunk]:
    out: list[_Chunk] = []
    for game in games:
        for head in ("policy", "value"):
            out.extend(
                (head, game.directory / f"{head}-{index:05d}.npz")
                for index in range(int(game.meta[f"{head}_chunks"]))
            )
    return out


def _load(chunk: _Chunk, winners: dict[Path, str]) -> tuple[str, dict[str, np.ndarray], Any]:
    head, path = chunk
    arrays = dict(np.load(path))
    if head == "policy":
        return head, arrays, arrays.pop("policy_targets")
    red = arrays.pop("red")
    return head, arrays, np.where(red == (winners[path.parent] == "RED"), 1.0, -1.0)


def _losses(model, head, arrays, targets, device, schemas, entropy_weight):
    decision_schema, value_schema = schemas
    target = torch.as_tensor(targets, dtype=torch.float32, device=device)
    rows = target.shape[0]
    weights = torch.full((rows,), 1.0 / rows, device=device)
    if head == "policy":
        batch = decision_batch(arrays, decision_schema, device)
        output = model.forward_policy(batch)
        loss = native_policy_loss(
            output,
            legal_mask=batch.candidates.mask,
            policy_targets=target,
            row_weights=weights,
            entropy_weight=entropy_weight,
        )
        return loss.total, float(loss.cross_entropy.detach()), None
    batch = value_batch(arrays, value_schema, device)
    output = model.forward_stable_value(batch)
    loss = native_stable_value_loss(output, value_targets=target, row_weights=weights)
    correct = int(((output.value > 0) == (target > 0)).sum())
    return loss.total, float(loss.bce.detach()), correct


def _prefetched(
    chunks: list[_Chunk], winners: dict[Path, str], pool: ThreadPoolExecutor
) -> Iterator[tuple[str, dict[str, np.ndarray], Any]]:
    futures = [pool.submit(_load, chunk, winners) for chunk in chunks[:8]]
    for index in range(len(chunks)):
        if index + 8 < len(chunks):
            futures.append(pool.submit(_load, chunks[index + 8], winners))
        yield futures[index].result()


@torch.no_grad()
def _evaluate(model, chunks, winners, device, schemas, pool) -> dict[str, float]:
    model.eval()
    sums = {"policy": [0.0, 0], "value": [0.0, 0]}
    correct = total = 0
    for head, arrays, targets in _prefetched(chunks, winners, pool):
        _, value, right = _losses(model, head, arrays, targets, device, schemas, 0.0)
        rows = len(targets)
        sums[head][0] += value * rows
        sums[head][1] += rows
        if right is not None:
            correct += right
            total += rows
    model.train()
    return {
        "policy_ce": sums["policy"][0] / max(1, int(sums["policy"][1])),
        "value_bce": sums["value"][0] / max(1, int(sums["value"][1])),
        "value_accuracy": correct / max(1, total),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True, help="new artifact directory")
    parser.add_argument("--parent", type=Path, help="start from this artifact")
    parser.add_argument("--parent-digest")
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--chunks-per-step", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--token-width", type=int, default=32)
    parser.add_argument("--state-width", type=int, default=64)
    parser.add_argument("--candidate-width", type=int, default=32)
    parser.add_argument("--layers", type=int, default=2)
    parser.add_argument("--eval-chunks", type=int, default=400)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--holdout-every", type=int, default=0, help="also hold out every Nth training game"
    )
    parser.add_argument(
        "--train-every",
        type=int,
        default=1,
        help="train on every Kth game (2 = half), for learning curves",
    )
    parser.add_argument(
        "--split",
        type=Path,
        help="split.json of an earlier run: train on its games, measure on its held out",
    )
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"{args.out} already exists")
    from automata.runtime.effects import register_all_effects

    # Every hero module, test fixtures included: the canonical Gen1 scope counts them.
    register_all_effects()

    config = NativeTrainerConfig(
        seed=args.seed,
        learning_rate=args.learning_rate,
        adam_beta1=0.9,
        adam_beta2=0.999,
        adam_epsilon=1e-8,
        policy_weight=1.0,
        value_weight=1.0,
        entropy_weight=0.0,
        l2_weight=0.0,
        max_gradient_norm=1.0,
        token_width=args.token_width,
        state_width=args.state_width,
        candidate_width=args.candidate_width,
        message_passing_layers=args.layers,
        dropout=0.0,
    )
    initialization = NativeTrainerInitialization(
        mode="GEN1_PARENT" if args.parent else "FRESH_BOOTSTRAP",
        parent_model_digest=args.parent_digest,
    )
    trainer = create_native_trainer(
        config, initialization=initialization, parent_artifact_path=args.parent
    )
    model = trainer.model.to(args.device)
    schemas = (trainer.decision_schema, trainer.stable_value_schema)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.learning_rate)

    train = [game for root in args.data for game in iter_games(root / "train")]
    held_out = [game for root in args.data for game in iter_games(root / "validation")]
    if not held_out or args.holdout_every:
        # Validation seeds are played last; before they exist, hold out every
        # tenth training game so "did it learn" is still measured on unseen games.
        n = args.holdout_every or 10
        held_out, train = held_out + train[::n], [game for i, game in enumerate(train) if i % n]
    if args.split:
        saved = json.loads(args.split.read_text())
        train, held_out = ([NpzGame(Path(p)) for p in saved[k]] for k in ("train", "held_out"))
    split = {
        "train": [str(g.directory) for g in train],
        "held_out": [str(g.directory) for g in held_out],
    }
    train = train[:: args.train_every]
    winners = {game.directory: str(game.meta["winner"]) for game in (*train, *held_out)}
    train_chunks = _chunks(train)
    rng = random.Random(args.seed)
    eval_chunks = _chunks(held_out)
    rng.shuffle(eval_chunks)
    eval_chunks = eval_chunks[: args.eval_chunks]
    print(
        f"{len(train)} training games ({len(train_chunks)} chunks), {len(held_out)} held out; "
        f"device {args.device}",
        flush=True,
    )

    pool = ThreadPoolExecutor(8)
    before = _evaluate(model, eval_chunks, winners, args.device, schemas, pool)
    print(f"held out before: {json.dumps(before)}", flush=True)
    started = time.perf_counter()
    order: list[_Chunk] = []
    running = {"policy": [], "value": []}  # type: dict[str, list[float]]
    for step in range(1, args.steps + 1):
        if len(order) < args.chunks_per_step:
            more = list(train_chunks)
            rng.shuffle(more)
            order.extend(more)
        batch_chunks, order = order[: args.chunks_per_step], order[args.chunks_per_step :]
        optimizer.zero_grad(set_to_none=True)
        for head, arrays, targets in _prefetched(batch_chunks, winners, pool):
            loss, value, _ = _losses(model, head, arrays, targets, args.device, schemas, 0.0)
            (loss / len(batch_chunks)).backward()
            running[head].append(value)
        torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_gradient_norm)
        optimizer.step()
        if step % 100 == 0 or step == args.steps:
            means = {
                head: float(np.mean(values[-200:])) for head, values in running.items() if values
            }
            print(
                f"step {step}: train policy_ce {means.get('policy', float('nan')):.3f} "
                f"value_bce {means.get('value', float('nan')):.3f} "
                f"({(time.perf_counter() - started) / step:.2f} s/step)",
                flush=True,
            )
    after = _evaluate(model, eval_chunks, winners, args.device, schemas, pool)
    print(f"held out after: {json.dumps(after)}", flush=True)

    model.to("cpu")
    revision, dirty = _source_identity()
    from automata.models.shared_encoder.artifacts.gen1_io import export_gen1_model_artifact

    args.out.parent.mkdir(parents=True, exist_ok=True)
    exported = export_gen1_model_artifact(
        args.out,
        model=model,
        decision_schema=schemas[0],
        stable_value_schema=schemas[1],
        scope=current_gen1_artifact_scope(),
        provenance={
            "schema_version": 1,
            "trainer": "train_gen1_npz",
            "trainer_config": config.model_dump(mode="json"),
            "initialization": initialization.model_dump(mode="json"),
            "data": [str(root) for root in args.data],
            "steps": args.steps,
            "chunks_per_step": args.chunks_per_step,
            "held_out_before": before,
            "held_out_after": after,
            "source_revision": revision,
            "dirty_tree_hash": dirty,
        },
    )
    # Beside the artifact, not inside it: the artifact loader rejects unknown files.
    args.out.with_name(args.out.name + ".split.json").write_text(json.dumps(split, indent=0))
    print(f"exported {args.out} model_digest {exported.model_digest}", flush=True)


if __name__ == "__main__":
    main()
