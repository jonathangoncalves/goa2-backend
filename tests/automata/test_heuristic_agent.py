from __future__ import annotations

from types import SimpleNamespace

import pytest

import automata.agents.heuristic_agent as heuristic_module
from automata.agents.heuristic_agent import HeuristicAgent
from automata.harness.game_runner import DEFAULT_MAP
from goa2.domain.models import (
    ActionType,
    CardColor,
    CardState,
    CardTier,
    StatType,
    TeamColor,
)
from goa2.domain.models.card import Card
from goa2.domain.models.effect import (
    ActiveEffect,
    AffectsFilter,
    DurationType,
    EffectScope,
    EffectType,
    Shape,
)
from goa2.domain.models.unit import Hero
from goa2.domain.state import GameState
from goa2.domain.types import HeroID, UnitID
from goa2.engine.phases import commit_card
from goa2.engine.setup import GameSetup


def _new_game() -> tuple[GameState, Hero]:
    return _new_game_with("Xargatha")


def _new_game_with(name: str) -> tuple[GameState, Hero]:
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=[name],
        blue_heroes=["Arien"],
        game_type="QUICK",
        seed=1,
    )
    hero = state.get_hero(HeroID(f"hero_{name.lower()}"))
    assert hero is not None
    return state, hero


def test_position_score_counts_zones_away_from_the_battle_zone_on_multi_lane_maps() -> None:
    """Where the wave is, not the enemy throne: heroes used to park in the
    enemy base with nothing to do."""
    state = GameSetup.create_game(
        map_path="src/goa2/data/maps/across_the_river.json",
        red_heroes=["Razzle"],
        blue_heroes=["Arien"],
        game_type="QUICK",
        seed=31,
    )
    lane = state.board.lanes["lane_2"]
    battle = state.battle_zone_for_lane("lane_2")
    for unit in (*state.teams[TeamColor.BLUE].heroes, *state.teams[TeamColor.BLUE].minions):
        state.remove_entity(str(unit.id))
    agent = HeuristicAgent()

    def score(zone_id: str) -> float | None:
        return agent._position_score(
            state, next(iter(state.board.zones[zone_id].hexes)), TeamColor.RED
        )

    assert score(battle) > score(lane[-1])  # the enemy base is no place to wait
    assert score(battle) > score(lane[0])
    assert min(score(zone) for zone in state.board.zones) > 0.0  # beats skipping the move


def _card(hero: Hero, card_id: str) -> Card:
    return next(card for card in hero.hand if card.id == card_id)


def _place_enemy_adjacent(state: GameState, hero: Hero) -> None:
    enemy = state.get_hero(HeroID("hero_arien"))
    assert enemy is not None
    hero_position = state.get_position(str(hero.id))
    assert hero_position is not None
    adjacent = next(
        candidate
        for candidate in hero_position.neighbors()
        if state.board.is_on_map(candidate)
        and not state.board.get_tile(candidate).is_obstacle
        and not state.board.get_tile(candidate).is_occupied
    )
    state.move_unit(UnitID(str(enemy.id)), adjacent)


def test_initial_xargatha_targetless_attacks_are_interpreted_as_secondary_movement() -> None:
    state, xargatha = _new_game()
    agent = HeuristicAgent(seed=3)

    charm_score = agent.score_card(state, xargatha, _card(xargatha, "charm"))
    attack_scores = [
        agent.score_card(state, xargatha, _card(xargatha, card_id))
        for card_id in ("threatening_slash", "cleave")
    ]

    assert attack_scores == pytest.approx([charm_score, charm_score])
    assert all(score < charm_score for score in attack_scores)


@pytest.mark.parametrize("card_id", ["threatening_slash", "cleave"])
def test_targetless_attack_later_scores_as_movement_not_the_old_attack_estimate(
    card_id: str,
) -> None:
    state, xargatha = _new_game()
    state.round = 2
    agent = HeuristicAgent()

    movement_score = agent.score_card(state, xargatha, _card(xargatha, "charm"))
    score = agent.score_card(state, xargatha, _card(xargatha, card_id))

    assert score == pytest.approx(movement_score)
    assert score < movement_score  # Prefer the primary action when action values tie.
    assert score not in (11, 12)  # Previous targetless ATTACK estimates.


@pytest.mark.parametrize(
    ("card_id", "expected_score"),
    [("threatening_slash", 16), ("cleave", 19)],
)
def test_reachable_attacks_retain_their_attack_score(card_id: str, expected_score: float) -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, card_id))

    assert score == expected_score


def test_card_scoring_uses_best_of_multiple_executable_secondary_actions() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    card = Card(
        id="defensive_options",
        name="Defensive Options",
        tier=CardTier.UNTIERED,
        color=CardColor.GOLD,
        initiative=1,
        primary_action=ActionType.DEFENSE,
        secondary_actions={
            ActionType.MOVEMENT: 5,
            ActionType.SKILL: 0,
            ActionType.ATTACK: 2,
        },
        effect_id="defensive_options",
        effect_text="",
    )

    score = HeuristicAgent().score_card(state, xargatha, card)

    # The proactive primary DEFENSE is unavailable. Of the executable
    # secondaries, ATTACK (15 + 2) outranks movement and skill.
    assert score == pytest.approx(13)
    assert score < 13  # Secondary loses only the primary-action tie-break.


def test_attack_score_has_small_bounded_risk_only_when_an_earlier_card_can_escape() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    agent = HeuristicAgent()

    exposed_score = agent.score_card(state, xargatha, _card(xargatha, "threatening_slash"))
    too_fast_to_dodge_score = agent.score_card(state, xargatha, _card(xargatha, "cleave"))

    assert 2 <= 20 - exposed_score <= 4
    assert too_fast_to_dodge_score == pytest.approx(19)


def test_reversed_initiative_reverses_which_attack_is_exposed_to_dodge_risk() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    state.active_effects.append(
        ActiveEffect(
            id="reverse_time",
            source_id="hero_arien",
            effect_type=EffectType.REVERSED_INITIATIVE,
            scope=EffectScope(shape=Shape.GLOBAL, affects=AffectsFilter.ALL_HEROES),
            duration=DurationType.NEXT_TURN,
            created_at_turn=state.turn - 1,
            created_at_round=state.round,
            is_active=True,
        )
    )

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "cleave"))

    assert 2 <= 19 - score <= 4


def test_publicly_played_earlier_movement_cards_are_not_counted_as_remaining() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    spent_ids = {"noble_blade", "aspiring_duelist", "dangerous_current"}
    spent = [card for card in arien.hand if str(card.id) in spent_ids]
    for card in spent:
        arien.hand.remove(card)
        card.state = CardState.RESOLVED
        card.is_facedown = False
    arien.played_cards = spent

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert score == pytest.approx(20)


def test_movement_restriction_removes_dodge_risk() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    state.active_effects.append(
        ActiveEffect(
            id="movement_lock",
            source_id=str(xargatha.id),
            effect_type=EffectType.PETRIFY,
            scope=EffectScope(shape=Shape.GLOBAL, affects=AffectsFilter.ENEMY_HEROES),
            restrictions=[ActionType.MOVEMENT],
            duration=DurationType.THIS_ROUND,
            created_at_turn=state.turn,
            created_at_round=state.round,
            is_active=True,
        )
    )

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert score == pytest.approx(20)


def test_ranged_attack_uses_its_actual_range_for_escape_risk() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    ranged_attack = Card(
        id="ranged_test_attack",
        name="Ranged Test Attack",
        tier=CardTier.UNTIERED,
        color=CardColor.GOLD,
        initiative=7,
        primary_action=ActionType.ATTACK,
        primary_action_value=5,
        secondary_actions={},
        effect_id="ranged_test_attack",
        effect_text="",
        is_ranged=True,
        range_value=3,
        state=CardState.HAND,
        is_facedown=False,
    )

    agent = HeuristicAgent()
    score = agent.score_card(state, xargatha, ranged_attack)
    no_escape_score = agent.score_card(
        state,
        xargatha,
        ranged_attack.model_copy(update={"range_value": 20}),
    )

    assert 2 <= 20 - score <= 4
    assert no_escape_score == pytest.approx(20)


def test_legal_minion_target_makes_attack_dodge_risk_zero() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    hero_position = state.get_position(str(xargatha.id))
    assert hero_position is not None
    minion = state.teams[TeamColor.BLUE].minions[1]
    minion_destination = next(
        candidate
        for candidate in hero_position.neighbors()
        if state.board.is_on_map(candidate)
        and not state.board.get_tile(candidate).is_obstacle
        and not state.board.get_tile(candidate).is_occupied
    )
    state.move_unit(UnitID(str(minion.id)), minion_destination)

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert score == pytest.approx(20)


@pytest.mark.parametrize(
    ("risky_card_ids", "expected_penalty"),
    [
        ((), 0),
        (("noble_blade",), 2),
        (("noble_blade", "aspiring_duelist"), 3),
        (("noble_blade", "aspiring_duelist", "dangerous_current"), 4),
    ],
)
def test_dodge_risk_count_maps_to_bounded_penalty(
    monkeypatch: pytest.MonkeyPatch,
    risky_card_ids: tuple[str, ...],
    expected_penalty: int,
) -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    candidates = [card for card in arien.hand if str(card.id) in risky_card_ids]
    agent = HeuristicAgent()
    monkeypatch.setattr(agent, "_public_target_loadouts", lambda *args, **kwargs: [candidates])

    score = agent.score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert 20 - score == expected_penalty


@pytest.mark.parametrize("tie_breaker", [TeamColor.RED, TeamColor.BLUE])
def test_equal_initiative_uses_both_tie_break_teams(tie_breaker: TeamColor) -> None:
    state, xargatha = _new_game()
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    state.tie_breaker_team = tie_breaker

    assert HeuristicAgent._initiative_resolves_before(state, arien, 8, xargatha, 8) is (
        tie_breaker == TeamColor.BLUE
    )
    assert HeuristicAgent._initiative_resolves_before(state, xargatha, 8, arien, 8) is (
        tie_breaker == TeamColor.RED
    )


@pytest.mark.parametrize(
    ("reversed_initiative", "first", "second", "expected"),
    [
        (False, 9, 8, True),
        (False, 8, 9, False),
        (True, 9, 8, False),
        (True, 8, 9, True),
    ],
)
def test_initiative_direction_handles_both_orders_when_reversed(
    reversed_initiative: bool,
    first: int,
    second: int,
    expected: bool,
) -> None:
    state, xargatha = _new_game()
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    if reversed_initiative:
        state.active_effects.append(
            ActiveEffect(
                id="reverse_time",
                source_id="hero_arien",
                effect_type=EffectType.REVERSED_INITIATIVE,
                scope=EffectScope(shape=Shape.GLOBAL, affects=AffectsFilter.ALL_HEROES),
                duration=DurationType.NEXT_TURN,
                created_at_turn=state.turn - 1,
                created_at_round=state.round,
                is_active=True,
            )
        )

    assert (
        HeuristicAgent._initiative_resolves_before(state, arien, first, xargatha, second)
        is expected
    )


def test_nonstandard_public_inference_uses_only_minimum_uncertainty_penalty() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    arien.name = "Dodger"  # Explicitly excluded from ordinary loadout inference.

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert 20 - score == 2


def test_inconsistent_public_inference_uses_only_minimum_uncertainty_penalty() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    arien.level = 2
    arien.items = {StatType.DEFENSE: 2}  # Impossible after one ordinary upgrade.

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert 20 - score == 2


def test_score_card_computes_targets_and_public_knowledge_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=["Xargatha"],
        blue_heroes=["Arien", "Wasp"],
        game_type="QUICK",
        seed=1,
    )
    xargatha = state.get_hero(HeroID("hero_xargatha"))
    assert xargatha is not None
    origin = state.get_position(str(xargatha.id))
    assert origin is not None
    open_neighbors = [
        candidate
        for candidate in origin.neighbors()
        if state.board.is_on_map(candidate)
        and not state.board.get_tile(candidate).is_obstacle
        and not state.board.get_tile(candidate).is_occupied
    ]
    for target_id, destination in zip(("hero_arien", "hero_wasp"), open_neighbors[:2], strict=True):
        state.move_unit(UnitID(target_id), destination)

    agent = HeuristicAgent()
    target_calls = 0
    knowledge_calls = 0
    original_targets = agent._legal_attack_targets
    original_knowledge = heuristic_module.build_public_card_knowledge

    def counted_targets(*args, **kwargs):
        nonlocal target_calls
        target_calls += 1
        return original_targets(*args, **kwargs)

    def counted_knowledge(*args, **kwargs):
        nonlocal knowledge_calls
        knowledge_calls += 1
        return original_knowledge(*args, **kwargs)

    monkeypatch.setattr(agent, "_legal_attack_targets", counted_targets)
    monkeypatch.setattr(heuristic_module, "build_public_card_knowledge", counted_knowledge)

    agent.score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert target_calls == 1
    assert knowledge_calls == 1


def test_safest_of_multiple_hero_targets_sets_attack_risk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=["Xargatha"],
        blue_heroes=["Arien", "Wasp"],
        game_type="QUICK",
        seed=1,
    )
    xargatha = state.get_hero(HeroID("hero_xargatha"))
    assert xargatha is not None
    origin = state.get_position(str(xargatha.id))
    assert origin is not None
    open_neighbors = [
        candidate
        for candidate in origin.neighbors()
        if state.board.is_on_map(candidate)
        and not state.board.get_tile(candidate).is_obstacle
        and not state.board.get_tile(candidate).is_occupied
    ]
    for target_id, destination in zip(("hero_arien", "hero_wasp"), open_neighbors[:2], strict=True):
        state.move_unit(UnitID(target_id), destination)

    agent = HeuristicAgent()

    def target_penalty(_state, _attacker, _card, _source, target_id, _range, **_kwargs):
        return 4.0 if target_id == "hero_arien" else 2.0

    monkeypatch.setattr(agent, "_target_dodge_risk_penalty", target_penalty)

    score = agent.score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert 20 - score == 2


def test_public_reveal_narrows_upgraded_hypothesis_and_replaces_starting_card(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    arien.level = 2
    arien.items = {StatType.DEFENSE: 1}
    state.record_public_revealed_card(arien.id, "magical_current")
    agent = HeuristicAgent()
    seen_ids: set[str] = set()

    def only_upgrades_can_dodge(_state, _attacker, _initiative, candidate, *args):
        seen_ids.add(str(candidate.id))
        return str(candidate.id) in {"magical_current", "raging_stream"}

    monkeypatch.setattr(agent, "_card_can_dodge_before_attack", only_upgrades_can_dodge)

    score = agent.score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert 20 - score == 2
    assert "magical_current" in seen_ids
    assert "raging_stream" not in seen_ids
    assert "liquid_leap" not in seen_ids


def test_faceup_current_and_extra_turn_cards_are_publicly_unavailable() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    risky = {
        str(card.id): card
        for card in arien.hand
        if str(card.id) in {"noble_blade", "aspiring_duelist", "dangerous_current"}
    }
    for card in risky.values():
        arien.hand.remove(card)
        card.state = CardState.UNRESOLVED
        card.is_facedown = False
    arien.current_turn_card = risky["noble_blade"]
    arien.extra_turn_card = risky["aspiring_duelist"]
    arien.played_cards = [risky["dangerous_current"]]

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert score == 20


def test_multi_piece_hero_target_uses_its_owner_public_loadout() -> None:
    state = GameSetup.create_game(
        map_path=DEFAULT_MAP,
        red_heroes=["Xargatha"],
        blue_heroes=["Razzle"],
        game_type="QUICK",
        seed=1,
    )
    xargatha = state.get_hero(HeroID("hero_xargatha"))
    razzle = state.get_hero(HeroID("hero_razzle"))
    assert xargatha is not None and razzle is not None
    piece_id = state.get_piece_ids(str(razzle.id))[0]
    origin = state.get_position(str(xargatha.id))
    assert origin is not None
    destination = next(
        candidate
        for candidate in origin.neighbors()
        if state.board.is_on_map(candidate)
        and not state.board.get_tile(candidate).is_obstacle
        and not state.board.get_tile(candidate).is_occupied
    )
    state.move_unit(UnitID(piece_id), destination)

    score = HeuristicAgent().score_card(state, xargatha, _card(xargatha, "threatening_slash"))

    assert 20 - score == 4


def test_attack_dodge_risk_is_invariant_to_hidden_commitment_from_level_two_baseline() -> None:
    state, xargatha = _new_game()
    _place_enemy_adjacent(state, xargatha)
    arien = state.get_hero(HeroID("hero_arien"))
    assert arien is not None
    arien.level = 2
    arien.items = {StatType.DEFENSE: 1}
    first, second = arien.hand[:2]
    agent = HeuristicAgent()
    attack = _card(xargatha, "threatening_slash")

    baseline_score = agent.score_card(state, xargatha, attack)
    commit_card(state, arien.id, first)
    first_score = agent.score_card(state, xargatha, attack)
    arien.unplay_card(first)
    arien.current_turn_card = None
    del state.pending_inputs[arien.id]
    commit_card(state, arien.id, second)
    second_score = agent.score_card(state, xargatha, attack)

    assert baseline_score == first_score == second_score


def test_away_from_the_fight_moving_and_a_skill_score_alike() -> None:
    """Which is worth more in round 1 depends on the hero (Gydion's or Snorri's
    silver skill), so the heuristic leaves it to the search."""
    state, xargatha = _new_game()
    agent = HeuristicAgent()

    assert agent.score_card(state, xargatha, _card(xargatha, "charm")) == agent.score_card(
        state, xargatha, _card(xargatha, "stone_gaze")
    )


def test_targetless_attack_with_card_text_scores_like_a_hold() -> None:
    """The bot must not pick an attack that cannot hit anything over moving."""
    state, silverarrow = _new_game_with("Silverarrow")
    card = _card(silverarrow, "shoot_and_scoot")
    silverarrow.current_turn_card = card
    state.current_actor_id = silverarrow.id
    option = SimpleNamespace(metadata={"type": ActionType.ATTACK, "value": 3})

    score = HeuristicAgent()._basic_attack_score(
        state, option, str(silverarrow.id), str(silverarrow.id), fallback=5.0
    )

    assert score == 0.0


def _defense_request(needed: int, values: dict[str, int]):
    from goa2.domain.input import InputOption, InputRequestType, create_input_request

    options = [
        InputOption(id=card_id, text=card_id, metadata={"defense_value": value})
        for card_id, value in values.items()
    ]
    options.append(InputOption(id="PASS", text="PASS"))
    return create_input_request(
        request_type=InputRequestType.SELECT_CARD_OR_PASS,
        player_id="hero_xargatha",
        prompt="Defend",
        options=options,
        defense_needed=needed,
    )


def test_defense_blocks_with_the_card_that_covers_the_attack_with_least_to_spare() -> None:
    state, _ = _new_game()
    request = _defense_request(4, {"weak": 3, "exact": 4, "strong": 6})
    assert HeuristicAgent().choose_input(state, request) == "exact"


def test_defense_passes_when_no_card_can_block() -> None:
    """Defending below the attack still means defeat, and loses the card."""
    state, _ = _new_game()
    request = _defense_request(7, {"weak": 3, "strong": 6})
    assert HeuristicAgent().choose_input(state, request) == "PASS"


def test_live_hints_open_with_the_heros_expert_card_and_training_does_not() -> None:
    state, gydion = _new_game_with("Gydion")

    live = HeuristicAgent(seed=1, live_hints=True).choose_planning(state, gydion).card
    plain = HeuristicAgent(seed=1)

    assert live.id == "prepare_spells"
    # Training keeps no per-hero opening: the silver card ties with the others.
    scores = {card.id: plain.score_card(state, gydion, card) for card in gydion.hand}
    assert scores["prepare_spells"] <= max(scores.values())
    assert len({round(score, 6) for score in scores.values()}) <= 2


def test_live_hints_keep_attack_cards_and_prefer_moving_away_from_the_fight() -> None:
    state, silverarrow = _new_game_with("Silverarrow")
    agent = HeuristicAgent(live_hints=True)
    score = {card.id: agent.score_card(state, silverarrow, card) for card in silverarrow.hand}

    # disorient (green skill that can move) over snap_shot (red attack, no target).
    assert score["disorient"] > score["snap_shot"]


def test_a_defeated_hero_respawns_when_it_can() -> None:
    """Swift passed his respawn once (game 76c6daf1fb4c) with nothing to gain."""
    from goa2.domain.input import InputRequestType, create_input_request

    state, _ = _new_game()
    request = create_input_request(
        request_type=InputRequestType.CHOOSE_RESPAWN,
        player_id="hero_xargatha",
        prompt="Respawn?",
        options=["RESPAWN", "PASS"],
    )
    assert HeuristicAgent().choose_input(state, request) == "RESPAWN"


def test_live_hints_prefer_fast_travel_unless_walking_reaches_enemies_or_does_more() -> None:
    """The consensus (Jonathan, 29/11/2026): fast travel usually beats walking."""
    state, hero = _new_game()
    agent = HeuristicAgent(live_hints=True)
    here = state.get_position(str(hero.id))
    here_zone = state.board.get_zone_for_hex(here)
    elsewhere = next(
        h for zone_id, zone in state.board.zones.items() if zone_id != here_zone for h in zone.hexes
    )
    both = SimpleNamespace(
        options=[SimpleNamespace(id="MOVEMENT"), SimpleNamespace(id="FAST_TRAVEL")]
    )
    plain = next(c for c in hero.hand if c.primary_action != ActionType.MOVEMENT)

    def prefers_fast_travel(request, card, destinations, enemies) -> bool:
        return agent._fast_travel_beats_walking(state, request, card, here, destinations, enemies)

    assert prefers_fast_travel(both, plain, [here, elsewhere], [])
    # Walking reaches another zone holding an enemy unit: no preference.
    assert not prefers_fast_travel(both, plain, [here, elsewhere], [elsewhere])
    # The card's own movement does something: no preference.
    moving = plain.model_copy(update={"primary_action": ActionType.MOVEMENT})
    assert not prefers_fast_travel(both, moving, [here], [])
    # No fast travel offered: nothing to prefer.
    only_walk = SimpleNamespace(options=[SimpleNamespace(id="MOVEMENT")])
    assert not prefers_fast_travel(only_walk, plain, [here], [])


def test_an_enemy_hero_and_an_enemy_minion_are_equal_targets() -> None:
    """Which kill matters more is left to the search and to training."""
    state, xargatha = _new_game()
    zone = state.board.zones[next(iter(state.battle_zones.values()))]
    free = next(
        h
        for h in zone.hexes
        if not state.board.get_tile(h).is_obstacle and not state.board.get_tile(h).is_occupied
    )
    state.move_unit(UnitID("hero_arien"), free)
    minion = next(
        m
        for m in state.teams[TeamColor.BLUE].minions
        if state.get_position(str(m.id)) in zone.hexes
    )
    agent = HeuristicAgent()

    hero_score = agent._unit_id_score(state, "hero_arien", xargatha.team)
    minion_score = agent._unit_id_score(state, str(minion.id), xargatha.team)

    assert hero_score == minion_score


def test_an_immune_heavy_is_not_an_enemy_to_close_in_on() -> None:
    """Live 02/12: bots kept ending moves next to an immune heavy minion. Not even
    one kill from open (05/12: three bots stood at it, nobody hit the supporter);
    the last supporter pulls instead."""
    from goa2.domain.models import Minion, MinionType

    state = GameSetup.create_game(DEFAULT_MAP, ["Wasp"], ["Arien"], game_type="LONG", seed=1)
    blue = state.teams[TeamColor.BLUE]
    heavy = next((m for m in blue.minions if m.type == MinionType.HEAVY), None)
    assert isinstance(heavy, Minion) and heavy.id in state.entity_locations
    heavy_hex = state.get_position(str(heavy.id))
    others = [m for m in blue.minions if m.id != heavy.id and m.id in state.entity_locations]
    assert len(others) >= 2
    agent = HeuristicAgent(seed=1)

    assert heavy_hex not in agent._enemy_positions(state, TeamColor.RED)  # well protected

    for minion in others[1:]:
        state.remove_entity(minion.id)
    enemies = agent._enemy_positions(state, TeamColor.RED)
    assert heavy_hex not in enemies  # one kill from open: still immune
    assert state.get_position(str(others[0].id)) in enemies  # its supporter pulls

    state.remove_entity(others[0].id)
    assert heavy_hex in agent._enemy_positions(state, TeamColor.RED)  # alone: fair game


def _swift_facing(minion_at: tuple[int, int, int]) -> GameState:
    from automata.runtime.effects import register_all_effects
    from tests.engine.effects.builders import EffectScenarioBuilder

    register_all_effects()

    disk = [(q, r, -q - r) for q in range(-5, 6) for r in range(-5, 6) if abs(q + r) <= 5]
    return (
        EffectScenarioBuilder()
        .with_hexes(disk)
        .red_hero("hero_swift", at=(0, 0, 0))
        .blue_minion("blue_minion", at=minion_at)
        .build()
    )


@pytest.mark.parametrize(("minion_at", "attacks"), [((2, 2, -4), False), ((4, 0, -4), True)])
def test_an_attack_counts_only_with_a_target_its_card_text_allows(minion_at, attacks) -> None:
    """Live 02/12 (463973bfcabd): Snipe ("at maximum range, and in a straight
    line") scored as an attack on any enemy within 4 spaces."""
    from tests.engine.effects.builders import hero_card

    state = _swift_facing(minion_at)
    swift = state.get_hero(HeroID("hero_swift"))
    assert swift is not None

    score = HeuristicAgent(seed=1).score_card(state, swift, hero_card("Swift", "snipe"))

    assert (score >= 15) is attacks


@pytest.mark.parametrize(("minion_at", "attacks"), [((2, 2, -4), False), ((4, 0, -4), True)])
def test_reload_scores_as_the_attack_it_repeats(minion_at, attacks) -> None:
    """Reload! performs the rightmost resolved card: an attack with a target
    there is an attack, not a plain skill."""
    from tests.engine.effects.builders import hero_card

    state = _swift_facing(minion_at)
    swift = state.get_hero(HeroID("hero_swift"))
    assert swift is not None
    snipe = hero_card("Swift", "snipe")
    snipe.state = CardState.RESOLVED
    swift.played_cards = [snipe]

    score = HeuristicAgent(seed=1).score_card(state, swift, hero_card("Swift", "reload"))

    assert (score >= 15) is attacks


@pytest.mark.parametrize(("board_length", "attacks"), [(2, False), (3, True)])
def test_an_attack_whose_target_is_the_cards_first_choice_uses_that_choices_rules(
    board_length, attacks
) -> None:
    """Live 03/12 (ab482f6d7775, R4T1): Blink Strike needs an empty space behind
    the adjacent enemy; with terrain there it still scored as an attack."""
    from automata.runtime.effects import register_all_effects
    from tests.engine.effects.builders import EffectScenarioBuilder, hero_card

    register_all_effects()
    state = (
        EffectScenarioBuilder()
        .line_board(length=board_length)
        .red_hero("hero_tigerclaw", at=(0, 0, 0))
        .blue_minion("blue_minion", at=(1, 0, -1))
        .build()
    )
    tigerclaw = state.get_hero(HeroID("hero_tigerclaw"))
    assert tigerclaw is not None

    score = HeuristicAgent(seed=1).score_card(
        state, tigerclaw, hero_card("Tigerclaw", "blink_strike")
    )

    assert (score >= 15) is attacks


def _line_state(hero: str, enemy_at: tuple[int, int, int], length: int = 6) -> GameState:
    from automata.runtime.effects import register_all_effects
    from tests.engine.effects.builders import EffectScenarioBuilder

    register_all_effects()
    return (
        EffectScenarioBuilder()
        .line_board(length=length)
        .red_hero(f"hero_{hero.lower()}", at=(0, 0, 0))
        .blue_hero("blue_hero", at=enemy_at)
        .build()
    )


@pytest.mark.parametrize(
    ("hero", "card_id", "enemy_at", "attacks"),
    [
        # Tree Slam on a hero needs a tree next to Wuk to remove: none here.
        ("Wuk", "tree_slam", (1, 0, -1), False),
        # Mad Dash moves 2 first, then attacks: the text sees past the move.
        ("Brogan", "mad_dash", (3, 0, -3), True),
        # Combat Reflexes may move 1 before attacking an adjacent unit.
        ("Tigerclaw", "combat_reflexes", (2, 0, -2), True),
        ("Tigerclaw", "combat_reflexes", (4, 0, -4), False),
        # Throwing Axe: "you may discard a card; if you do, target in range".
        ("Brogan", "throwing_axe", (2, 0, -2), True),
    ],
)
def test_both_card_checks_read_what_the_card_text_can_do(hero, card_id, enemy_at, attacks) -> None:
    """Audit 03/12: the quick checks misjudged 11.5% of cards in hand. The exact
    mode asks the engine's own card menu (the real decision); the quick one,
    used inside simulations, walks the card's text on the live position. Both
    agree; an attack with no one within reach of its move is no attack."""
    from tests.engine.effects.builders import hero_card

    state = _line_state(hero, enemy_at)
    me = state.get_hero(HeroID(f"hero_{hero.lower()}"))
    assert me is not None
    card = hero_card(hero, card_id)

    cheap = HeuristicAgent(seed=1).score_card(state, me, card)
    exact = HeuristicAgent(seed=1, exact_cards=True).score_card(state, me, card)

    assert (cheap >= 15) is attacks
    assert (exact >= 15) is attacks


@pytest.mark.parametrize(
    ("minion_at", "action"),
    [((1, 0, -1), "ATTACK"), ((4, 0, -4), None)],
)
def test_spell_school_is_read_through_its_prepared_spells(minion_at, action) -> None:
    """Gydion's Lesser Evocation casts Burning Hands (attack an adjacent unit)
    or Fireball; with only Burning Hands prepared and no one adjacent it has
    nothing to cast, so the engine does not offer it. With a target it scores
    as the spell's attack."""
    from automata.runtime.effects import register_all_effects
    from goa2.domain.models import CardState
    from tests.engine.effects.builders import EffectScenarioBuilder
    from tests.engine.effects.gydion_common import fresh_gydion, gydion_card

    register_all_effects()
    state = (
        EffectScenarioBuilder()
        .line_board(length=6)
        .red_hero("hero_gydion", at=(0, 0, 0))
        .blue_minion("enemy_minion", at=minion_at)
        .build()
    )
    me = state.get_hero(HeroID("hero_gydion"))
    assert me is not None
    me.spells = [spell.model_copy(deep=True) for spell in fresh_gydion().spells]
    for spell in me.spells:
        if spell.id == "burning_hands":
            spell.state, spell.is_facedown = CardState.SPELLBOOK, True
    card = gydion_card("lesser_evocation")
    card.is_facedown = False  # in hand, face up to its owner

    for agent in (HeuristicAgent(seed=1), HeuristicAgent(seed=1, exact_cards=True)):
        primary = [a.name for _, is_primary, a in agent.card_actions(state, me, card) if is_primary]
        assert primary == ([action] if action else [])


def test_a_yes_no_prompt_prefers_doing_the_optional_part() -> None:
    from goa2.domain.input import InputOption, InputRequestType, create_input_request

    request = create_input_request(
        InputRequestType.CONFIRM_PASSIVE,
        "hero_nebkher",
        prompt="Laugh diabolically?",
        options=[InputOption(id="NO", text="No"), InputOption(id="YES", text="Yes")],
    )
    agent = HeuristicAgent(seed=0)
    state = SimpleNamespace()
    assert agent.score_option(state, request, request.options[1]) > agent.score_option(
        state, request, request.options[0]
    )
    assert agent.choose_input(state, request) == "YES"


def test_in_its_own_base_a_hero_is_engaged_only_when_the_fight_is_beside_it() -> None:
    """05/12: Tali spent three turns placing ice at home with the fight in Mid.
    Next to the base (the beach) the fight may still keep a hero there."""
    from goa2.engine.topology import get_topology_service

    state = GameSetup.create_game(DEFAULT_MAP, ["Tali"], ["Min"], game_type="LONG", seed=1)
    tali = state.get_hero(HeroID("hero_tali"))
    assert tali is not None
    own = state.get_positions("hero_tali")
    beach = state.board.zones["RedBeach" if tali.team == TeamColor.RED else "BlueBeach"]
    topology = get_topology_service()
    near = min(
        (
            h
            for h in beach.hexes
            if state.board.get_tile(h) and not state.board.get_tile(h).is_obstacle
        ),
        key=lambda h: topology.distance(own[0], h, state),
    )
    state.place_entity("hero_min", near)
    agent = HeuristicAgent(seed=0, live_hints=True)
    assert agent._enemy_hero_in_reach(state, tali, own)

    state.battle_zones = {lane: "Mid" for lane in state.battle_zones}
    assert not agent._engaged(state, tali, own)  # fight far away: leave the base

    state.battle_zones = {lane: beach.id for lane in state.battle_zones}
    assert agent._engaged(state, tali, own)  # fight on the beach beside it


def test_a_choose_one_mode_is_scored_by_what_it_does() -> None:
    """05/12: Trinkets moved and placed the Turret with Rapid Redeployment
    instead of defeating the unprotected heavy beside him; both modes scored 0."""
    import goa2.scripts.trinkets_effects  # noqa: F401 - registers the card's effect
    from goa2.domain.input import InputRequestType
    from tests.engine.effects.builders import EffectScenarioBuilder, hero_card
    from tests.engine.effects.runner import run_card

    state = (
        EffectScenarioBuilder()
        .line_board(length=5)  # room ahead to move and place the Turret
        .red_hero(
            "hero_trinkets", at=(1, 0, -1), current_card=hero_card("Trinkets", "rapid_redeployment")
        )
        .blue_minion("blue_minion", at=(0, 0, 0))
        .with_actor("hero_trinkets")
        .build()
    )
    run = run_card(state, "hero_trinkets")
    run.expect_input(InputRequestType.CHOOSE_ACTION).choose("SKILL")
    request = run.expect_input(InputRequestType.SELECT_NUMBER).latest_request
    assert request is not None
    agent = HeuristicAgent(seed=0, live_hints=True)
    scores = {str(o.id): agent.score_option(state, request, o) for o in request.options}
    assert scores["2"] > scores["1"]  # defeat the minion beats move-and-place
    assert "blue_minion" in state.entity_locations  # tried on a copy only

    # The rule of thumb itself still tries the other mode now and then.
    picks = {
        HeuristicAgent(seed=s, live_hints=True).choose_input(state, request) for s in range(40)
    }
    assert picks == {1, 2}


def test_widget_wants_pyro_near_the_fight_not_at_home() -> None:
    """05/12: Widget never played Dragon Bond, so Pyro never came and his Pyro
    skills only moved him. The push holds near a battle zone with Pyro out of
    play; in the base it is useless (Jonathan)."""
    from goa2.domain.models.enums import TokenType

    state = GameSetup.create_game(DEFAULT_MAP, ["Widget"], ["Min"], game_type="LONG", seed=1)
    widget = state.get_hero(HeroID("hero_widget"))
    assert widget is not None
    bond = next(c for c in widget.deck if c.id == "dragon_bond")
    agent = HeuristicAgent(seed=0, live_hints=True)

    def bonus() -> float:
        here = state.get_positions("hero_widget")
        return agent._live_card_hint(state, widget, bond, here, {ActionType.SKILL})

    state.battle_zones = {lane: "Mid" for lane in state.battle_zones}
    assert bonus() == 0.0  # at home, the fight in Mid: no push

    free = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]
    state.place_entity("hero_widget", free[0])
    assert bonus() > 0.0  # in the fight without Pyro: push

    pyro = state.token_pool[TokenType.PYRO][0]
    state.place_entity(str(pyro.id), free[1])
    assert bonus() == 0.0  # Pyro already in play


def test_clearing_tokens_retrieving_and_helping_allies_are_scored() -> None:
    """05/12: Tali cleared Widget's Pyro (scored 0 like an enemy token); card
    retrieval and ally-only choices tied with skipping and were skipped."""
    import automata.agents.heuristic_agent as H
    from goa2.domain.input import InputRequestType, create_input_request
    from goa2.domain.models.enums import TokenType
    from goa2.engine.topology import get_topology_service

    state = GameSetup.create_game(
        DEFAULT_MAP, ["Tali", "Widget"], ["Min"], game_type="LONG", seed=1
    )
    tali = state.get_hero(HeroID("hero_tali"))
    assert tali is not None and tali.team is not None
    free = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]
    state.place_entity("hero_tali", free[0])
    near = next(h for h in free[1:] if get_topology_service().distance(free[0], h, state) == 1)
    pyro = state.token_pool[TokenType.PYRO][0]
    pyro.owner_id = HeroID("hero_widget")
    state.place_entity(str(pyro.id), near)
    agent = HeuristicAgent(seed=0, live_hints=True)
    clear = create_input_request(
        request_type=InputRequestType.SELECT_UNIT,
        player_id="hero_tali",
        prompt="Select tokens to clear. (0/6)",
        options=[str(pyro.id)],
        can_skip=True,
    )
    assert agent.score_option(state, clear, clear.options[0]) < 0
    assert agent.choose_input(state, clear) == "SKIP"
    assert not H._enemy_token_in_reach(state, "hero_tali", tali.team)
    pyro.owner_id = HeroID("hero_min")  # an enemy's token: clear it
    assert agent.score_option(state, clear, clear.options[0]) > 0
    assert H._enemy_token_in_reach(state, "hero_tali", tali.team)

    gone, kept = tali.hand[0], tali.hand[1]
    tali.discard_card(gone)
    retrieve = create_input_request(
        request_type=InputRequestType.SELECT_CARD,
        player_id="hero_tali",
        prompt="Select a discarded card to retrieve (optional)",
        options=[str(gone.id)],
        can_skip=True,
    )
    assert agent.score_option(state, retrieve, retrieve.options[0]) > 0
    from_hand = create_input_request(
        request_type=InputRequestType.SELECT_CARD,
        player_id="hero_tali",
        prompt="Discard a card",
        options=[str(kept.id)],
    )
    assert agent.score_option(state, from_hand, from_hand.options[0]) == 0.0

    ally = create_input_request(
        request_type=InputRequestType.SELECT_UNIT,
        player_id="hero_tali",
        prompt="Select a friendly hero with a discarded card",
        options=["hero_widget"],
        can_skip=True,
    )
    assert agent.score_option(state, ally, ally.options[0]) > 0


def test_mortimer_wants_zombies_in_the_fight() -> None:
    """05/12 (Jonathan): Mortimer puts zombies in the battle zone, like Widget's
    Pyro: Awaken! gets the push while no zombie is in a battle zone and it can
    place one there (beside him, or on a spawn point in radius)."""
    from goa2.domain.models.enums import TokenType

    state = GameSetup.create_game(DEFAULT_MAP, ["Mortimer"], ["Min"], game_type="LONG", seed=1)
    mortimer = state.get_hero(HeroID("hero_mortimer"))
    assert mortimer is not None
    awaken = next(c for c in mortimer.deck if c.id == "awaken")
    agent = HeuristicAgent(seed=0, live_hints=True)

    def bonus() -> float:
        here = state.get_positions("hero_mortimer")
        return agent._live_card_hint(state, mortimer, awaken, here, {ActionType.SKILL})

    state.battle_zones = {lane: "Mid" for lane in state.battle_zones}
    assert bonus() == 0.0  # at home, the fight in Mid
    mid = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]
    state.place_entity("hero_mortimer", mid[0])
    assert bonus() > 0.0  # in the fight, no zombie there
    zombies = state.token_pool[TokenType.ZOMBIE]
    home = next(
        h for h in state.board.zones["RedBase"].hexes if not state.board.get_tile(h).is_obstacle
    )
    state.place_entity(str(zombies[0].id), home)
    assert bonus() > 0.0  # a zombie far from the fight does not count
    state.place_entity(str(zombies[1].id), mid[1])
    assert bonus() == 0.0  # one in the fight already


def test_wuk_and_trinkets_want_their_pieces_in_the_fight() -> None:
    """05/12 (Jonathan): Wuk's trees and Trinkets' Turret work like Widget's
    Pyro and Mortimer's zombies."""
    from goa2.domain.models.enums import TokenType

    state = GameSetup.create_game(
        DEFAULT_MAP, ["Wuk", "Trinkets"], ["Min"], game_type="LONG", seed=1
    )
    agent = HeuristicAgent(seed=0, live_hints=True)
    state.battle_zones = {lane: "Mid" for lane in state.battle_zones}
    mid = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]
    for name, card_id in (("wuk", "mystic_saplings"), ("trinkets", "salvage_parts")):
        hero = state.get_hero(HeroID(f"hero_{name}"))
        assert hero is not None
        card = next(c for c in hero.deck if c.id == card_id)

        def bonus(hero: object = hero, card: object = card, name: str = name) -> float:
            here = state.get_positions(f"hero_{name}")
            return agent._live_card_hint(state, hero, card, here, {ActionType.SKILL})

        assert bonus() == 0.0, name  # at home, the fight in Mid
        state.place_entity(f"hero_{name}", mid[0] if name == "wuk" else mid[5])
        assert bonus() > 0.0, name  # in the fight without the pieces

    tree = state.token_pool[TokenType.TREE][0]
    state.place_entity(str(tree.id), mid[1])
    hero = state.get_hero(HeroID("hero_wuk"))
    assert hero is not None
    saplings = next(c for c in hero.deck if c.id == "mystic_saplings")
    assert (
        agent._live_card_hint(state, hero, saplings, state.get_positions("hero_wuk"), set()) == 0.0
    )


# --- Sweep of 05/12: the nine extremes (docs/ia, "Força dos heróis") -------------


def _attack_on_tigerclaw(ranged: bool):  # type: ignore[no-untyped-def]
    """Tigerclaw holding only Dodge ("Block a ranged attack"), attacked for 4."""
    from automata.runtime.effects import register_all_effects
    from goa2.domain.models import GamePhase
    from goa2.engine.handler import push_steps
    from goa2.engine.session import GameSession
    from goa2.engine.steps import AttackSequenceStep
    from goa2.engine.topology import get_topology_service

    register_all_effects()
    state = GameSetup.create_game(
        DEFAULT_MAP, ["Tigerclaw"], ["Silverarrow"], game_type="LONG", seed=1
    )
    tigerclaw = state.get_hero(HeroID("hero_tigerclaw"))
    assert tigerclaw is not None
    free = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]
    state.place_entity("hero_tigerclaw", free[0])
    distance = 2 if ranged else 1
    near = next(
        h for h in free[1:] if get_topology_service().distance(free[0], h, state) == distance
    )
    state.place_entity("hero_silverarrow", near)
    tigerclaw.hand = [next(c for c in tigerclaw.deck if c.id == "dodge")]
    state.phase = GamePhase.RESOLUTION
    state.current_actor_id = HeroID("hero_silverarrow")
    state.execution_context["victim"] = "hero_tigerclaw"
    attack = AttackSequenceStep(damage=4, range_val=3, is_ranged=ranged, target_id_key="victim")
    push_steps(state, [attack])
    request = GameSession(state).advance().input_request
    assert request is not None and request.request_type.value == "SELECT_CARD_OR_PASS"
    return state, request


@pytest.mark.parametrize(("ranged", "expected"), [(True, "dodge"), (False, "PASS")])
def test_a_defense_with_text_is_played_on_a_copy_not_read_by_its_number(ranged, expected) -> None:
    """Dodge has no printed defense; read as 0 it lost to passing, and Tigerclaw
    died holding the block in 48 of 190 deaths. Rehearsed, it blocks a ranged
    attack and is useless against a melee one."""
    state, request = _attack_on_tigerclaw(ranged)
    assert HeuristicAgent(seed=0).choose_input(state, request) == expected


def test_upgrades_draw_among_every_card_offered_or_try_them_on_a_copy(monkeypatch) -> None:
    """It always took the first card of the attack color: half the tier II/III
    cards never played (Misa kept an attack-3 card)."""
    from goa2.domain.input import InputRequestType, create_input_request

    state, hero = _new_game()
    groups = [{"pair": ["a", "b"]}, {"pair": ["c", "d"]}]
    request = create_input_request(
        request_type=InputRequestType.UPGRADE_PHASE,
        player_id="simultaneous",
        prompt="Upgrade",
        options=[],
        players={str(hero.id): {"remaining": 1, "options": groups}},
    )
    drawn = {HeuristicAgent(seed=s).choose_input(state, request)["card_id"] for s in range(40)}
    assert drawn == {"a", "b", "c", "d"}

    lives = {"a": 0.0, "b": 0.0, "c": 1.0, "d": -1.0}
    monkeypatch.setattr(heuristic_module, "_upgrade_trial", lambda a, s, r, h, c: lives[c])
    tried = HeuristicAgent(seed=0, try_upgrades=True).choose_input(state, request)
    assert tried == {"hero_id": str(hero.id), "card_id": "c"}


def test_a_skill_whose_condition_fails_does_nothing() -> None:
    """Blend Into Shadows away from terrain played as a skill in 141 of 310
    plays: the reading stopped at the count of terrain beside him."""
    from automata.runtime.effects import register_all_effects

    register_all_effects()
    state = GameSetup.create_game(
        DEFAULT_MAP, ["Tigerclaw"], ["Silverarrow"], game_type="LONG", seed=1
    )
    tigerclaw = state.get_hero(HeroID("hero_tigerclaw"))
    assert tigerclaw is not None
    tiles = state.board.tiles

    def beside_terrain(h) -> bool:  # type: ignore[no-untyped-def]
        return any(n in tiles and tiles[n].is_terrain for n in state.board.get_neighbors(h))

    free = [h for h, t in tiles.items() if not t.is_terrain and not t.is_obstacle]
    blend = next(c for c in tigerclaw.hand + tigerclaw.deck if c.id == "blend_into_shadows")
    agent = HeuristicAgent(seed=0)
    state.place_entity("hero_tigerclaw", next(h for h in free if not beside_terrain(h)))
    assert heuristic_module._text_open(agent, state, tigerclaw, blend) is False
    state.place_entity("hero_tigerclaw", next(h for h in free if beside_terrain(h)))
    assert heuristic_module._text_open(agent, state, tigerclaw, blend) is True


@pytest.mark.parametrize(("enemy_at", "attacks"), [((2, 0, -2), True), ((4, 0, -4), False)])
def test_an_attack_after_a_move_keeps_its_score_when_the_hero_acts(enemy_at, attacks) -> None:
    """Combat Reflexes ("Before the attack: You may move 1 space") planned as an
    attack and then walked: at action time nobody was adjacent yet."""
    from tests.engine.effects.builders import hero_card

    state = _line_state("Tigerclaw", enemy_at)
    tigerclaw = state.get_hero(HeroID("hero_tigerclaw"))
    assert tigerclaw is not None
    tigerclaw.current_turn_card = hero_card("Tigerclaw", "combat_reflexes")
    option = SimpleNamespace(metadata={"value": 4})
    score = HeuristicAgent(seed=0)._basic_attack_score(
        state, option, "hero_tigerclaw", "hero_tigerclaw", 7.0
    )
    assert (score == 7.0) is attacks


@pytest.mark.parametrize(("illusion_away", "attacks"), [(2, True), (3, False)])
def test_each_choice_of_a_card_text_is_read_on(illusion_away, attacks) -> None:
    """Phantasmal Warrior moves an Illusion in range 1 space next to an enemy
    hero, then attacks. Read only up to "an Illusion in range", it was played
    with no attack in 81 of 355 of NebKher's attack turns."""
    from automata.runtime.effects import register_all_effects
    from goa2.domain.models.enums import TokenType
    from goa2.engine.topology import get_topology_service

    register_all_effects()
    state = GameSetup.create_game(DEFAULT_MAP, ["NebKher"], ["Brogan"], game_type="LONG", seed=1)
    neb = state.get_hero(HeroID("hero_nebkher"))
    assert neb is not None
    topology = get_topology_service()
    free = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]

    def at(origin, distance, *, but=()):  # type: ignore[no-untyped-def]
        return next(
            h
            for h in free
            if h not in but
            and topology.distance(origin, h, state) == distance
            and all(topology.distance(b, h, state) >= 2 for b in but)
        )

    state.place_entity("hero_nebkher", free[0])
    enemy = at(free[0], 4, but=(free[0],))
    state.place_entity("hero_brogan", enemy)
    illusion = state.token_pool[TokenType.ILLUSION][0]
    illusion.owner_id = HeroID("hero_nebkher")
    spot = next(
        h
        for h in free
        if topology.distance(enemy, h, state) == illusion_away
        and topology.distance(free[0], h, state) <= 5
        and topology.distance(free[0], h, state) >= 2
    )
    state.place_entity(str(illusion.id), spot)
    warrior = next(c for c in neb.hand + neb.deck if c.id == "phantasmal_warrior")
    warrior = warrior.model_copy(update={"is_facedown": False})
    assert heuristic_module._text_open(HeuristicAgent(seed=0), state, neb, warrior) is attacks


def test_razzle_attacks_with_the_piece_that_has_a_target() -> None:
    """Drawn at random, 18 of 38 of her attacks with several pieces went to a
    piece with nothing to hit."""
    from goa2.domain.hex import Hex
    from goa2.domain.input import InputRequestType, create_input_request
    from goa2.engine.hero_pieces import create_hero_pieces, piece_id
    from tests.engine.effects.builders import EffectScenarioBuilder, hero_card

    state = (
        EffectScenarioBuilder()
        .line_board(length=6)
        .red_hero("hero_razzle", at=(0, 0, 0), current_card=hero_card("Razzle", "stunt_doubles"))
        .blue_minion("blue_minion", at=(4, 0, -4))
        .with_actor("hero_razzle")
        .build()
    )
    razzle = state.get_hero(HeroID("hero_razzle"))
    assert razzle is not None
    razzle.piece_supply = 4
    state.remove_entity("hero_razzle")
    create_hero_pieces(state, razzle)
    state.place_entity(piece_id("hero_razzle", 1), Hex(q=0, r=0, s=0))
    state.place_entity(piece_id("hero_razzle", 2), Hex(q=3, r=0, s=-3))
    state.execution_context["current_action_type"] = ActionType.ATTACK
    request = create_input_request(
        request_type=InputRequestType.SELECT_UNIT,
        player_id="hero_razzle",
        prompt="Choose which of you performs this action.",
        options=[piece_id("hero_razzle", 1), piece_id("hero_razzle", 2)],
    )
    for seed in range(8):  # never the 25% exploration of "choose one" modes
        assert HeuristicAgent(seed=seed).choose_input(state, request) == piece_id("hero_razzle", 2)


def test_a_move_an_enemys_card_offers_is_declined() -> None:
    """Throw the Gauntlet: "that hero may move 1 space; if they do, gain 2
    coins". The bots always moved, ~7 coins a game for Rowenna."""
    from goa2.domain.models.enums import TargetType
    from goa2.engine.filters import MovementPathFilter
    from goa2.engine.handler import push_steps
    from goa2.engine.session import GameSession
    from goa2.engine.steps import MoveUnitStep, SelectStep

    state = _line_state("Rowenna", (2, 0, -2))
    state.current_actor_id = HeroID("hero_rowenna")
    state.execution_context["target_hero"] = "blue_hero"
    push_steps(
        state,
        [
            SelectStep(
                target_type=TargetType.HEX,
                prompt="You may move 1 space (Rowenna gains 2 coins if you do)",
                output_key="enemy_move_dest",
                is_mandatory=False,
                override_player_id_key="target_hero",
                filters=[MovementPathFilter(range_val=1, unit_key="target_hero")],
            ),
            MoveUnitStep(unit_key="target_hero", destination_key="enemy_move_dest"),
        ],
    )
    request = GameSession(state).advance().input_request
    assert request is not None and str(request.player_id) == "blue_hero"
    assert HeuristicAgent(seed=0).choose_input(state, request) == "SKIP"


def test_ending_where_an_enemy_still_to_act_can_kill_you_costs_half_a_zone() -> None:
    """Misa placed herself next to two or more enemies 39% of the time; the
    revealed attack of a hero still to act, with nothing in hand to block it."""
    from goa2.domain.hex import Hex
    from tests.engine.effects.builders import EffectScenarioBuilder, hero_card

    state = (
        EffectScenarioBuilder()
        .line_board(length=6)
        .red_hero("hero_misa", at=(0, 0, 0))
        .blue_hero(
            "blue_hero", at=(3, 0, -3), current_card=hero_card("Tigerclaw", "combat_reflexes")
        )
        .with_actor("hero_misa")
        .build()
    )
    misa = state.get_hero(HeroID("hero_misa"))
    assert misa is not None and misa.team is not None
    agent = HeuristicAgent(seed=0)
    threats = heuristic_module._threats(state, misa)
    beside = agent._position_score(state, Hex(q=2, r=0, s=-2), misa.team, threats=threats)
    apart = agent._position_score(state, Hex(q=1, r=0, s=-1), misa.team, threats=threats)
    assert beside is not None and apart is not None
    assert apart - beside == pytest.approx(5.0 - 0.1)  # the penalty, less one hex of approach
    misa.hand = [hero_card("Ursafar", "angry_roar")]  # defense 4 holds the attack of 4
    assert heuristic_module._threats(state, misa) == []  # a card that blocks it: no threat


def test_a_skill_waiting_on_enemy_heroes_reads_open() -> None:
    """Enemy heroes act and move before this hero does: a condition on them
    that fails now may hold by its turn (Jonathan's choice, 06/12). Read "now",
    Dodger lost ~6 points. The hero's own part still counts: Sniff Out needs
    Ursafar enraged, which no enemy gives him."""
    from automata.runtime.effects import register_all_effects
    from tests.engine.effects.builders import hero_card

    register_all_effects()
    state = GameSetup.create_game(DEFAULT_MAP, ["Dodger"], ["Ursafar"], game_type="LONG", seed=1)
    agent = HeuristicAgent(seed=0)
    dodger = state.get_hero(HeroID("hero_dodger"))
    ursafar = state.get_hero(HeroID("hero_ursafar"))
    assert dodger is not None and ursafar is not None
    # Far apart in their bases: nobody in radius, no condition holds now.
    assert heuristic_module._text_open(agent, state, dodger, hero_card("Dodger", "death_trap"))
    assert not heuristic_module._text_open(agent, state, ursafar, hero_card("Ursafar", "sniff_out"))


def test_a_named_color_avoids_what_the_enemies_have_shown() -> None:
    """Imbue Doubt names a color an enemy in radius will discard next turn.
    Unscored, the first color (BLUE) was named 270 times in 270 (06/12); a
    color an enemy has shown face up this round is likely gone from his hand."""
    from automata.runtime.effects import register_all_effects
    from goa2.domain.input import InputOption, InputRequest, InputRequestType

    register_all_effects()
    state = GameSetup.create_game(DEFAULT_MAP, ["NebKher"], ["Brogan"], game_type="LONG", seed=1)
    brogan = state.get_hero(HeroID("hero_brogan"))
    assert brogan is not None
    blue = next(c for c in brogan.hand + brogan.deck if c.color and c.color.value == "BLUE")
    brogan.played_cards = [blue.model_copy(update={"is_facedown": False})]
    colors = ["BLUE", "GOLD", "GREEN", "RED", "SILVER"]
    request = InputRequest(
        request_type=InputRequestType.SELECT_OPTION,
        player_id="hero_nebkher",
        prompt="Imbue Doubt: Name a card color",
        options=[InputOption(id=c, text=c) for c in colors],
    )
    named = {HeuristicAgent(seed=s).choose_input(state, request) for s in range(30)}
    assert "BLUE" not in named and len(named) > 1


@pytest.mark.parametrize("far_first", [True, False])
def test_an_illusion_that_reaches_no_hero_is_not_the_one_moved(far_first: bool) -> None:
    """Phantasmal Warrior at action time: of two Illusions, move the one that
    can end next to an enemy hero; drawn at random, 54 of 114 plays attacked
    nobody (06/12)."""
    from automata.runtime.effects import register_all_effects
    from goa2.domain.models.enums import TokenType
    from goa2.engine.topology import get_topology_service

    register_all_effects()
    state = GameSetup.create_game(DEFAULT_MAP, ["NebKher"], ["Brogan"], game_type="LONG", seed=1)
    neb = state.get_hero(HeroID("hero_nebkher"))
    assert neb is not None
    topology = get_topology_service()
    free = [h for h in state.board.zones["Mid"].hexes if not state.board.get_tile(h).is_obstacle]
    state.place_entity("hero_nebkher", free[0])
    enemy = next(h for h in free if topology.distance(free[0], h, state) == 4)
    state.place_entity("hero_brogan", enemy)
    near_spot = next(
        h
        for h in free
        if topology.distance(enemy, h, state) == 2
        and 2 <= topology.distance(free[0], h, state) <= 4
    )
    far_spot = next(
        h
        for h in free
        if topology.distance(enemy, h, state) >= 5
        and 1 <= topology.distance(free[0], h, state) <= 4
        and h != near_spot
    )
    near, far = state.token_pool[TokenType.ILLUSION][:2]
    for token, spot in ((near, near_spot), (far, far_spot)):
        token.owner_id = HeroID("hero_nebkher")
        state.place_entity(str(token.id), spot)
    warrior = next(c for c in neb.hand + neb.deck if c.id == "phantasmal_warrior")
    neb.current_turn_card = warrior.model_copy(update={"is_facedown": False})
    state.current_actor_id = neb.id
    steps = heuristic_module._card_steps(state, neb, neb.current_turn_card)
    assert steps is not None
    pick = next(i for i, s in enumerate(steps) if getattr(s, "output_key", None) == "pw_token")
    ctx: dict = {"pw_choice": 1}
    for step in steps[:pick]:
        if type(step).__name__ == "CheckContextConditionStep":
            step.resolve(state, ctx)
    state.execution_context.update(ctx)
    state.execution_stack[:] = list(reversed(steps[pick:]))
    request = steps[pick].model_copy(deep=True).resolve(state, dict(ctx)).input_request
    assert request is not None
    ids = [str(o.id) for o in request.options]
    assert set(ids) == {str(near.id), str(far.id)}
    if far_first:
        request.options.sort(key=lambda o: str(o.id) != str(far.id))
    picks = {HeuristicAgent(seed=s).choose_input(state, request) for s in range(20)}
    assert picks == {str(near.id)}
