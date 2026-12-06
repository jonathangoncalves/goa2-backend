"""What the network sees: no real value may reach it as UNK (docs/ia, "O que a rede enxerga").

Tensor schema v2 declared most card, effect and marker categories with empty
vocabularies, so for months the network saw cards as UNK and nothing flagged it.
These tests play real heuristic games with all registered heroes, encode every
stable boundary the way generation records it, and fail on any UNK index or on
a field that never varies outside the allowlist below.
"""

from __future__ import annotations

import pytest

from automata.agents.heuristic_agent import HeuristicAgent
from automata.harness.game_runner import run_game
from automata.models.shared_encoder.batching import collate_stable_values
from automata.models.shared_encoder.schema import StableValueTensorSchema
from automata.models.shared_encoder.schema import vocabulary_v3 as V3
from automata.observation.value_encoder import encode_stable_value
from automata.runtime.effects import register_all_effects
from automata.training.native_npz import batch_arrays
from goa2.data.heroes.registry import HeroRegistry
from goa2.domain.types import HeroID

UNK = 1

# Fields that legitimately stay constant in a few heuristic games. Anything else
# constant is information the network never gets, so the list is explicit.
CONSTANT_ALLOWED = {
    # Fixed by the map and format.
    ("GLOBAL", "map_id"),
    ("GLOBAL", "game_type"),
    ("GLOBAL", "team_count"),
    ("GLOBAL", "hero_count"),
    ("GLOBAL", "lane_count"),
    ("GLOBAL", "playable_tile_count"),
    ("TEAM", "hero_count"),
    ("LANE", "zone_count"),
    ("ENTITY", "entity_kind"),
    ("ENTITY", "is_obstacle"),
    # Rare by nature (few heroes, late game).
    ("CARD", "secondary_attack"),
    ("HERO", "wish_cast_count"),
    ("HERO", "rune_slots"),
    *(("HERO", f"rune_turn_{slot}") for slot in (1, 2, 3, 4)),  # Snorri only (v5)
    ("HERO", "active_rune"),
    ("HERO", "is_acting_piece"),
    ("UNIT", "is_acting_piece"),
    ("TEAM", "physical_piece_count"),
    ("TEAM", "minion_count"),
    ("EFFECT", "named_color"),
    ("EFFECT", "split_axis"),
    ("EFFECT", "split_value"),
    ("EFFECT", "stat_type"),
    ("EFFECT", "stat_value"),
    ("EFFECT", "scope_range"),
    ("MARKER", "marker_type"),
    ("MARKER", "value"),  # no marker at all in this game since the 05/12 heuristic changes
    # Only Min's mines are facedown and passable; since the sweep fixes of 05/12
    # this game takes another course and Min never lays them (the card still
    # reads open: tests/automata/test_heuristic_agent.py and docs/ia v97).
    ("TOKEN", "is_facedown"),
    ("TOKEN", "is_passable"),
    # Placeholders the encoder never computes yet (pending decision: they need
    # pathfinding per unit pair, a generation-speed cost).
    *(
        ("UNIT_TO_UNIT", name)
        for name in (
            "path_distance",
            "path_exists",
            "has_line_of_sight",
            "reachable",
            "threatens",
            "supports",
            "path_distance_valid",
            "has_line_of_sight_valid",
            "reachable_valid",
            "threatens_valid",
            "supports_valid",
        )
    ),
}


def _lineups() -> list[tuple[list[str], list[str]]]:
    register_all_effects()
    heroes = HeroRegistry.list_heroes()
    padded = heroes + heroes[: (-len(heroes)) % 6]
    return [(padded[i : i + 3], padded[i + 3 : i + 6]) for i in range(0, len(padded), 6)]


class _Capture:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.schema = StableValueTensorSchema.current()

    def record_boundary(self, state, boundary, *, viewer_hero_ids) -> None:  # type: ignore[no-untyped-def]
        for viewer in viewer_hero_ids[:1]:
            hero = state.get_hero(HeroID(viewer))
            observation = encode_stable_value(
                state, boundary, viewer_hero_id=viewer, perspective_team=hero.team
            )
            self.rows.append(batch_arrays(collate_stable_values([observation], schema=self.schema)))

    def record_outcome(self, **_: object) -> None:
        pass


def _play(red: list[str], blue: list[str], max_rounds: int) -> _Capture:
    capture = _Capture()
    ids = [f"hero_{name.lower()}" for name in red + blue]
    agents = {hero: HeuristicAgent(seed=i, live_hints=True) for i, hero in enumerate(ids)}
    run_game(
        red,
        blue,
        agents,
        game_type="LONG",
        seed=1,
        max_rounds=max_rounds,
        boundary_observer=capture,
    )
    assert capture.rows, "the game produced no stable boundaries"
    return capture


def _columns(capture: _Capture):  # type: ignore[no-untyped-def]
    """Yield (kind, field, values seen) for every categorical and numeric column."""
    schema = capture.schema
    for prefix, records in (("t/", schema.tokens), ("r/", schema.relationships)):
        for record in records:
            key = prefix + record.kind
            for j, feature in enumerate(record.categorical):
                values = [
                    row[key + "/categorical"][0][row[key + "/mask"][0]][:, j]
                    for row in capture.rows
                ]
                yield record.kind, feature.source, "categorical", values
            for j, feature in enumerate(record.numeric):
                values = []
                for row in capture.rows:
                    mask = row[key + "/mask"][0]
                    valid = row[key + "/numeric_valid"][0][mask][:, j]
                    values.append(row[key + "/numeric"][0][mask][:, j][valid])
                yield record.kind, feature.source, "numeric", values


def test_vocabularies_cover_every_registered_hero_and_card() -> None:
    register_all_effects()
    names = HeroRegistry.list_heroes(include_playtest=True)
    assert set(names) <= set(V3.HERO_NAMES_V3), sorted(set(names) - set(V3.HERO_NAMES_V3))
    missing = []
    for name in names:
        hero = HeroRegistry.get(name)
        cards = [*hero.deck, *(hero.spells or []), *([hero.ultimate_card] or [])]
        missing += [c.effect_id for c in cards if c and c.effect_id not in V3.CARD_EFFECT_IDS_V3]
    assert not missing, f"card effect ids missing from the v3 vocabulary: {missing}"


@pytest.mark.parametrize("red,blue", _lineups(), ids=lambda team: "-".join(team))
def test_real_games_reach_the_network_without_unknowns(red: list[str], blue: list[str]) -> None:
    capture = _play(red, blue, max_rounds=2)
    unknown = sorted(
        (kind, field)
        for kind, field, dtype, values in _columns(capture)
        if dtype == "categorical" and any((v == UNK).any() for v in values)
    )
    assert not unknown, f"fields reaching the network as UNK: {unknown}"


def test_no_field_stays_constant_outside_the_allowlist() -> None:
    capture = _play(["Ursafar", "Wuk", "Gydion"], ["Swift", "Min", "Tigerclaw"], max_rounds=40)
    constant = sorted(
        (kind, field)
        for kind, field, _, values in _columns(capture)
        if len({float(x) for v in values for x in v}) < 2
    )
    assert set(constant) <= CONSTANT_ALLOWED, (
        "fields that never vary (the network learns nothing from them): "
        f"{sorted(set(constant) - CONSTANT_ALLOWED)}"
    )
