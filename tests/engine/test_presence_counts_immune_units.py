"""Audit §1.4: immune units count for presence conditions but stay untargetable.

An immune unit (a heavy minion with friendly support in the Battle Zone) still
satisfies "a space adjacent to an enemy unit" — the charge-and-attack family may
land next to it. It remains excluded from target selection.
"""

import pytest

import goa2.scripts.brogan_effects  # noqa: F401 — registers effects
from goa2.domain.board import Board, Zone
from goa2.domain.hex import Hex
from goa2.domain.models import (
    ActionType,
    Card,
    CardColor,
    CardTier,
    Hero,
    Minion,
    MinionType,
    Team,
    TeamColor,
    Token,
    TokenType,
)
from goa2.domain.state import GameState
from goa2.domain.types import BoardEntityID
from goa2.engine import rules
from goa2.engine.effects import CardEffectRegistry
from goa2.engine.handler import process_stack, push_steps


def _mad_dash_card():
    return Card(
        id="mad_dash",
        name="Mad Dash",
        tier=CardTier.I,
        color=CardColor.RED,
        initiative=5,
        primary_action=ActionType.ATTACK,
        primary_action_value=4,
        range_value=1,
        effect_id="mad_dash",
        effect_text="Move 2 spaces in a straight line to a space adjacent to an enemy unit.",
        is_facedown=False,
    )


@pytest.fixture
def dash_state():
    """Brogan at (0,0,0); the only reachable enemy is an immune heavy minion.

    Layout on the q axis: brogan(0) . (1) dest(2) heavy(3) support(4)
    """
    board = Board()
    hexes = {Hex(q=q, r=0, s=-q) for q in range(6)}
    z1 = Zone(id="z1", hexes=hexes, neighbors=[])
    board.zones = {"z1": z1}
    board.populate_tiles_from_zones()

    brogan = Hero(id="brogan", name="Brogan", team=TeamColor.RED, deck=[], level=1)
    brogan.current_turn_card = _mad_dash_card()
    heavy = Minion(id="m_heavy", name="Heavy", type=MinionType.HEAVY, team=TeamColor.BLUE)
    support = Minion(id="m_supp", name="Support", type=MinionType.MELEE, team=TeamColor.BLUE)

    state = GameState(
        board=board,
        teams={
            TeamColor.RED: Team(color=TeamColor.RED, heroes=[brogan], minions=[]),
            TeamColor.BLUE: Team(color=TeamColor.BLUE, heroes=[], minions=[heavy, support]),
        },
        current_actor_id="brogan",
        active_zone_id="z1",
    )
    state.place_entity("brogan", Hex(q=0, r=0, s=0))
    state.place_entity("m_heavy", Hex(q=3, r=0, s=-3))
    state.place_entity("m_supp", Hex(q=4, r=0, s=-4))
    return state


def test_the_heavy_minion_is_immune(dash_state):
    assert rules.is_immune(dash_state.get_unit("m_heavy"), dash_state)


def test_charge_may_land_adjacent_to_an_immune_enemy(dash_state):
    """Audit §1.4: the immune heavy still satisfies "adjacent to an enemy unit"."""
    effect = CardEffectRegistry.get("mad_dash")
    brogan = dash_state.get_hero("brogan")
    steps = effect.get_steps(dash_state, brogan, brogan.current_turn_card)
    push_steps(dash_state, steps)

    req = process_stack(dash_state).input_request

    assert req is not None
    assert req["type"] == "SELECT_HEX"
    assert Hex(q=2, r=0, s=-2).model_dump() in req["valid_options"]


def test_mad_dash_may_cross_passable_mine(dash_state):
    mine = Token(
        id=BoardEntityID("mine_1"),
        name="Mine",
        token_type=TokenType.MINE_DUD,
        owner_id="m_heavy",
        is_passable=True,
    )
    dash_state.token_pool[TokenType.MINE_DUD] = [mine]
    dash_state.misc_entities[mine.id] = mine
    dash_state.place_entity(mine.id, Hex(q=1, r=0, s=-1))

    effect = CardEffectRegistry.get("mad_dash")
    brogan = dash_state.get_hero("brogan")
    push_steps(dash_state, effect.get_steps(dash_state, brogan, brogan.current_turn_card))

    req = process_stack(dash_state).input_request

    assert req is not None
    assert Hex(q=2, r=0, s=-2).model_dump() in req["valid_options"]


def test_the_immune_enemy_still_cannot_be_targeted(dash_state):
    """...but it is not offered as an attack target once Brogan lands."""
    effect = CardEffectRegistry.get("mad_dash")
    brogan = dash_state.get_hero("brogan")
    push_steps(dash_state, effect.get_steps(dash_state, brogan, brogan.current_turn_card))

    req = process_stack(dash_state).input_request
    assert req is not None
    dash_state.execution_stack[-1].pending_input = {"selection": Hex(q=2, r=0, s=-2).model_dump()}

    req = process_stack(dash_state).input_request

    assert dash_state.get_position("brogan") == Hex(q=2, r=0, s=-2)
    # No legal attack target: the only adjacent enemy is immune.
    assert req is None or "m_heavy" not in req.get("candidates", [])


# --- Fork ruling (ludoroo-ai, 02/12/2026), from CHARGE_ANCHOR_IS_TARGETABLE on:
# the charge moves next to an enemy unit to target it, so an immune one does
# not count. Games created earlier keep the audit §1.4 behavior above.


def _dash_destinations(state):
    from goa2.domain.models import ActionType

    state.execution_context["current_action_type"] = ActionType.ATTACK  # set by the card menu
    effect = CardEffectRegistry.get("mad_dash")
    brogan = state.get_hero("brogan")
    push_steps(state, effect.get_steps(state, brogan, brogan.current_turn_card))
    req = process_stack(state).input_request
    return req["valid_options"] if req is not None and req["type"] == "SELECT_HEX" else []


def test_charge_cannot_land_next_to_an_immune_heavy(dash_state):
    from goa2.domain.rules_version import CHARGE_ANCHOR_IS_TARGETABLE

    dash_state.rules_version = CHARGE_ANCHOR_IS_TARGETABLE

    assert _dash_destinations(dash_state) == []  # no anchor: no move, no attack


def test_charge_lands_next_to_the_heavy_once_it_is_unsupported(dash_state):
    from goa2.domain.rules_version import CHARGE_ANCHOR_IS_TARGETABLE

    dash_state.rules_version = CHARGE_ANCHOR_IS_TARGETABLE
    dash_state.remove_entity("m_supp")

    assert Hex(q=2, r=0, s=-2).model_dump() in _dash_destinations(dash_state)


def test_charge_cannot_land_next_to_a_hero_immune_to_attacks(dash_state):
    """Tigerclaw after Blend Into Shadows: immune to enemy attack actions."""
    from goa2.domain.models.effect import (
        ActiveEffect,
        AffectsFilter,
        DurationType,
        EffectScope,
        EffectType,
        Shape,
    )
    from goa2.domain.rules_version import CHARGE_ANCHOR_IS_TARGETABLE

    dash_state.rules_version = CHARGE_ANCHOR_IS_TARGETABLE
    dash_state.remove_entity("m_heavy")
    dash_state.remove_entity("m_supp")
    tiger = Hero(id="tiger", name="Tigerclaw", team=TeamColor.BLUE, deck=[], level=1)
    dash_state.teams[TeamColor.BLUE].heroes.append(tiger)
    dash_state.place_entity("tiger", Hex(q=3, r=0, s=-3))
    assert Hex(q=2, r=0, s=-2).model_dump() in _dash_destinations(dash_state.model_copy(deep=True))

    dash_state.active_effects.append(
        ActiveEffect(
            id="blend",
            source_id="tiger",
            effect_type=EffectType.ATTACK_IMMUNITY,
            scope=EffectScope(shape=Shape.POINT, origin_id="tiger", affects=AffectsFilter.SELF),
            duration=DurationType.THIS_TURN,
            created_at_turn=dash_state.turn,
            created_at_round=dash_state.round,
            is_active=True,
        )
    )
    assert _dash_destinations(dash_state) == []
