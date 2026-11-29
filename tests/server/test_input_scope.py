"""A 'simultaneous' per-hero request (UPGRADE_PHASE) may only be answered for
the submitting player's own hero, so one client cannot force another player's
upgrade choice."""

import pytest

from goa2.domain.input import InputRequestType, create_input_request
from goa2.server.errors import NotYourTurnError, validate_simultaneous_input_scope


def _upgrade_request():
    return create_input_request(
        request_type=InputRequestType.UPGRADE_PHASE,
        player_id="simultaneous",
        prompt="Upgrade",
        players={"hero_a": {"remaining": 1, "options": []}},
    )


def test_rejects_upgrade_for_another_hero():
    req = _upgrade_request()
    with pytest.raises(NotYourTurnError):
        validate_simultaneous_input_scope(req, {"hero_id": "hero_b", "card_id": "x"}, "hero_a")


def test_allows_upgrade_for_own_hero():
    req = _upgrade_request()
    # Should not raise.
    validate_simultaneous_input_scope(req, {"hero_id": "hero_a", "card_id": "x"}, "hero_a")


def test_ignores_non_simultaneous_requests():
    req = create_input_request(
        request_type=InputRequestType.SELECT_UNIT,
        player_id="hero_a",
        prompt="Pick",
        options=["minion_1"],
    )
    # Not a simultaneous request → no scope check, must not raise.
    validate_simultaneous_input_scope(req, {"hero_id": "hero_b"}, "hero_a")


def test_ignores_non_dict_selection():
    req = _upgrade_request()
    # A non-dict selection carries no hero_id to police; must not raise here.
    validate_simultaneous_input_scope(req, "SKIP", "hero_a")


def test_ignores_missing_request():
    validate_simultaneous_input_scope(None, {"hero_id": "hero_b"}, "hero_a")


def _team_state():
    """Two heroes on RED, one on BLUE."""
    from goa2.domain.board import Board
    from goa2.domain.models import Hero, Team, TeamColor
    from goa2.domain.state import GameState

    return GameState(
        board=Board(),
        teams={
            TeamColor.RED: Team(
                color=TeamColor.RED,
                heroes=[
                    Hero(id="hero_a", name="A", team=TeamColor.RED, deck=[]),
                    Hero(id="hero_b", name="B", team=TeamColor.RED, deck=[]),
                ],
                minions=[],
            ),
            TeamColor.BLUE: Team(
                color=TeamColor.BLUE,
                heroes=[Hero(id="hero_c", name="C", team=TeamColor.BLUE, deck=[])],
                minions=[],
            ),
        },
    )


def _team_request():
    return create_input_request(
        request_type=InputRequestType.SELECT_HEX,
        player_id="team:RED",
        prompt="Team RED, choose which blocked spawn point to resolve first.",
        options=[],
    )


def test_team_request_reaches_every_hero_on_that_team():
    """Every teammate must receive the payload, or nobody can answer it."""
    from goa2.server.visibility import input_request_for_viewer

    state, req = _team_state(), _team_request()

    assert input_request_for_viewer(req, state, "hero_a") is not None
    assert input_request_for_viewer(req, state, "hero_b") is not None
    assert input_request_for_viewer(req, state, "hero_c") is None
    assert input_request_for_viewer(req, state, None) is None


def test_team_request_names_every_teammate_as_awaited():
    from goa2.server.visibility import awaiting_input_hero_ids

    assert awaiting_input_hero_ids(_team_request(), _team_state()) == ["hero_a", "hero_b"]


def test_team_request_accepts_input_from_any_teammate():
    from goa2.server.errors import validate_input_turn

    state = _team_state()
    validate_input_turn("team:RED", "hero_a", state)
    validate_input_turn("team:RED", "hero_b", state)
    with pytest.raises(NotYourTurnError):
        validate_input_turn("team:RED", "hero_c", state)


def _tie_request():
    """Initiative tie between hero_a and hero_b, asked of their team."""
    return create_input_request(
        request_type=InputRequestType.CHOOSE_ACTOR,
        player_id="team:RED",
        prompt="Team RED, choose who acts first",
        options=["hero_a", "hero_b"],
    )


def test_only_the_tied_heroes_choose_who_acts_first():
    from goa2.server.errors import validate_tie_breaker_scope

    validate_tie_breaker_scope(_tie_request(), "hero_a")
    validate_tie_breaker_scope(_tie_request(), "hero_b")
    with pytest.raises(NotYourTurnError):
        validate_tie_breaker_scope(_tie_request(), "hero_c")


def test_tie_breaker_scope_ignores_other_requests():
    from goa2.server.errors import validate_tie_breaker_scope

    req = create_input_request(
        request_type=InputRequestType.SELECT_OPTION,
        player_id="team:RED",
        prompt="Pick",
        options=["x"],
    )
    validate_tie_breaker_scope(req, "hero_c")
    validate_tie_breaker_scope(None, "hero_c")


def test_bots_answer_a_tie_between_bots_even_with_a_human_on_the_team():
    """hero_a (human) is not tied; hero_b and hero_d (bots) are. Before, any
    human on the team made the bots wait; the tied bots now decide."""
    from goa2.domain.board import Board
    from goa2.domain.models import Hero, Team, TeamColor
    from goa2.domain.state import GameState
    from automata.runtime.driver import eligible_hero_ids_for_request

    def hero(hid):
        return Hero(id=hid, name=hid, team=TeamColor.RED, deck=[])

    state = GameState(
        board=Board(),
        teams={
            TeamColor.RED: Team(
                color=TeamColor.RED, heroes=[hero("hero_a"), hero("hero_b"), hero("hero_d")]
            ),
            TeamColor.BLUE: Team(color=TeamColor.BLUE, heroes=[]),
        },
    )
    req = create_input_request(
        request_type=InputRequestType.CHOOSE_ACTOR,
        player_id="team:RED",
        prompt="Team RED, choose who acts first",
        options=["hero_b", "hero_d"],
    )
    assert eligible_hero_ids_for_request(state, req) == ["hero_b", "hero_d"]
