from __future__ import annotations

import torch

from automata.decision import DecisionDescriptor
from automata.harness.game_runner import DEFAULT_MAP
from automata.models.shared_encoder.batching import collate_decisions, collate_stable_values
from automata.models.shared_encoder.schema import StableValueTensorSchema, TensorFeatureSchema
from automata.observation import encode_decision
from automata.observation.value_encoder import encode_stable_value
from automata.runtime.value_boundary import detect_stable_value_boundary
from automata.search.ismcts.engine import legal_keys
from automata.training.native_dataset import NativeGameIdentity, native_game_id
from automata.training.native_npz import (
    NpzGame,
    NpzGameRecorder,
    batch_arrays,
    decision_batch,
    stack_rows,
    value_batch,
)
from automata.training.search_targets import SearchActionTarget, SearchPolicyTarget
from goa2.bootstrap import register_all_effects
from goa2.domain.models import CardState, GamePhase, TeamColor
from goa2.engine.phases import resolve_next_action
from goa2.engine.setup import GameSetup


def _states():
    register_all_effects()
    return [
        GameSetup.create_game(DEFAULT_MAP, red, blue, game_type="LONG", seed=7)
        for red, blue in ((["Wasp"], ["Arien"]), (["Wasp", "Brogan"], ["Arien", "Min"]))
    ]


def _decisions():
    """Planning decisions of different sizes (heroes, units, hands)."""
    out = []
    for state in _states():
        for team in state.teams.values():
            for hero in team.heroes:
                decision = DecisionDescriptor("CARD", hero=hero, can_finish_planning=True)
                out.append(
                    encode_decision(
                        state,
                        decision,
                        legal_keys(decision),
                        decision_owner_hero_id=str(hero.id),
                        perspective_team=hero.team.value,
                    )
                )
    return out


def _boundaries():
    """A stable value boundary in each state (an actor mid-resolution)."""
    out = []
    for state in _states():
        actor = state.teams[TeamColor.RED].heroes[0]
        card = actor.hand.pop()
        card.state = CardState.UNRESOLVED
        card.is_facedown = False
        actor.current_turn_card = card
        state.phase = GamePhase.RESOLUTION
        state.unresolved_hero_ids = [actor.id]
        resolve_next_action(state)
        boundary = detect_stable_value_boundary(state)
        assert boundary is not None
        out.append((state, boundary))
    return out


def _values():
    return [
        encode_stable_value(
            state, boundary, viewer_hero_id=str(hero.id), perspective_team=hero.team
        )
        for state, boundary in _boundaries()
        for team in state.teams.values()
        for hero in team.heroes
    ]


def _assert_same_tensors(left, right) -> None:
    a, b = batch_arrays(left), batch_arrays(right)
    assert a.keys() == b.keys()
    for key in a:
        assert a[key].dtype == b[key].dtype and (a[key] == b[key]).all(), key


def test_stacked_rows_rebuild_exactly_what_collate_builds() -> None:
    schema = TensorFeatureSchema.current()
    decisions = _decisions()
    rows = [batch_arrays(collate_decisions([d], schema=schema, training=True)) for d in decisions]
    rebuilt = decision_batch(stack_rows(rows), schema)
    _assert_same_tensors(rebuilt, collate_decisions(decisions, schema=schema, training=True))

    value_schema = StableValueTensorSchema.current()
    values = _values()
    rows = [batch_arrays(collate_stable_values([v], schema=value_schema)) for v in values]
    rebuilt_values = value_batch(stack_rows(rows), value_schema)
    _assert_same_tensors(rebuilt_values, collate_stable_values(values, schema=value_schema))


def _identity() -> NativeGameIdentity:
    fields = {
        "world_seed": 7,
        "map_id": "forgotten_island",
        "game_type": "LONG",
        "red_composition": ("Wasp",),
        "blue_composition": ("Arien",),
        "generation_id": "test",
        "source_revision": "test",
        "dirty_tree_hash": "test",
        "source_model_digest": None,
        "search_config_id": "test",
        "generator_config_id": "test",
    }
    return NativeGameIdentity(game_id=native_game_id(**fields), **fields)


def test_recorder_publishes_decisive_games_only_and_loads_them_back(tmp_path) -> None:
    decisions = _decisions()[:3]
    state, boundary = _boundaries()[0]  # 1v1: Wasp (red) and Arien (blue)

    def record(directory, outcome):
        recorder = NpzGameRecorder(directory, game=_identity(), chunk_rows=2)
        for observation in decisions:
            n = len(observation.candidates)
            target = SearchPolicyTarget(
                actions=tuple(
                    SearchActionTarget(
                        candidate=candidate,
                        sample_count=1,
                        mean_value=0.0,
                        value_variance=0.0,
                        improved_probability=1.0 / n,
                        selected=index == 0,
                    )
                    for index, candidate in enumerate(observation.candidates)
                )
            )
            recorder.record_policy(observation=observation, target=target, perspective_team="RED")
        recorder.record_boundary(state, boundary, viewer_hero_ids=("hero_arien", "hero_wasp"))
        recorder.record_outcome(**outcome)

    record(tmp_path / "unfinished", {"winner_side": None, "rounds": 3, "reason": "max_rounds"})
    assert list(tmp_path.iterdir()) == []

    record(tmp_path / "won", {"winner_side": "BLUE", "rounds": 3, "reason": "game_over"})
    game = NpzGame(tmp_path / "won")
    assert (game.meta["policy_rows"], game.meta["value_rows"]) == (3, 2)

    chunks = list(game.policy_chunks())
    assert [batch.candidates.mask.shape[0] for batch, _, _ in chunks] == [2, 1]
    batch, targets, weights = chunks[0]
    expected = collate_decisions(decisions[:2], schema=TensorFeatureSchema.current(), training=True)
    _assert_same_tensors(batch, expected)
    assert torch.allclose(targets.sum(dim=1), torch.ones(2))
    assert torch.allclose(weights, torch.full((2,), 1 / 3))

    ((value, value_targets, _),) = list(game.value_chunks())
    assert value_targets.tolist() == [1.0, -1.0]  # blue won: Arien's view, then Wasp's
    assert len(value.viewers) == 2
