from __future__ import annotations

import pickle

import numpy as np

from automata.harness.game_runner import DEFAULT_MAP
from automata.search.compact_value import (
    _GLOBAL_FEATURES,
    _TEAM_FEATURES,
    FEATURE_COUNT,
    CompactValueLeafEvaluator,
    CompactValueModel,
    state_features,
)
from goa2.bootstrap import register_all_effects
from goa2.domain.models import TeamColor
from goa2.engine.setup import GameSetup


def _state():
    register_all_effects()
    return GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=["Brogan", "Gydion"],
        blue_heroes=["Xargatha", "Wuk"],
        game_type="LONG",
        seed=3,
    )


def _model(tmp_path, bias: float) -> str:
    rng = np.random.default_rng(0)
    path = tmp_path / "model.npz"
    np.savez(
        path,
        mean=np.zeros(FEATURE_COUNT),
        scale=np.ones(FEATURE_COUNT),
        depth=np.array(2),
        w0=rng.normal(size=(FEATURE_COUNT, 4)) * 0.01,
        b0=np.zeros(4),
        w1=np.zeros((4, 1)),
        b1=np.array([bias]),
        digest=np.array("test"),
    )
    return str(path)


def test_features_are_seen_from_the_given_team() -> None:
    state = _state()
    red = state_features(state, TeamColor.RED)
    blue = state_features(state, TeamColor.BLUE)

    assert red.shape == (FEATURE_COUNT,)
    ours, theirs = _GLOBAL_FEATURES, _GLOBAL_FEATURES + _TEAM_FEATURES
    assert np.array_equal(red[ours:theirs], blue[theirs : theirs + _TEAM_FEATURES])
    # Red's lane position and blue's mirror each other.
    assert red[3] + blue[3] == 1.0


def test_the_leaf_maps_the_model_probability_and_survives_pickling(tmp_path) -> None:
    state = _state()
    model_path = _model(tmp_path, bias=2.0)
    probability = CompactValueModel(model_path).win_probability(
        state_features(state, TeamColor.RED)
    )
    leaf = pickle.loads(pickle.dumps(CompactValueLeafEvaluator(model_path)))

    assert 0.85 < probability < 0.9  # sigmoid(2)
    value = leaf._evaluate_public_material(state, TeamColor.RED).value
    assert abs(value - (2 * probability - 1)) < 1e-6
