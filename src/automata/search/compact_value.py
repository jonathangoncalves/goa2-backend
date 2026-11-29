"""Compact learned value: who is winning, from a small vector of public facts.

An experiment beside the Gen1 graph model, which records about 740 KB per
decision and is too heavy to prepare overnight. Here a state becomes ~100
floats seen from one team (no hidden card is read), a small MLP trained on
self-play outcomes maps it to a win probability, and the search can use it
in place of the life/gold/minion material count.

Inference is plain numpy so search workers need no torch.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from automata.agents.heuristic_agent import _battle_zone_distances
from automata.search.contracts import LeafEvaluation
from automata.search.heuristic import HeuristicLeafEvaluator
from goa2.domain.models import GamePhase, MinionType, TeamColor
from goa2.domain.state import GameState

HERO_SLOTS = 5
_HERO_FEATURES = 8
_TEAM_FEATURES = 11
_GLOBAL_FEATURES = 4
FEATURE_COUNT = _GLOBAL_FEATURES + 2 * _TEAM_FEATURES + 2 * HERO_SLOTS * _HERO_FEATURES


def _other(team: TeamColor) -> TeamColor:
    return TeamColor.BLUE if team == TeamColor.RED else TeamColor.RED


def state_features(state: GameState, perspective: TeamColor) -> np.ndarray:
    """Public facts of ``state`` seen from ``perspective`` (ours first)."""
    out = np.zeros(FEATURE_COUNT, dtype=np.float32)
    distances = _battle_zone_distances(state)
    battle = set(state.battle_zone_ids())
    zone_count = max(1, len(state.board.zones))

    def zone_of(position: object) -> str | None:
        return state.board.get_zone_for_hex(position)  # type: ignore[arg-type]

    out[0] = state.round / 20.0
    out[1] = state.turn / 4.0
    out[2] = 1.0 if state.phase == GamePhase.PLANNING else 0.0
    # Where the wave stands on the lane, from our throne (0) to theirs (1).
    lane_positions = []
    for lane_id, zone_id in state.battle_zones.items():
        lane = state.board.lanes.get(lane_id) or []
        if zone_id in lane and len(lane) > 1:
            index = lane.index(zone_id) / (len(lane) - 1)
            lane_positions.append(index if perspective == TeamColor.RED else 1.0 - index)
    out[3] = sum(lane_positions) / len(lane_positions) if lane_positions else 0.5

    positions = {
        color: [position for hero in team.heroes for position in state.get_positions(str(hero.id))]
        for color, team in state.teams.items()
    }
    base = _GLOBAL_FEATURES
    for side, color in enumerate((perspective, _other(perspective))):
        team = state.teams[color]
        heroes = sorted(team.heroes, key=lambda hero: str(hero.id))
        on_board = [hero for hero in heroes if state.has_board_presence(str(hero.id))]
        hero_zones = [
            distances.get(zone, zone_count)
            for hero in on_board
            for zone in [zone_of(p) for p in state.get_positions(str(hero.id))[:1]]
            if zone is not None
        ]
        minions_by_type = {kind: 0 for kind in MinionType}
        elsewhere = 0
        for minion in team.minions:
            position = state.get_position(str(minion.id))
            if position is None:
                continue
            if zone_of(position) in battle:
                minions_by_type[minion.type] += 1
            else:
                elsewhere += 1
        t = base + side * _TEAM_FEATURES
        n = max(1, len(heroes))
        out[t + 0] = team.life_counters / 10.0
        out[t + 1] = sum(hero.gold for hero in heroes) / 20.0
        out[t + 2] = sum(hero.level for hero in heroes) / (8.0 * n)
        out[t + 3] = len(on_board) / HERO_SLOTS
        out[t + 4] = sum(1 for d in hero_zones if d == 0) / HERO_SLOTS
        out[t + 5] = (sum(hero_zones) / len(hero_zones) / 4.0) if hero_zones else 1.0
        out[t + 6] = sum(len(hero.hand) for hero in heroes) / (5.0 * n)
        out[t + 7] = minions_by_type[MinionType.MELEE] / 6.0
        out[t + 8] = minions_by_type[MinionType.RANGED] / 4.0
        out[t + 9] = minions_by_type[MinionType.HEAVY] / 2.0
        out[t + 10] = elsewhere / 8.0

        enemy_positions = positions[_other(color)]
        h0 = _GLOBAL_FEATURES + 2 * _TEAM_FEATURES + side * HERO_SLOTS * _HERO_FEATURES
        for slot, hero in enumerate(heroes[:HERO_SLOTS]):
            h = h0 + slot * _HERO_FEATURES
            own = state.get_positions(str(hero.id))
            out[h + 0] = 1.0
            out[h + 1] = 1.0 if own else 0.0
            out[h + 2] = hero.level / 8.0
            out[h + 3] = hero.gold / 10.0
            out[h + 4] = len(hero.hand) / 5.0
            zone = zone_of(own[0]) if own else None
            distance = distances.get(zone, zone_count) if zone is not None else zone_count
            out[h + 5] = min(distance, 4) / 4.0
            out[h + 6] = 1.0 if zone in battle else 0.0
            nearest = min(
                (o.distance(e) for o in own for e in enemy_positions),
                default=10,
            )
            out[h + 7] = min(nearest, 10) / 10.0
    return out


class CompactValueModel:
    """A small MLP over ``state_features``: sigmoid output = P(perspective wins)."""

    def __init__(self, path: str | Path) -> None:
        data = np.load(path)
        self.mean = data["mean"].astype(np.float32)
        self.scale = data["scale"].astype(np.float32)
        self.layers = [
            (data[f"w{i}"].astype(np.float32), data[f"b{i}"].astype(np.float32))
            for i in range(int(data["depth"]))
        ]
        self.digest = str(data["digest"])

    def win_probability(self, features: np.ndarray) -> float:
        x = (features - self.mean) / self.scale
        for index, (weight, bias) in enumerate(self.layers):
            x = x @ weight + bias
            if index < len(self.layers) - 1:
                x = np.maximum(x, 0.0)
        return float(1.0 / (1.0 + math.exp(-float(x[0]))))


class CompactValueLeafEvaluator(HeuristicLeafEvaluator):
    """The heuristic leaf with its material count replaced by the model."""

    def __init__(self, model_path: str | Path) -> None:
        self._path = str(model_path)
        self._model = CompactValueModel(model_path)
        self.recipe_id = f"compact-value-v1:{self._model.digest[:12]}"

    def __getstate__(self) -> dict[str, object]:
        return {"_path": self._path}

    def __setstate__(self, state: dict[str, object]) -> None:
        self.__init__(state["_path"])  # type: ignore[misc]

    def _evaluate_public_material(self, state: GameState, perspective: TeamColor) -> LeafEvaluation:
        probability = self._model.win_probability(state_features(state, perspective))
        return LeafEvaluation(value=2.0 * probability - 1.0)


__all__ = [
    "FEATURE_COUNT",
    "CompactValueLeafEvaluator",
    "CompactValueModel",
    "state_features",
]
