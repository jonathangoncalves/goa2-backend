from __future__ import annotations

import pytest

import goa2.scripts.gydion_effects  # noqa: F401 — registers Gydion effects
from goa2.domain.events import GameEventType
from goa2.domain.input import InputRequestType
from goa2.domain.models import CardState
from goa2.engine.effects import CardEffectRegistry
from goa2.engine.handler import process_stack, push_steps
from goa2.engine.steps import CastSpellStep, PrepareSpellbookStep
from goa2.scripts.gydion_effects import PrepareSpellsEffect, SpellAccessEffect

from ..builders import EffectScenarioBuilder
from ..gydion_common import fresh_gydion, gydion_card
from ..runner import run_card

ACCESS_MAP = {
    "cantrip": ("shocking_grasp", "magic_missile", "expeditious_retreat"),
    "elementary_evocation": ("burning_hands",),
    "lesser_evocation": ("burning_hands", "fireball"),
    "greater_evocation": ("burning_hands", "fireball", "sunburst"),
    "elementary_abjuration": ("shield",),
    "lesser_abjuration": ("shield", "banishment"),
    "greater_abjuration": ("shield", "banishment", "invulnerability"),
    "elementary_enchantment": ("suggestion",),
    "lesser_enchantment": ("suggestion", "dominate_person"),
    "greater_enchantment": ("suggestion", "dominate_person", "power_word_kill"),
    "lesser_necromancy": ("vampiric_touch", "create_undead"),
    "greater_necromancy": ("vampiric_touch", "create_undead", "energy_drain"),
    "lesser_conjuration": ("find_familiar", "dimension_door"),
    "greater_conjuration": ("find_familiar", "dimension_door", "cloud_kill"),
    "lesser_transmutation": ("midas_touch", "disintegrate"),
    "greater_transmutation": ("midas_touch", "disintegrate", "polymorph"),
}


def _state(card_id: str):
    card = gydion_card(card_id)
    card.state = CardState.UNRESOLVED
    card.is_facedown = False
    state = (
        EffectScenarioBuilder()
        .line_board()
        .red_hero("hero_gydion", at=(0, 0, 0), current_card=card)
        .blue_hero("hero_enemy", at=(3, 0, -3))
        # Targets near and far: an attack spell with no target is not castable.
        .blue_minion("enemy_minion", at=(1, 0, -1))
        .with_actor("hero_gydion")
        .build()
    )
    state.get_hero("hero_gydion").spells = [
        spell.model_copy(deep=True) for spell in fresh_gydion().spells
    ]
    return state


def _prepare(state, *spell_ids: str) -> None:
    for spell in state.get_hero("hero_gydion").spells:
        if spell.id in spell_ids:
            spell.state = CardState.SPELLBOOK
            spell.is_facedown = True


@pytest.mark.effect_contract
def test_all_printed_spell_access_effect_ids_are_registered_with_the_complete_map() -> None:
    state = _state("cantrip")
    hero = state.get_hero("hero_gydion")

    assert len(ACCESS_MAP) == 16
    for effect_id, expected_ids in ACCESS_MAP.items():
        effect = CardEffectRegistry.get(effect_id)
        assert isinstance(effect, SpellAccessEffect)
        card = gydion_card(effect_id)
        steps = effect.get_steps(state, hero, card)
        assert len(steps) == 1
        assert isinstance(steps[0], CastSpellStep)
        assert tuple(steps[0].allowed_spell_ids) == expected_ids
        assert steps[0].caster_id == hero.id


@pytest.mark.effect_contract
def test_prepare_spells_and_archwizard_registration_scope() -> None:
    prepare = CardEffectRegistry.get("prepare_spells")

    assert isinstance(prepare, PrepareSpellsEffect)
    state = _state("prepare_spells")
    steps = prepare.get_steps(
        state,
        state.get_hero("hero_gydion"),
        gydion_card("prepare_spells"),
    )
    assert len(steps) == 2
    assert isinstance(steps[1], PrepareSpellbookStep)
    assert CardEffectRegistry.get("the_archwizard") is not None


@pytest.mark.effect_contract
def test_spell_access_uses_the_current_performer_as_caster() -> None:
    state = _state("cantrip")
    copier = state.get_hero("hero_enemy")
    effect = CardEffectRegistry.get("cantrip")
    assert isinstance(effect, SpellAccessEffect)

    steps = effect.get_steps(state, copier, gydion_card("cantrip"))

    assert len(steps) == 1
    assert isinstance(steps[0], CastSpellStep)
    assert steps[0].caster_id == copier.id


@pytest.mark.effect_flow
def test_copied_cantrip_spends_gydions_spell_and_routes_actions_to_the_copier() -> None:
    state = _state("cantrip")
    copier = state.get_hero("hero_enemy")
    _prepare(state, "shield")
    effect = CardEffectRegistry.get("elementary_abjuration")
    assert isinstance(effect, SpellAccessEffect)
    state.current_actor_id = copier.id
    steps = effect.get_steps(state, copier, gydion_card("elementary_abjuration"))
    push_steps(state, steps)

    spell_choice = process_stack(state)

    assert spell_choice.input_request is not None
    assert spell_choice.input_request.request_type == InputRequestType.SELECT_CARD
    assert spell_choice.input_request.player_id == copier.id
    assert [option.id for option in spell_choice.input_request.options] == ["shield"]
    assert state.get_card_by_id("shield").state == CardState.SPELLBOOK

    state.execution_stack[-1].pending_input = {"selection": "shield"}
    action_choice = process_stack(state)

    assert action_choice.input_request is not None
    assert action_choice.input_request.request_type == InputRequestType.CHOOSE_ACTION
    assert action_choice.input_request.player_id == copier.id
    assert state.get_card_by_id("shield").state == CardState.OUTSIDE_SPELLBOOK
    assert action_choice.events[0].metadata == {
        "spell_id": "shield",
        "owner_id": "hero_gydion",
        "caster_id": copier.id,
    }
    state.execution_stack[-1].pending_input = {"selection": "HOLD"}
    finished = process_stack(state)
    assert finished.input_request is None


@pytest.mark.effect_flow
def test_prepare_spells_primary_returns_all_spells_to_the_spellbook() -> None:
    state = _state("prepare_spells")
    run = run_card(state, "hero_gydion")

    run.expect_input(InputRequestType.CHOOSE_ACTION).choose("SKILL").finish()

    gydion = state.get_hero("hero_gydion")
    assert len(gydion.spellbook) == 22
    assert all(spell.is_facedown for spell in gydion.spellbook)
    prepared_events = [
        event for event in run.events if event.event_type == GameEventType.SPELLBOOK_PREPARED
    ]
    assert len(prepared_events) == 1
    assert prepared_events[0].metadata["spellbook_count"] == 22


@pytest.mark.effect_flow
def test_cantrip_offers_only_its_three_currently_prepared_spells() -> None:
    state = _state("cantrip")
    _prepare(
        state,
        "shocking_grasp",
        "magic_missile",
        "expeditious_retreat",
        "shield",
    )
    run = run_card(state, "hero_gydion")

    run.expect_input(InputRequestType.CHOOSE_ACTION).choose("SKILL")
    run.expect_input(InputRequestType.SELECT_CARD)

    assert {option.id for option in run.latest_request.options} == {
        "shocking_grasp",
        "magic_missile",
        "expeditious_retreat",
    }
    run.choose("shocking_grasp").expect_input(InputRequestType.CHOOSE_ACTION).choose("HOLD")
    run.finish()
    assert state.get_card_by_id("shocking_grasp").state == CardState.OUTSIDE_SPELLBOOK


@pytest.mark.parametrize(
    ("card_id", "spell_id"),
    [
        ("elementary_evocation", "burning_hands"),
        ("lesser_evocation", "burning_hands"),
        ("greater_evocation", "burning_hands"),
        ("elementary_abjuration", "shield"),
        ("lesser_abjuration", "shield"),
        ("greater_abjuration", "shield"),
        ("elementary_enchantment", "suggestion"),
        ("lesser_enchantment", "suggestion"),
        ("greater_enchantment", "suggestion"),
    ],
)
@pytest.mark.effect_flow
def test_available_first_six_school_spell_still_requires_selection(
    card_id: str, spell_id: str
) -> None:
    state = _state(card_id)
    _prepare(state, spell_id)
    run = run_card(state, "hero_gydion")

    run.expect_input(InputRequestType.CHOOSE_ACTION).choose("SKILL")
    run.expect_input(InputRequestType.SELECT_CARD)

    assert [option.id for option in run.latest_request.options] == [spell_id]
    assert state.get_card_by_id(spell_id).state == CardState.SPELLBOOK
    assert run.latest_request.player_id == "hero_gydion"
    run.choose(spell_id).expect_input(InputRequestType.CHOOSE_ACTION).choose("HOLD").finish()

    assert state.get_card_by_id(spell_id).state == CardState.OUTSIDE_SPELLBOOK


@pytest.mark.parametrize(
    "card_id",
    [
        "lesser_necromancy",
        "greater_necromancy",
        "lesser_conjuration",
        "greater_conjuration",
        "lesser_transmutation",
        "greater_transmutation",
    ],
)
@pytest.mark.effect_flow
def test_new_school_primary_offers_only_its_prepared_spell_list(card_id: str) -> None:
    state = _state(card_id)
    _prepare(state, *(spell.id for spell in state.get_hero("hero_gydion").spells))
    run = run_card(state, "hero_gydion")

    run.expect_input(InputRequestType.CHOOSE_ACTION)
    assert {option.id for option in run.latest_request.options} >= {"SKILL", "MOVEMENT", "HOLD"}
    run.choose("SKILL").expect_input(InputRequestType.SELECT_CARD)
    # Dimension Door's radius is 0 until other spells leave the spellbook, so
    # here it has no space to place Gydion and cannot be cast.
    castable = set(ACCESS_MAP[card_id]) - {"dimension_door"}
    assert {option.id for option in run.latest_request.options} == castable
    selected = ACCESS_MAP[card_id][0]
    run.choose(selected).expect_input(InputRequestType.CHOOSE_ACTION).choose("HOLD").finish()

    assert state.get_card_by_id(selected).state == CardState.OUTSIDE_SPELLBOOK
    assert any(event.event_type == GameEventType.SPELL_CAST for event in run.events)


@pytest.mark.effect_flow
def test_with_no_allowed_spell_prepared_the_access_card_offers_no_skill() -> None:
    """Gydion's first round: nothing prepared, so the skill has nothing to
    cast (03/12 audit: offered, it did nothing). Only the offer narrows: a
    recorded SKILL answer still resolves, casting nothing."""
    state = _state("cantrip")
    _prepare(state, "shield")
    run = run_card(state, "hero_gydion")

    run.expect_input(InputRequestType.CHOOSE_ACTION)
    assert "SKILL" not in {option.id for option in run.latest_request.options}

    state.execution_stack[-1].pending_input = {"selection": "SKILL"}
    result = process_stack(state)

    assert result.input_request is None
    assert [spell.id for spell in state.get_hero("hero_gydion").spellbook] == ["shield"]


def _offered_spells(state, access_card: str) -> list[str] | None:
    effect = CardEffectRegistry.get(access_card)
    gydion = state.get_hero("hero_gydion")
    push_steps(state, effect.get_steps(state, gydion, gydion_card(access_card)))
    request = process_stack(state).input_request
    if request is None:
        return None
    return [option.id for option in request.options]


@pytest.mark.effect_flow
def test_an_attack_spell_with_no_target_cannot_be_cast() -> None:
    """Rules: no attack without a target. Casting one spent the spell and did
    nothing; it is no longer offered."""
    far = _state("cantrip")
    far.remove_entity("enemy_minion")  # only the enemy hero, 3 hexes away
    _prepare(far, "shocking_grasp", "expeditious_retreat")
    assert _offered_spells(far, "cantrip") == ["expeditious_retreat"]

    near = _state("cantrip")
    near.place_entity(
        "hero_enemy",
        near.board.get_tile(gydion_hex := near.get_position("hero_gydion")).hex.neighbor(1),
    )
    _prepare(near, "shocking_grasp", "expeditious_retreat")
    assert gydion_hex is not None
    assert set(_offered_spells(near, "cantrip") or []) == {"shocking_grasp", "expeditious_retreat"}


@pytest.mark.effect_flow
def test_with_no_castable_spell_the_access_card_action_stops() -> None:
    state = _state("cantrip")
    state.remove_entity("enemy_minion")
    _prepare(state, "shocking_grasp")
    assert _offered_spells(state, "cantrip") is None
    assert state.get_card_by_id("shocking_grasp").state == CardState.SPELLBOOK


@pytest.mark.effect_flow
def test_cast_spell_menu_offers_no_fast_travel_without_a_safe_zone() -> None:
    """Live 02/12 R2T1: Expeditious Retreat offered FAST_TRAVEL with an enemy
    hero in Gydion's zone; choosing it ended the turn without moving."""
    state = _state("cantrip")  # one zone, enemy hero in it: nowhere safe to travel
    _prepare(state, "shocking_grasp", "magic_missile", "expeditious_retreat")
    run = run_card(state, "hero_gydion")

    run.expect_input(InputRequestType.CHOOSE_ACTION).choose("SKILL")
    run.expect_input(InputRequestType.SELECT_CARD).choose("expeditious_retreat")
    run.expect_input(InputRequestType.CHOOSE_ACTION)

    offered = {option.id for option in run.latest_request.options}
    assert "MOVEMENT" in offered
    assert "FAST_TRAVEL" not in offered


@pytest.mark.effect_flow
def test_cast_spell_menu_still_accepts_a_recorded_fast_travel_answer() -> None:
    """Only the offer narrows: games recorded before the fix (a2ba34c5f9d7)
    answered FAST_TRAVEL there and must still replay."""
    state = _state("cantrip")
    _prepare(state, "shocking_grasp", "magic_missile", "expeditious_retreat")
    run = run_card(state, "hero_gydion")
    run.expect_input(InputRequestType.CHOOSE_ACTION).choose("SKILL")
    run.expect_input(InputRequestType.SELECT_CARD).choose("expeditious_retreat")
    run.expect_input(InputRequestType.CHOOSE_ACTION)

    state.execution_stack[-1].pending_input = {"selection": "FAST_TRAVEL"}
    result = process_stack(state)

    assert (
        result.input_request is None
        or result.input_request.request_type != InputRequestType.CHOOSE_ACTION
    )
    assert state.get_position("hero_gydion") is not None
