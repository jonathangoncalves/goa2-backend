"""Degrau 1 end to end: a recorded heuristic game must be trainable as is.

The first degrau 1 training broke on a hard-coded tensor column (schema v3
dropped a hero column); nothing exercised the auxiliary targets before training.
"""

from __future__ import annotations

import json

import numpy as np

from automata.runtime.effects import register_all_effects
from automata.scripts.train_gen1_npz import _aux_targets
from automata.training.native_generation import (
    NativeGenerationGame,
    generate_heuristic_npz_game,
)


def _kind(name: str) -> int:
    from automata.models.shared_encoder.schema import TensorFeatureSchema

    return [r.kind for r in TensorFeatureSchema.current().candidates].index(name)


def test_a_heuristic_game_records_one_hot_picks_moves_and_aux_targets(tmp_path) -> None:  # type: ignore[no-untyped-def]
    register_all_effects()
    game = NativeGenerationGame(
        world_seed=7,
        seed_purpose="training",
        map_id="forgotten_island",
        game_type="QUICK",
        red_composition=("Brogan", "Wasp"),
        blue_composition=("Arien", "Garrus"),
    )
    directory = tmp_path / "0000007-2v2"
    outcome = generate_heuristic_npz_game(
        game,
        directory,
        generation_id="test:h",
        source_revision="test",
        dirty_tree_hash="test",
    )
    assert outcome.reason == "game_over"
    meta = json.loads((directory / "meta.json").read_text())
    assert meta["agent"] == "heuristic"
    assert meta["policy_rows"] > 0 and meta["value_rows"] > 0
    assert len(meta["moves"]) >= meta["policy_rows"]

    with np.load(directory / "policy-00000.npz") as chunk:
        targets = chunk["policy_targets"]
        mask = chunk["c/mask"]
    assert np.allclose(targets.sum(axis=1), 1.0)
    assert set(np.unique(targets)) <= {0.0, 1.0}  # the heuristic's own pick, one-hot
    assert (mask.sum(axis=1) >= 2).all()  # forced moves are not recorded

    # Schema v4: the numbers sent with a request and with each option arrive.
    from automata.models.shared_encoder.schema import TensorFeatureSchema

    schema = TensorFeatureSchema.current()
    context = [f.source for f in schema.decision_context.numeric]
    chunks = [np.load(path) for path in sorted(directory.glob("policy-*.npz"))]
    context_valid = np.concatenate([c["d/numeric_valid"][:, 0, :] for c in chunks])
    for name in ("attack_value", "defense_needed"):
        assert context_valid[:, context.index(name)].any(), f"no decision carried {name}"
    action_value = np.concatenate(
        [c["c/numeric_valid"][..., 0][c["c/kind_indices"] == _kind("ACTION")] for c in chunks]
    )
    assert action_value.any(), "no action option carried its value"

    aux = np.concatenate(_aux_targets(directory))
    assert aux.shape == (meta["value_rows"], 7)
    assert np.isfinite(aux).any()
