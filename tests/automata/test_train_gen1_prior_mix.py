"""--prior-mix and --drop-policy-kinds: the policy target of hex rows from the generator's own prior, or none."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from automata.scripts import train_gen1_npz as trainer
from automata.scripts.train_gen1_npz import _POLICY, _decision_columns, _load, kind_mask


def _chunk(path: Path, requests: list[str], prior: np.ndarray | None) -> None:
    """A policy chunk of three candidates a row, one row per request type, visits all on candidate 0."""
    _, request_ids, request_col, _ = _decision_columns()
    context = np.zeros((len(requests), 1, request_col + 1), dtype=np.int64)
    for row, name in enumerate(requests):
        context[row, 0, request_col] = request_ids[name]
    arrays = {
        "d/categorical": context,
        "c/mask": np.ones((len(requests), 3), dtype=bool),
        "policy_targets": np.tile(np.asarray([1.0, 0.0, 0.0], np.float32), (len(requests), 1)),
    }
    if prior is not None:
        arrays["policy_prior"] = prior.astype(np.float32)
    np.savez(path, **arrays)


@pytest.fixture(autouse=True)
def _reset_options():
    saved = dict(_POLICY)
    yield
    _POLICY.clear()
    _POLICY.update(saved)


def test_a_request_kind_is_found_by_name_in_the_schema(tmp_path: Path) -> None:
    path = tmp_path / "policy-00000.npz"
    _chunk(path, ["SELECT_HEX", "CHOOSE_ACTION", "CHOOSE_RESPAWN_HEX", "SELECT_UNIT"], None)
    with np.load(path) as z:
        arrays = dict(z)
    assert kind_mask(arrays, ("hex",)).tolist() == [True, False, True, False]
    assert kind_mask(arrays, ("action", "target")).tolist() == [False, True, False, True]


def test_the_upgrade_kind_is_the_upgrade_request_alone(tmp_path: Path) -> None:
    path = tmp_path / "policy-00000.npz"
    _chunk(path, ["SELECT_CARD", "UPGRADE_CHOICE", "SELECT_HEX"], None)
    with np.load(path) as z:
        arrays = dict(z)
    assert kind_mask(arrays, ("upgrade",)).tolist() == [False, True, False]


def test_the_mix_changes_only_the_rows_of_its_kinds_that_have_a_prior(tmp_path: Path) -> None:
    path = tmp_path / "policy-00000.npz"
    prior = np.asarray([[0.2, 0.3, 0.5], [0.2, 0.3, 0.5], [0.0, 0.0, 0.0]])
    _chunk(path, ["SELECT_HEX", "CHOOSE_ACTION", "SELECT_HEX"], prior)
    _POLICY.update({"mix": 0.5, "mix_kinds": ("hex",)})
    head, arrays, targets = _load(("policy", path), {})
    assert head == "policy" and "policy_prior" not in arrays and "policy_targets" not in arrays
    np.testing.assert_allclose(targets[0], [0.6, 0.15, 0.25], rtol=1e-6)
    np.testing.assert_allclose(targets[1], [1.0, 0.0, 0.0])  # another kind
    np.testing.assert_allclose(targets[2], [1.0, 0.0, 0.0])  # no recorded prior
    np.testing.assert_allclose(targets.sum(axis=1), 1.0, rtol=1e-6)


def test_a_chunk_without_the_array_loads_as_it_always_did(tmp_path: Path) -> None:
    path = tmp_path / "policy-00000.npz"
    _chunk(path, ["SELECT_HEX", "CHOOSE_ACTION"], None)
    _POLICY.update({"mix": 0.5, "mix_kinds": ("hex",)})
    _, arrays, targets = _load(("policy", path), {})
    assert "policy_prior" not in arrays
    np.testing.assert_allclose(targets, [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])


def test_without_the_options_a_chunk_with_the_prior_trains_on_its_visits(tmp_path: Path) -> None:
    path = tmp_path / "policy-00000.npz"
    _chunk(path, ["SELECT_HEX"], np.asarray([[0.2, 0.3, 0.5]]))
    _, arrays, targets = _load(("policy", path), {})
    assert "policy_prior" not in arrays
    np.testing.assert_allclose(targets, [[1.0, 0.0, 0.0]])


def test_dropped_rows_keep_their_place_and_lose_their_target(tmp_path: Path) -> None:
    root = tmp_path / "round-e"
    (root / "train" / "g1").mkdir(parents=True)
    (tmp_path / "other" / "train" / "g2").mkdir(parents=True)
    mine, theirs = (
        root / "train" / "g1" / "policy-00000.npz",
        tmp_path / "other" / "train" / "g2" / "policy-00000.npz",
    )
    for path in (mine, theirs):
        _chunk(path, ["SELECT_HEX", "CHOOSE_ACTION"], None)
    _POLICY.update({"drop_kinds": ("hex",), "drop_roots": (f"{root.resolve()}/train/",)})
    _, arrays, targets = _load(("policy", mine), {})
    np.testing.assert_allclose(targets, [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    assert len(arrays["d/categorical"]) == 2  # the rows are still there
    _, _, kept = _load(("policy", theirs), {})
    np.testing.assert_allclose(kept, [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    # The held-out games of the same root (validation/) are not touched.
    assert trainer._POLICY["drop_roots"] == (f"{root.resolve()}/train/",)
