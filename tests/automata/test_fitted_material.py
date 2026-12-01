"""Fitted material: a wave nearer the enemy base counts for the side pushing it."""

from __future__ import annotations

from automata.harness.game_runner import DEFAULT_MAP
from automata.search.heuristic import FittedMaterialLeafEvaluator
from goa2.domain.models import TeamColor
from goa2.engine.setup import GameSetup


def test_wave_toward_blue_base_is_worth_a_zone_to_red_and_costs_blue() -> None:
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=["Wuk"],
        blue_heroes=["Min"],
        game_type="LONG",
        seed=1,
    )
    score = FittedMaterialLeafEvaluator._public_material
    lane_id, zones = next(iter(state.board.lanes.items()))
    middle = (score(state, TeamColor.RED), score(state, TeamColor.BLUE))
    assert middle[0] == -middle[1]

    state.battle_zones[lane_id] = zones[zones.index(state.battle_zones[lane_id]) + 1]

    zone = FittedMaterialLeafEvaluator.LANE_ZONE
    assert abs(score(state, TeamColor.RED) - (middle[0] + zone)) < 1e-9
    assert abs(score(state, TeamColor.BLUE) - (middle[1] - zone)) < 1e-9
