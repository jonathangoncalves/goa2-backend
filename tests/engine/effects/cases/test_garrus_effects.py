"""Garrus effect tests — Battle Fury (ultimate passive).

Battle Fury: "Each time after one of your resolved cards is discarded, you
may perform its primary action."

Performing the discarded card's primary action is an action performed ON that
card, so action-prevention effects (Arien's Spell Break: "Enemy heroes in
radius cannot perform skill actions, except on gold cards") apply to it.
"""

import pytest

from goa2.domain.hex import Hex
from goa2.domain.input import InputRequestType
from goa2.domain.models import CardContainerType, CardState
from goa2.engine.handler import process_stack, push_steps
from goa2.engine.steps import DiscardCardStep

from ..builders import EffectScenarioBuilder, hero_card


def _activate_battle_fury(state, hero_id: str = "hero_garrus") -> None:
    """Configure Garrus so the battle_fury ultimate passive is active."""
    from goa2.data.heroes.registry import HeroRegistry

    garrus = state.get_hero(hero_id)
    assert garrus is not None
    garrus.level = 8
    template = HeroRegistry.get("Garrus")
    assert template is not None and template.ultimate_card is not None
    garrus.ultimate_card = template.ultimate_card


def _apply_spell_break(state, arien_id: str = "hero_arien") -> None:
    """Resolve Arien's Spell Break so its prevention effect is live."""
    from goa2.scripts.arien_effects import SpellBreakEffect

    arien = state.get_hero(arien_id)
    assert arien is not None
    # The card sits resolved in Arien's played area: effects are dormant until
    # their card resolves, so an unattached card would create a dormant effect.
    card = hero_card("Arien", "spell_break")
    card.state = CardState.RESOLVED
    arien.played_cards.append(card)
    previous_actor = state.current_actor_id
    state.current_actor_id = arien_id
    for step in SpellBreakEffect().get_steps(state, arien, card):
        step.resolve(state, {})
    state.current_actor_id = previous_actor


def _state_with_resolved_terrify():
    """Garrus with a resolved Terrify (skill) in his played area, Arien adjacent."""
    state = (
        EffectScenarioBuilder()
        .with_hexes([(0, 0, 0), (1, 0, -1), (2, 0, -2)])
        .red_hero("hero_garrus", at=(0, 0, 0))
        .blue_hero("hero_arien", at=(1, 0, -1))
        .with_actor("hero_garrus")
        .build()
    )
    garrus = state.get_hero("hero_garrus")
    assert garrus is not None
    terrify = hero_card("Garrus", "terrify")
    terrify.state = CardState.RESOLVED
    garrus.played_cards.append(terrify)
    _activate_battle_fury(state)
    return state


def _discard_terrify_from_played(state):
    push_steps(
        state,
        [
            DiscardCardStep(
                hero_id="hero_garrus",
                card_id="terrify",
                source=CardContainerType.PLAYED,
            )
        ],
    )
    return process_stack(state)


@pytest.mark.effect_flow
def test_battle_fury_performs_discarded_skill_card_primary_action() -> None:
    """Discarding a resolved skill card offers Battle Fury; accepting performs
    the discarded card's primary action (Terrify opens with a unit select)."""
    state = _state_with_resolved_terrify()

    result = _discard_terrify_from_played(state)

    assert result.input_request is not None
    assert result.input_request.request_type == InputRequestType.CONFIRM_PASSIVE

    state.execution_stack[-1].pending_input = {"selection": "YES"}
    result = process_stack(state)

    assert result.input_request is not None
    assert result.input_request.request_type == InputRequestType.SELECT_UNIT


@pytest.mark.effect_flow
def test_battle_fury_not_offered_for_skill_card_inside_spell_break() -> None:
    """Inside Spell Break, performing Terrify's primary would be a Skill action
    on a non-gold card — Battle Fury must not be offered at all."""
    state = _state_with_resolved_terrify()
    _apply_spell_break(state)

    result = _discard_terrify_from_played(state)

    # The discard itself still happens...
    garrus = state.get_hero("hero_garrus")
    assert garrus is not None
    assert any(c.id == "terrify" for c in garrus.discard_pile)

    # ...but no Battle Fury offer, and Terrify's primary never runs.
    assert result.input_request is None
    assert state.entity_locations["hero_arien"] == Hex(q=1, r=0, s=-1)


@pytest.mark.effect_flow
def test_form_up_repeat_prompts_for_a_new_unit() -> None:
    """Form Up's repeat must ask which unit to pull, not reuse the first pick.

    The card builds one list and passes it both inline and as the repeat's
    steps_template, so the repeat used to inherit the already-answered
    SelectSteps and silently re-pull the same ally.
    """
    from ..runner import run_card

    state = (
        EffectScenarioBuilder()
        .small_arena()
        .red_hero("hero_garrus", at=(0, 0, 0), current_card=hero_card("Garrus", "form_up"))
        .red_minion("ally_a", at=(2, 0, -2))
        .red_minion("ally_b", at=(0, 2, -2))
        .with_actor("hero_garrus")
        .build()
    )

    run = run_card(state, "hero_garrus")
    run.expect_input(InputRequestType.CHOOSE_ACTION)
    run.choose("SKILL").expect_input(InputRequestType.SELECT_UNIT)
    run.choose("ally_a").expect_input(InputRequestType.SELECT_HEX)
    run.choose({"q": 1, "r": 0, "s": -1}).expect_input(InputRequestType.SELECT_OPTION)
    run.choose("YES").expect_input(InputRequestType.SELECT_UNIT)


@pytest.mark.parametrize("attack_immune", [False, True])
def test_dash_after_the_attack_needs_a_hero_it_can_push(attack_immune) -> None:
    """Fork ruling 02/12 (rules v12): Blunt Force's dash lands next to an enemy
    hero to push it, still within the attack action, so a hero immune to attacks
    (Tigerclaw after Blend Into Shadows) is no destination."""
    from goa2.domain.models.effect import (
        ActiveEffect,
        AffectsFilter,
        DurationType,
        EffectScope,
        EffectType,
        Shape,
    )
    from goa2.domain.rules_version import CHARGE_ANCHOR_IS_TARGETABLE

    from ..runner import run_card

    disk = [(q, r, -q - r) for q in range(-4, 5) for r in range(-4, 5) if abs(q + r) <= 4]
    state = (
        EffectScenarioBuilder()
        .with_hexes(disk)
        .red_hero("hero_garrus", at=(0, 0, 0), current_card=hero_card("Garrus", "blunt_force"))
        .blue_minion("blue_minion", at=(-1, 0, 1))
        .blue_hero("blue_hero", at=(2, 0, -2))
        .with_actor("hero_garrus")
        .build()
    )
    state.rules_version = CHARGE_ANCHOR_IS_TARGETABLE
    if attack_immune:
        state.active_effects.append(
            ActiveEffect(
                id="blend",
                source_id="blue_hero",
                effect_type=EffectType.ATTACK_IMMUNITY,
                scope=EffectScope(
                    shape=Shape.POINT, origin_id="blue_hero", affects=AffectsFilter.SELF
                ),
                duration=DurationType.THIS_ROUND,
                created_at_turn=state.turn,
                created_at_round=state.round,
                is_active=True,
            )
        )

    run = run_card(state, "hero_garrus")
    run.expect_input(InputRequestType.CHOOSE_ACTION)
    run.choose("ATTACK").expect_input(InputRequestType.SELECT_UNIT)
    run.choose("blue_minion")
    request = process_stack(state).input_request
    dash_offered = (
        request is not None
        and request.request_type == InputRequestType.SELECT_HEX
        and any(getattr(o, "id", None) == "hex_1_0_-1" for o in request.options)
    )
    assert dash_offered is not attack_immune
