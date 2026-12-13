"""Gen1 self-play games as tensor chunks the trainer loads directly.

The certified path records ~740 KB of JSON per decision and spends about an
hour preparing each game (receipts, validation, index). Here the worker
collates each decision with the trainer's own code (``collate_decisions`` /
``collate_stable_values``) and writes compressed ``.npz`` chunks, ~3.5 KB per
row. Kept: only decisive games are published, atomically; targets are checked
against the candidates; schema digests are pinned. Lost: the receipts'
tamper evidence and byte-level reproducibility of the source data.

A game directory holds ``meta.json``, ``policy-NNNNN.npz`` and
``value-NNNNN.npz``. Value targets are derived at load time from the winner.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import shutil
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import torch
from torch import Tensor

from automata.models.contracts import DecisionObservation, Viewer
from automata.models.shared_encoder.batching import (
    CandidateTable,
    DecisionBatch,
    FeatureTable,
    GraphBatch,
    RelationshipTable,
    StableValueBatch,
    collate_decisions,
    collate_stable_values,
)
from automata.models.shared_encoder.schema import StableValueTensorSchema, TensorFeatureSchema
from automata.observation.value_encoder import encode_stable_value
from automata.runtime.outcomes import WinnerSide
from automata.runtime.value_boundary import StableValueBoundary
from automata.training.native_dataset import NativeGameIdentity
from automata.training.search_targets import SearchPolicyTarget
from goa2.domain.models import TeamColor
from goa2.domain.state import GameState
from goa2.domain.types import HeroID

FORMAT = "goa2-gen1-npz-v1"
CHUNK_ROWS = 64
# Padding of fields that hold indexes: -1 means "no row", as in batching.py.
_INDEX_FIELDS = frozenset(
    {
        "references",
        "reference_kind_indices",
        "source_indices",
        "target_indices",
        "source_kind_indices",
        "target_kind_indices",
        "kind_indices",
    }
)

Arrays = dict[str, np.ndarray]


def batch_arrays(batch: DecisionBatch | StableValueBatch) -> Arrays:
    """Every tensor of a collated batch, keyed ``<group>/<kind>/<field>``."""
    out: Arrays = {}

    def put(prefix: str, table: FeatureTable) -> None:
        for name, tensor in vars(table).items():
            out[f"{prefix}/{name}"] = tensor.numpy()

    graph = batch.graph
    for kind, table in graph.tokens.items():
        put(f"t/{kind}", table)
    for kind, relationship in graph.relationships.items():
        put(f"r/{kind}", relationship)
    if isinstance(batch, DecisionBatch):
        if batch.decision_context is not None:
            put("d", batch.decision_context)
        put("c", batch.candidates)
    else:
        put("v", batch.value_context)
    return out


def stack_rows(rows: Sequence[Arrays]) -> Arrays:
    """Pad row arrays ``[1, R, ...]`` to a common R and stack them (as collate does)."""
    out: Arrays = {}
    for key in rows[0]:
        arrays = [row[key] for row in rows]
        if arrays[0].ndim == 1:
            out[key] = np.concatenate(arrays)
            continue
        size = max(array.shape[1] for array in arrays)
        fill = -1 if key.rsplit("/", 1)[-1] in _INDEX_FIELDS else 0
        out[key] = np.concatenate(
            [
                np.pad(
                    array,
                    [(0, 0), (0, size - array.shape[1])] + [(0, 0)] * (array.ndim - 2),
                    constant_values=fill,
                )
                for array in arrays
            ]
        )
    return out


def _table(cls: type[Any], arrays: Arrays, prefix: str, device: str | torch.device) -> Any:
    return cls(
        **{
            field.name: torch.from_numpy(arrays[f"{prefix}/{field.name}"]).to(device)
            for field in dataclasses.fields(cls)
        }
    )


def _graph(
    arrays: Arrays,
    schema: TensorFeatureSchema | StableValueTensorSchema,
    device: str | torch.device,
) -> GraphBatch:
    token_kinds = tuple(item.kind for item in schema.tokens)
    return GraphBatch(
        tokens={kind: _table(FeatureTable, arrays, f"t/{kind}", device) for kind in token_kinds},
        relationships={
            item.kind: _table(RelationshipTable, arrays, f"r/{item.kind}", device)
            for item in schema.relationships
        },
        token_kinds=token_kinds,
    )


def decision_batch(
    arrays: Arrays, schema: TensorFeatureSchema, device: str | torch.device = "cpu"
) -> DecisionBatch:
    """Rebuild a ``DecisionBatch``. Candidate IDs are placeholders: the model
    and losses only read the tensors."""
    graph = _graph(arrays, schema, device)
    counts = arrays["c/mask"].sum(axis=1)
    return DecisionBatch(
        tokens=graph.tokens,
        relationships=graph.relationships,
        decision_context=(
            _table(FeatureTable, arrays, "d", device)
            if schema.decision_context is not None
            else None
        ),
        candidates=_table(CandidateTable, arrays, "c", device),
        candidate_ids=cast(Any, tuple(tuple(f"npz:{i}" for i in range(int(n))) for n in counts)),
        token_kinds=graph.token_kinds,
        candidate_kinds=tuple(item.kind for item in schema.candidates),
    )


def value_batch(
    arrays: Arrays, schema: StableValueTensorSchema, device: str | torch.device = "cpu"
) -> StableValueBatch:
    """Rebuild a ``StableValueBatch``. Viewers are placeholders (only counted)."""
    rows = int(arrays["v/mask"].shape[0])
    return StableValueBatch(
        graph=_graph(arrays, schema, device),
        value_context=_table(FeatureTable, arrays, "v", device),
        viewers=cast(tuple[Viewer, ...], (None,) * rows),
    )


class NpzGameRecorder:
    """Record one live game as tensor chunks; publish only a decisive end.

    Same calls as ``NativeDatasetRecorder``: ``record_policy`` from the outer
    search strategy, ``record_boundary`` as a stable-boundary observer, and
    ``record_outcome`` when the game stops.
    """

    def __init__(
        self,
        directory: str | Path,
        *,
        game: NativeGameIdentity,
        meta: dict[str, Any] | None = None,
        chunk_rows: int = CHUNK_ROWS,
    ) -> None:
        self._final = Path(directory)
        if self._final.exists():
            raise FileExistsError(f"npz game already exists: {self._final}")
        self._final.parent.mkdir(parents=True, exist_ok=True)
        self._pending = Path(
            tempfile.mkdtemp(dir=self._final.parent, prefix=f".{self._final.name}.")
        )
        self._game = game
        self._meta = dict(meta or {})
        self._chunk_rows = chunk_rows
        self._decision_schema = TensorFeatureSchema.current()
        self._value_schema = StableValueTensorSchema.current()
        self._rows: dict[str, list[Arrays]] = {"policy": [], "value": []}
        self._counts = {"policy": 0, "value": 0}
        self._chunks = {"policy": 0, "value": 0}
        self._boundaries = 0
        self._closed = False

    @property
    def directory(self) -> Path:
        return self._final

    def record_policy(
        self,
        *,
        observation: DecisionObservation,
        target: SearchPolicyTarget,
        perspective_team: Literal["RED", "BLUE"],
    ) -> None:
        del perspective_team  # the observation already carries it
        expected = tuple(action.candidate.candidate_id for action in target.actions)
        if expected != tuple(item.candidate_id for item in observation.candidates):
            raise ValueError("policy target does not match the observation's candidates")
        probabilities = [action.improved_probability for action in target.actions]
        if any(p is None or not math.isfinite(p) for p in probabilities):
            raise ValueError("policy target needs a finite improved probability per action")
        self.record_policy_probabilities(observation, probabilities)  # type: ignore[arg-type]

    def record_policy_probabilities(
        self, observation: DecisionObservation, probabilities: Sequence[float]
    ) -> None:
        """One policy row whose target is ``probabilities`` over the observation's
        candidates, in order (a search's visits, a teacher, or a bot's own pick)."""
        self._require_open()
        if len(probabilities) != len(observation.candidates):
            raise ValueError("one probability per candidate")
        batch = collate_decisions([observation], schema=self._decision_schema, training=True)
        row = batch_arrays(batch)
        row["policy_targets"] = np.asarray([list(probabilities)], dtype=np.float32)
        self._append("policy", row)

    def add_meta(self, **items: Any) -> None:
        """Extra meta.json fields, written when the game publishes."""
        self._meta.update(items)

    def record_boundary(
        self,
        state: GameState,
        boundary: StableValueBoundary,
        *,
        viewer_hero_ids: tuple[str, ...],
    ) -> None:
        self._require_open()
        if not viewer_hero_ids:
            return
        for viewer_id in viewer_hero_ids:
            hero = state.get_hero(HeroID(viewer_id))
            if hero is None or hero.team not in {TeamColor.RED, TeamColor.BLUE}:
                raise ValueError(f"unknown or teamless boundary viewer {viewer_id!r}")
            observation = encode_stable_value(
                state, boundary, viewer_hero_id=viewer_id, perspective_team=hero.team
            )
            row = batch_arrays(collate_stable_values([observation], schema=self._value_schema))
            row["red"] = np.asarray([hero.team == TeamColor.RED])
            self._append("value", row)
        self._boundaries += 1

    def record_outcome(self, *, winner_side: WinnerSide | None, rounds: int, reason: str) -> None:
        self._require_open()
        self._closed = True
        if reason != "game_over" or winner_side is None or not any(self._counts.values()):
            shutil.rmtree(self._pending, ignore_errors=True)
            return
        try:
            for head in self._rows:
                self._flush(head)
            meta = {
                **self._meta,
                "format": FORMAT,
                "game_id": self._game.game_id,
                "game": json.loads(self._game.model_dump_json()),
                "winner": winner_side,
                "rounds": rounds,
                "policy_rows": self._counts["policy"],
                "value_rows": self._counts["value"],
                "policy_chunks": self._chunks["policy"],
                "value_chunks": self._chunks["value"],
                "boundaries": self._boundaries,
                "decision_schema_digest": self._decision_schema.digest,
                "value_schema_digest": self._value_schema.digest,
            }
            (self._pending / "meta.json").write_text(json.dumps(meta, indent=1))
            os.replace(self._pending, self._final)
        except BaseException:
            shutil.rmtree(self._pending, ignore_errors=True)
            raise

    def abandon(self) -> None:
        """Drop an unfinished game (crash, interruption)."""
        self._closed = True
        shutil.rmtree(self._pending, ignore_errors=True)

    def _append(self, head: str, row: Arrays) -> None:
        for key, array in row.items():
            if array.dtype.kind == "f" and not np.isfinite(array).all():
                raise ValueError(f"non-finite {head} tensor {key}")
        self._rows[head].append(row)
        self._counts[head] += 1
        if len(self._rows[head]) >= self._chunk_rows:
            self._flush(head)

    def _flush(self, head: str) -> None:
        rows = self._rows[head]
        if not rows:
            return
        path = self._pending / f"{head}-{self._chunks[head]:05d}.npz"
        np.savez_compressed(path, **stack_rows(rows))  # type: ignore[arg-type]
        self._chunks[head] += 1
        rows.clear()

    def _require_open(self) -> None:
        if self._closed:
            raise RuntimeError("npz game recorder is closed")


class NpzGame:
    """One recorded game: chunks rebuilt as trainer batches, each game weighing 1."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self.meta = json.loads((self.directory / "meta.json").read_text())
        # The move log (~52 of 72 KB) is for replays, not training: kept, 49,000 games held ~20 GB
        # that freeing later never gave back, scattered among live objects (13/12).
        self.meta.pop("moves", None)
        if self.meta.get("format") != FORMAT:
            raise ValueError(f"{self.directory}: not a {FORMAT} game")
        self.decision_schema = TensorFeatureSchema.current()
        self.value_schema = StableValueTensorSchema.current()
        if (
            self.meta["decision_schema_digest"] != self.decision_schema.digest
            or self.meta["value_schema_digest"] != self.value_schema.digest
        ):
            raise ValueError(f"{self.directory}: recorded with another tensor schema")

    @property
    def game_id(self) -> str:
        return str(self.meta["game_id"])

    def policy_chunks(
        self, device: str | torch.device = "cpu"
    ) -> Iterator[tuple[DecisionBatch, Tensor, Tensor]]:
        """``(batch, policy_targets [B,C], row_weights [B])`` per chunk."""
        weight = 1.0 / max(1, int(self.meta["policy_rows"]))
        for index in range(int(self.meta["policy_chunks"])):
            arrays = dict(np.load(self.directory / f"policy-{index:05d}.npz"))
            targets = torch.from_numpy(arrays.pop("policy_targets")).to(device)
            batch = decision_batch(arrays, self.decision_schema, device)
            yield batch, targets, torch.full((targets.shape[0],), weight, device=device)

    def value_chunks(
        self, device: str | torch.device = "cpu"
    ) -> Iterator[tuple[StableValueBatch, Tensor, Tensor]]:
        """``(batch, value_targets [B] in {-1, 1}, row_weights [B])`` per chunk."""
        weight = 1.0 / max(1, int(self.meta["value_rows"]))
        red_won = self.meta["winner"] == "RED"
        for index in range(int(self.meta["value_chunks"])):
            arrays = dict(np.load(self.directory / f"value-{index:05d}.npz"))
            red = torch.from_numpy(arrays.pop("red"))
            targets = torch.where(red == red_won, 1.0, -1.0).to(torch.float32).to(device)
            batch = value_batch(arrays, self.value_schema, device)
            yield batch, targets, torch.full((targets.shape[0],), weight, device=device)


def iter_games(root: str | Path) -> Iterator[NpzGame]:
    """Every published game under ``root`` (pending directories are hidden)."""
    for meta in sorted(Path(root).rglob("meta.json")):
        if not any(part.startswith(".") for part in meta.parent.relative_to(root).parts):
            yield NpzGame(meta.parent)


__all__ = [
    "FORMAT",
    "NpzGame",
    "NpzGameRecorder",
    "batch_arrays",
    "decision_batch",
    "iter_games",
    "stack_rows",
    "value_batch",
]
