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
import collections
import functools
import json
import multiprocessing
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
from automata.training.native_npz import (
    NpzGame,
    decision_batch,
    iter_games,
    stack_rows,
    value_batch,
)
from automata.training.native_trainer import (
    NativeTrainerConfig,
    NativeTrainerInitialization,
    create_native_trainer,
)

_Chunk = tuple[str, Path]  # (head, npz path)

# Auxiliary targets (KataGo-style extra heads, training only): what changes for
# the viewer's side between this stable boundary and the first boundary of the
# next round. Read from the value rows already recorded, so every game counts.
AUX_NAMES = (
    "own_life",
    "enemy_life",
    "own_gold",
    "enemy_gold",
    "own_minions",
    "enemy_minions",
    "lane_advantage",
)
AUX_SCALE = np.asarray([1.0, 1.0, 4.0, 4.0, 2.0, 2.0, 0.5], dtype=np.float32)  # ~unit spread
_AUX = {"on": False}
_POLICY: dict[str, Any] = {
    "temper": 1.0,  # targets ** temper, renormalized (sharper or flatter)
    # --prior-mix: rows of these kinds train on (1 - mix) * visits + mix * the root's prior.
    "mix": 0.0,
    "mix_kinds": (),
    # --drop-policy-kinds from --drop-policy-from: policy rows of these kinds under these roots' train/ get no target.
    "drop_kinds": (),
    "drop_roots": (),
}

# What a request kind is, by the request types of the decision context (`ReqKind::wire_name` in the Rust
# generator). `card` also takes the planning decisions (decision kind CARD).
_KIND_REQUESTS = {
    "hex": ("SELECT_HEX", "CHOOSE_RESPAWN_HEX"),
    "action": ("CHOOSE_ACTION",),
    "target": ("SELECT_UNIT", "SELECT_UNIT_OR_TOKEN", "CHOOSE_ACTOR"),
    "card": ("SELECT_CARD", "SELECT_CARD_OR_PASS"),
    "upgrade": ("UPGRADE_CHOICE", "UPGRADE_PHASE"),
}


@functools.cache
def _decision_columns() -> tuple[int, dict[str, int], int, int]:
    """Columns of ``decision_kind`` and ``input_request_type`` in the decision context's categorical table, and
    the vocabulary index of each request type and of the planning kind CARD, by name from the schema."""
    from automata.models.shared_encoder.schema import TensorFeatureSchema

    context = TensorFeatureSchema.current().decision_context
    sources = [f.source for f in context.categorical]
    request = context.categorical[sources.index("input_request_type")]
    kind = context.categorical[sources.index("decision_kind")]
    return (
        sources.index("decision_kind"),
        {name: index for name, index in request.index_of.items()},
        sources.index("input_request_type"),
        kind.index_of["CARD"],
    )


def kind_mask(arrays: dict[str, np.ndarray], kinds: tuple[str, ...]) -> np.ndarray:
    """Rows of a policy chunk whose decision is one of ``kinds`` (hex, action, target, card, upgrade)."""
    kind_col, request_ids, request_col, planning = _decision_columns()
    table = arrays["d/categorical"][:, 0, :]
    requests = table[:, request_col]
    mask = np.zeros(len(table), dtype=bool)
    for name in kinds:
        ids = [request_ids[r] for r in _KIND_REQUESTS[name] if r in request_ids]
        mask |= np.isin(requests, ids)
        if name == "card":
            mask |= table[:, kind_col] == planning
    return mask


@functools.cache
def _schema_index(kind: str, source: str, value: str | None = None) -> int:
    """Column of ``source`` in ``kind``'s numeric or categorical table of the
    stable-value schema, or the vocabulary index of ``value`` in it. Looked up
    by name: schema v3 dropped a hero column and a hard-coded index broke (04/12)."""
    from automata.models.shared_encoder.schema import StableValueTensorSchema

    record = next(r for r in StableValueTensorSchema.current().tokens if r.kind == kind)
    if value is not None:
        feature = next(f for f in record.categorical if f.source == source)
        return feature.index_of[value]
    numeric = [f.source for f in record.numeric]
    if source in numeric:
        return numeric.index(source)
    return [f.source for f in record.categorical].index(source)


@functools.cache
def _aux_targets(game_dir: Path) -> tuple[np.ndarray, ...]:
    """Per value chunk, ``[rows, len(AUX_NAMES)]`` scaled next-round changes; NaN
    where the game ended before the viewer's next round."""
    meta = json.loads((game_dir / "meta.json").read_text())
    parts: dict[str, list[np.ndarray]] = {
        key: [] for key in ("team", "rel", "lane", "round", "unit", "pos", "hero")
    }
    sizes = []
    for index in range(int(meta["value_chunks"])):
        with np.load(game_dir / f"value-{index:05d}.npz") as z:
            parts["team"].append(z["t/TEAM/numeric"])
            parts["rel"].append(z["t/TEAM/categorical"][..., _schema_index("TEAM", "relation")])
            lane = _schema_index("LANE", "signed_battle_zone_advantage")
            parts["lane"].append(z["t/LANE/numeric"][:, 0, lane])
            parts["round"].append(z["t/GLOBAL/numeric"][:, 0, _schema_index("GLOBAL", "round")])
            parts["unit"].append(z["t/UNIT/categorical"])
            parts["pos"].append(z["t/UNIT/numeric"][..., _schema_index("UNIT", "is_positioned")])
            parts["hero"].append(z["t/HERO/categorical"][..., _schema_index("HERO", "relation")])
            sizes.append(len(z["red"]))
    p = {key: np.concatenate(value) for key, value in parts.items()}
    rows = np.arange(len(p["round"]))
    own = p["team"][rows, (p["rel"] == _schema_index("TEAM", "relation", "OWN")).argmax(1)]
    enemy = p["team"][rows, (p["rel"] == _schema_index("TEAM", "relation", "ENEMY")).argmax(1)]
    unit_type, unit_relation = _schema_index("UNIT", "unit_type"), _schema_index("UNIT", "relation")
    minion = (p["unit"][..., unit_type] == _schema_index("UNIT", "unit_type", "MINION")) & (
        p["pos"] > 0
    )
    ally = p["unit"][..., unit_relation] == _schema_index("UNIT", "relation", "ALLY")
    ally_minions = (minion & ally).sum(1)
    enemy_minions = (minion & ~ally).sum(1)
    lives, gold = _schema_index("TEAM", "life_counters"), _schema_index("TEAM", "total_gold")
    feats = np.stack(
        [
            own[:, lives],
            enemy[:, lives],
            own[:, gold],
            enemy[:, gold],
            ally_minions,
            enemy_minions,
            p["lane"],
        ],
        1,
    ).astype(np.float32)
    # The viewer's position among the hero tokens.
    viewer = (p["hero"] == _schema_index("HERO", "relation", "SELF")).argmax(1)
    out = np.full(feats.shape, np.nan, dtype=np.float32)
    for i in rows:
        later = np.nonzero((viewer == viewer[i]) & (p["round"] == p["round"][i] + 1) & (rows > i))[
            0
        ]
        if len(later):
            out[i] = (feats[later[0]] - feats[i]) / AUX_SCALE
    return tuple(np.split(out, np.cumsum(sizes)[:-1]))


# precompute_aux_npz writes every value chunk's `_aux_targets` here, once per game, with the names
# and scale they were computed for. Loader processes then read one small file per value chunk
# instead of all the game's value chunks plus a per-process cache of every game seen (19 GB).
AUX_FILE = "aux-targets.npz"


def _aux_for(game_dir: Path, index: int) -> np.ndarray:
    path = game_dir / AUX_FILE
    if path.exists():
        with np.load(path) as z:
            if tuple(z["names"]) == AUX_NAMES and np.array_equal(z["scale"], AUX_SCALE):
                return z[f"chunk_{index}"]
    return _aux_targets(game_dir)[index]


def _chunks(games: list[NpzGame], *, policy_teacher_only: bool = False) -> list[_Chunk]:
    out: list[_Chunk] = []
    for game in games:
        # Visit targets from the cheap search are nearly flat (docs v26): with
        # policy_teacher_only, only move-value targets train the policy head.
        heads = (
            ("value",)
            if policy_teacher_only and "teacher" not in game.meta
            else ("policy", "value")
        )
        for head in heads:
            out.extend(
                (head, game.directory / f"{head}-{index:05d}.npz")
                for index in range(int(game.meta[f"{head}_chunks"]))
            )
    return out


def _load(chunk: _Chunk, winners: dict[Path, str]) -> tuple[str, dict[str, np.ndarray], Any]:
    head, path = chunk
    arrays = dict(np.load(path))
    if head == "policy":
        targets = arrays.pop("policy_targets")
        # Always taken out, so chunks with and without the generator's prior stack alike.
        prior = arrays.pop("policy_prior", None)
        if _POLICY["mix"] > 0.0 and _POLICY["mix_kinds"] and prior is not None:
            # Rows with no recorded prior (an upgrade's, a human's) stay as they were.
            rows = kind_mask(arrays, _POLICY["mix_kinds"]) & (prior.sum(axis=1) > 0)
            mix = _POLICY["mix"]
            targets = targets.copy()
            targets[rows] = (1.0 - mix) * targets[rows] + mix * prior[rows]
        if _POLICY["drop_kinds"] and any(
            str(path).startswith(root) for root in _POLICY["drop_roots"]
        ):
            # No target, no gradient: the row keeps its tokens (its place in the chunk) but teaches nothing.
            targets = targets.copy()
            targets[kind_mask(arrays, _POLICY["drop_kinds"])] = 0.0
        if _POLICY["temper"] != 1.0:
            targets = targets ** _POLICY["temper"]
            targets = targets / np.maximum(targets.sum(axis=1, keepdims=True), 1e-12)
        return head, arrays, targets
    red = arrays.pop("red")
    if _AUX["on"]:
        arrays["aux"] = _aux_for(path.parent, int(path.stem.split("-")[1]))
    return head, arrays, np.where(red == (winners[path.parent] == "RED"), 1.0, -1.0)


def _merge(loaded: list[tuple[str, dict[str, np.ndarray], Any]]) -> tuple[Any, ...]:
    """Several chunks of one head as one batch, each row keeping its chunk's
    weight (1/rows; aux: 1/valid rows), so the loss is the sum of the chunk
    losses. One forward per head instead of per chunk: training was bound by
    launching small GPU operations, not by computing them (docs/ia v50)."""
    arrays = stack_rows([chunk for _, chunk, _ in loaded])
    targets = [target for _, _, target in loaded]
    if targets[0].ndim == 2:  # policy: pad candidates like the stacked c/* arrays
        width = max(target.shape[1] for target in targets)
        targets = [np.pad(target, [(0, 0), (0, width - target.shape[1])]) for target in targets]
    weights = np.concatenate(
        [np.full(len(target), 1.0 / len(target), dtype=np.float32) for target in targets]
    )
    aux_weights = None
    if "aux" in arrays:
        valid = [~np.isnan(chunk["aux"][:, 0]) for _, chunk, _ in loaded]
        aux_weights = np.concatenate([v / max(int(v.sum()), 1) for v in valid]).astype(np.float32)
    return arrays, np.concatenate(targets), weights, aux_weights


def _losses(
    model,
    head,
    arrays,
    targets,
    device,
    schemas,
    entropy_weight,
    aux_head=None,
    aux_weight=0.0,
    row_weights=None,
    aux_weights=None,
):
    """``row_weights``/``aux_weights`` (from ``_merge``) default to one chunk's."""
    decision_schema, value_schema = schemas
    target = torch.as_tensor(targets, dtype=torch.float32, device=device)
    rows = target.shape[0]
    weights = (
        torch.full((rows,), 1.0 / rows, device=device)
        if row_weights is None
        else torch.as_tensor(row_weights, device=device)
    )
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
        # Top-1: the network's favourite legal candidate is the target's favourite.
        logits = output.policy_logits.detach().masked_fill(~batch.candidates.mask, float("-inf"))
        correct = int((logits.argmax(1) == target.argmax(1)).sum())
        return loss.total, float(loss.cross_entropy.detach()), correct, None
    aux = arrays.pop("aux", None)
    batch = value_batch(arrays, value_schema, device)
    output, state = model.forward_stable_value_with_state(batch)
    loss = native_stable_value_loss(output, value_targets=target, row_weights=weights)
    correct = int(((output.value > 0) == (target > 0)).sum())
    total, aux_value = loss.total, None
    if aux_head is not None and aux is not None:
        aux_target = torch.as_tensor(aux, device=device)
        valid = ~torch.isnan(aux_target[:, 0])
        if bool(valid.any()):
            if aux_weights is None:
                aux_loss = torch.nn.functional.smooth_l1_loss(
                    aux_head(state[valid]), aux_target[valid]
                )
            else:
                per_row = torch.nn.functional.smooth_l1_loss(
                    aux_head(state[valid]), aux_target[valid], reduction="none"
                ).mean(dim=1)
                aux_loss = (torch.as_tensor(aux_weights, device=device)[valid] * per_row).sum()
            total = total + aux_weight * aux_loss
            aux_value = float(aux_loss.detach())
    return total, float(loss.bce.detach()), correct, aux_value


def _prefetched(
    chunks: list[_Chunk], winners: dict[Path, str], pool: ThreadPoolExecutor
) -> Iterator[tuple[str, dict[str, np.ndarray], Any]]:
    futures = [pool.submit(_load, chunk, winners) for chunk in chunks[:8]]
    for index in range(len(chunks)):
        if index + 8 < len(chunks):
            futures.append(pool.submit(_load, chunks[index + 8], winners))
        yield futures[index].result()


def _grouped(loaded, merge_size: int) -> list[tuple[str, int, list[tuple[Any, ...]]]]:
    """One step's loaded chunks as merged batches per head: (head, chunks, [merged, ...])."""
    out = []
    for head in ("policy", "value"):
        group = [chunk for chunk in loaded if chunk[0] == head]
        if group:
            size = merge_size or len(group)
            out.append(
                (
                    head,
                    len(group),
                    [_merge(group[at : at + size]) for at in range(0, len(group), size)],
                )
            )
    return out


def _worker_init(temper: float, aux_on: bool, options: dict[str, Any] | None = None) -> None:
    _POLICY["temper"] = temper
    _POLICY.update(options or {})
    _AUX["on"] = aux_on


def _prepare(chunks: list[_Chunk], winners: dict[Path, str], merge_size: int):
    """A loader process's job: one step's chunks, loaded and merged."""
    return _grouped([_load(chunk, winners) for chunk in chunks], merge_size)


def _steps_prepared(batches, merge_size, winners, pool, procs, depth):
    """Each step's merged batches, in order. With loader processes (--loader-procs) the next
    ``depth`` steps are prepared while the GPU trains: same batches, same order, so the same
    run. Training was bound by preparing batches on one CPU (0.49 of 0.67 s/step, 13/12)."""
    if procs is None:
        for chunks in batches:
            yield _grouped(list(_prefetched(chunks, winners, pool)), merge_size)
        return
    window: collections.deque = collections.deque()
    for chunks in batches:
        mine = {path.parent: winners[path.parent] for _, path in chunks}
        window.append(procs.apply_async(_prepare, (chunks, mine, merge_size)))
        if len(window) >= depth:
            yield window.popleft().get()
    while window:
        yield window.popleft().get()


@torch.no_grad()
def _evaluate(model, chunks, winners, device, schemas, pool, aux_head=None) -> dict[str, float]:
    model.eval()
    sums = {"policy": [0.0, 0], "value": [0.0, 0], "aux": [0.0, 0]}
    correct = {"policy": 0, "value": 0}
    for head, arrays, targets in _prefetched(chunks, winners, pool):
        _, value, right, aux = _losses(
            model, head, arrays, targets, device, schemas, 0.0, aux_head=aux_head
        )
        if aux is not None:
            sums["aux"][0] += aux * len(targets)
            sums["aux"][1] += len(targets)
        rows = len(targets)
        sums[head][0] += value * rows
        sums[head][1] += rows
        correct[head] += right
    model.train()
    result = {
        "policy_ce": sums["policy"][0] / max(1, int(sums["policy"][1])),
        "policy_top1": correct["policy"] / max(1, int(sums["policy"][1])),
        "value_bce": sums["value"][0] / max(1, int(sums["value"][1])),
        "value_accuracy": correct["value"] / max(1, int(sums["value"][1])),
    }
    if sums["aux"][1]:
        result["aux_loss"] = sums["aux"][0] / sums["aux"][1]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True, help="new artifact directory")
    parser.add_argument("--parent", type=Path, help="start from this artifact")
    parser.add_argument("--parent-digest")
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--chunks-per-step", type=int, default=8)
    parser.add_argument(
        "--merge-chunks",
        type=int,
        default=0,
        help="forward at most this many chunks at once (0 = all of a head); same gradients",
    )
    parser.add_argument(
        "--policy-weight", type=float, default=1.0, help="scale of the policy loss in each step"
    )
    parser.add_argument(
        "--policy-temper",
        type=float,
        default=1.0,
        help="raise policy targets to this power and renormalize (2 = beta x2 for softmax targets)",
    )
    parser.add_argument(
        "--policy-share",
        type=float,
        help="fraction of each step's chunks drawn from policy chunks (cycled); default: mixed as found",
    )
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
        "--aux-weight",
        type=float,
        default=0.5,
        help="weight of the training-only auxiliary targets (next-round changes); 0 = off."
        " On by default since all-g3-aux-model: 70.3%%/0.540 vs 68.8%%/0.550 without",
    )
    parser.add_argument(
        "--policy-teacher-only",
        action="store_true",
        help="train the policy only on games with move-value targets (--teacher-model); all games train the value",
    )
    parser.add_argument(
        "--split",
        type=Path,
        help="split.json of an earlier run: train on its games, measure on its held out",
    )
    parser.add_argument(
        "--loader-procs",
        type=int,
        default=0,
        help="prepare the next steps' batches in this many processes (0 = threads, as before);"
        " run precompute_aux_npz on the data first, or each process caches aux targets per game",
    )
    parser.add_argument(
        "--human",
        type=Path,
        help="npz root of human games (train/, validation/): its held out is measured before and after",
    )
    parser.add_argument(
        "--human-chunks",
        type=int,
        default=0,
        help="of each step's --chunks-per-step, this many come from --human's train games (cycled)",
    )
    parser.add_argument(
        "--prior-mix",
        type=float,
        default=0.0,
        help="W in [0, 1]: rows of --prior-mix-kinds train on (1 - W) * the search's visits + W * the root's prior,"
        " read from the policy_prior array that gerar --record-prior and live_league --record-prior write;"
        " chunks without it, and rows with none, are unchanged",
    )
    parser.add_argument(
        "--prior-mix-kinds",
        nargs="+",
        default=["hex"],
        choices=sorted(_KIND_REQUESTS),
        help="the decision kinds --prior-mix applies to (default: hex)",
    )
    parser.add_argument(
        "--drop-policy-kinds",
        nargs="+",
        default=[],
        choices=sorted(_KIND_REQUESTS),
        help="policy rows of these kinds get no target (no gradient) in the train/ games of --drop-policy-from;"
        " their other policy rows and all their value rows train as before",
    )
    parser.add_argument(
        "--drop-policy-from",
        type=Path,
        nargs="+",
        default=[],
        help="roots (as in --data) whose train/ games --drop-policy-kinds applies to, e.g. round E's",
    )
    args = parser.parse_args()
    if not 0.0 <= args.prior_mix <= 1.0:
        raise SystemExit("--prior-mix is a weight from 0 to 1")
    if bool(args.drop_policy_kinds) != bool(args.drop_policy_from):
        raise SystemExit("--drop-policy-kinds and --drop-policy-from go together")
    policy_options = {
        "mix": args.prior_mix,
        "mix_kinds": tuple(args.prior_mix_kinds),
        "drop_kinds": tuple(args.drop_policy_kinds),
        "drop_roots": tuple(f"{root.resolve()}/train/" for root in args.drop_policy_from),
    }
    if args.human_chunks and not args.human:
        raise SystemExit("--human-chunks needs --human")
    if args.out.exists():
        raise SystemExit(f"{args.out} already exists")
    from automata.runtime.effects import register_all_effects

    # Every hero module, test fixtures included: the canonical Gen1 scope counts them.
    register_all_effects()
    # Forked before CUDA starts: the loader processes only read and merge numpy arrays.
    procs = (
        multiprocessing.get_context("fork").Pool(
            args.loader_procs,
            _worker_init,
            (args.policy_temper, args.aux_weight > 0, policy_options),
        )
        if args.loader_procs
        else None
    )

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
    aux_head = None
    if args.aux_weight > 0:
        _AUX["on"] = True
        width = args.state_width
        # Seeded: torch's global seed differs per process (13/12), so the head started differently
        # every run and the same command never trained the same network twice.
        torch.manual_seed(args.seed)
        aux_head = torch.nn.Sequential(
            torch.nn.Linear(width, width), torch.nn.ReLU(), torch.nn.Linear(width, len(AUX_NAMES))
        ).to(args.device)
    trained = [*model.parameters(), *(aux_head.parameters() if aux_head is not None else [])]
    optimizer = torch.optim.Adam(trained, lr=args.learning_rate)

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
    human_train = list(iter_games(args.human / "train")) if args.human else []
    human_held_out = list(iter_games(args.human / "validation")) if args.human else []
    winners = {
        game.directory: str(game.meta["winner"])
        for game in (*train, *held_out, *human_train, *human_held_out)
    }
    train_chunks = _chunks(train, policy_teacher_only=args.policy_teacher_only)
    rng = random.Random(args.seed)
    eval_chunks = _chunks(held_out, policy_teacher_only=args.policy_teacher_only)
    rng.shuffle(eval_chunks)
    eval_chunks = eval_chunks[: args.eval_chunks]
    print(
        f"{len(train)} training games ({len(train_chunks)} chunks), {len(held_out)} held out; "
        f"device {args.device}",
        flush=True,
    )
    pool = ThreadPoolExecutor(8)
    before = _evaluate(model, eval_chunks, winners, args.device, schemas, pool, aux_head)
    print(f"held out before: {json.dumps(before)}", flush=True)
    human_eval_chunks = _chunks(human_held_out)
    human_before = (
        _evaluate(model, human_eval_chunks, winners, args.device, schemas, pool, aux_head)
        if human_eval_chunks
        else None
    )
    if human_before is not None:
        print(
            f"human held out ({len(human_held_out)} games) before: {json.dumps(human_before)}",
            flush=True,
        )
    started = time.perf_counter()
    running = {"policy": [], "value": []}  # type: dict[str, list[float]]
    # With --policy-share, policy and value chunks are drawn from their own
    # cycling lists: teacher policy rows are few next to the value rows.
    bot_chunks = args.chunks_per_step - args.human_chunks
    pools = (
        {"all": (list(train_chunks), bot_chunks)}
        if args.policy_share is None
        else {
            head: ([c for c in train_chunks if c[0] == head], k)
            for head, k in (
                ("policy", round(args.policy_share * bot_chunks)),
                ("value", bot_chunks - round(args.policy_share * bot_chunks)),
            )
        }
    )
    if args.human_chunks:
        pools["human"] = (_chunks(human_train), args.human_chunks)
    queues: dict[str, list[_Chunk]] = {name: [] for name in pools}
    _POLICY["temper"] = args.policy_temper  # training targets only; held out stays as recorded
    _POLICY.update(policy_options)  # the same: the mix and the dropped rows are for training

    def batches() -> Iterator[list[_Chunk]]:
        for _ in range(args.steps):
            batch_chunks = []
            for name, (chunks, k) in pools.items():
                if k and len(queues[name]) < k:
                    more = list(chunks)
                    rng.shuffle(more)
                    queues[name].extend(more)
                batch_chunks += queues[name][:k]
                queues[name] = queues[name][k:]
            yield batch_chunks

    # One step per process plus the one training: a step is ~100 MB, twice that while it crosses
    # between processes (16 ahead held 8.5 GB in the main process, 13/12).
    prepared = _steps_prepared(
        batches(), args.merge_chunks, winners, pool, procs, args.loader_procs + 1
    )
    for step, groups in enumerate(prepared, start=1):
        optimizer.zero_grad(set_to_none=True)
        for head, chunk_count, merged in groups:
            weight = args.policy_weight if head == "policy" else 1.0
            # The loss is a sum of chunk losses, so forwarding the group in parts
            # (--merge-chunks: a wider network may not fit it in GPU memory at once)
            # and adding their gradients gives the same step.
            value_sum, aux_sum = 0.0, None
            for arrays, targets, row_weights, aux_weights in merged:
                loss, value, _, aux = _losses(
                    model,
                    head,
                    arrays,
                    targets,
                    args.device,
                    schemas,
                    0.0,
                    aux_head,
                    args.aux_weight,
                    row_weights=row_weights,
                    aux_weights=aux_weights,
                )
                (weight * loss / sum(count for _, count, _ in groups)).backward()
                value_sum += value
                if aux is not None:
                    aux_sum = (aux_sum or 0.0) + aux
            # Logged per chunk, as before the merge: the mean of the chunk losses.
            running[head].append(value_sum / chunk_count)
            if aux_sum is not None:
                running.setdefault("aux", []).append(aux_sum / chunk_count)
        torch.nn.utils.clip_grad_norm_(trained, config.max_gradient_norm)
        optimizer.step()
        if step % 100 == 0 or step == args.steps:
            means = {
                head: float(np.mean(values[-200:])) for head, values in running.items() if values
            }
            print(
                f"step {step}: train policy_ce {means.get('policy', float('nan')):.3f} "
                f"value_bce {means.get('value', float('nan')):.3f} "
                + (f"aux {means['aux']:.3f} " if "aux" in means else "")
                + f"({(time.perf_counter() - started) / step:.2f} s/step)",
                flush=True,
            )
    if procs is not None:
        procs.terminate()
    _POLICY["temper"] = 1.0
    after = _evaluate(model, eval_chunks, winners, args.device, schemas, pool, aux_head)
    print(f"held out after: {json.dumps(after)}", flush=True)
    human_after = (
        _evaluate(model, human_eval_chunks, winners, args.device, schemas, pool, aux_head)
        if human_eval_chunks
        else None
    )
    if human_after is not None:
        print(f"human held out after: {json.dumps(human_after)}", flush=True)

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
            "human": str(args.human) if args.human else None,
            "human_chunks": args.human_chunks,
            "human_held_out_before": human_before,
            "human_held_out_after": human_after,
            "source_revision": revision,
            "dirty_tree_hash": dirty,
        },
    )
    # Beside the artifact, not inside it: the artifact loader rejects unknown files.
    args.out.with_name(args.out.name + ".split.json").write_text(json.dumps(split, indent=0))
    print(f"exported {args.out} model_digest {exported.model_digest}", flush=True)


if __name__ == "__main__":
    main()
