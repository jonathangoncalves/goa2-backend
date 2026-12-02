"""Move-value teacher: every root option scored alike, softmax targets, and only
the roots it scores become policy rows."""

from __future__ import annotations

import pytest

from automata.agents.heuristic_agent import HeuristicAgent
from automata.models.contracts import LearnedStableValueOutput
from automata.runtime.effects import register_all_effects
from automata.search.config import SearchConfig
from automata.search.contracts import LeafMode
from automata.search.heuristic import HeuristicLeafEvaluator, HeuristicPrior
from automata.search.ismcts.strategy import ISMCTSStrategy
from automata.search.root import RootTarget
from automata.training.move_value_teacher import MoveValueTeacher, move_value_target
from automata.training.native_generation import _PlayedRootRecorder
from goa2.domain.models import TeamColor
from goa2.domain.types import HeroID
from goa2.engine.setup import GameSetup


class _Net:
    def evaluate_stable_value(self, observation):
        return LearnedStableValueOutput(value=0.25)


def _planning_root():
    register_all_effects()
    state = GameSetup.create_game(
        "src/goa2/data/maps/forgotten_island.json", ["Wasp"], ["Arien"], game_type="LONG", seed=73
    )
    wasp = state.get_hero(HeroID("hero_wasp"))
    assert wasp is not None
    legal = tuple(card.id for card in wasp.hand)
    return state, RootTarget.card(hero_id=wasp.id, owned_hero_ids=frozenset({wasp.id})), legal


def test_softmax_target_runs_from_uniform_to_the_best_move() -> None:
    q = [0.40, 0.55, 0.50]
    assert move_value_target(q, 0.0) == pytest.approx([1 / 3] * 3)
    sharp = move_value_target(q, 100.0)
    assert sum(sharp) == pytest.approx(1.0) and sharp[1] > 0.99
    mid = move_value_target(q, 10.0)
    assert mid[1] > mid[2] > mid[0]


def test_teacher_gives_every_card_the_same_number_of_simulations() -> None:
    state, root, legal = _planning_root()
    teacher = MoveValueTeacher(_Net(), sims_per_option=2)

    values = teacher.evaluate(state, TeamColor.RED, root, legal, seed=5)

    assert values is not None and len(values.q) == len(legal)
    assert values.visits == (2,) * len(legal)
    assert (
        MoveValueTeacher(_Net(), max_options=len(legal) - 1).evaluate(
            state, TeamColor.RED, root, legal, seed=5
        )
        is None
    )  # wider than max_options: no target


def test_paired_teacher_scores_every_card_on_shared_draws() -> None:
    state, root, legal = _planning_root()
    teacher = MoveValueTeacher(_Net(), sims_per_option=2, paired=True)

    first = teacher.evaluate(state, TeamColor.RED, root, legal, seed=5)
    again = teacher.evaluate(state, TeamColor.RED, root, legal, seed=5)

    assert first is not None and first.visits == (2,) * len(legal)
    assert all(0.0 <= q <= 1.0 for q in first.q)
    assert first == again  # same seed, same draws, same values


def test_recorder_keeps_only_the_roots_the_teacher_scored() -> None:
    state, root, legal = _planning_root()
    policy = HeuristicAgent(seed=1)
    cheap = ISMCTSStrategy(
        environment_policy=policy,
        config=SearchConfig(iterations=4, seed=1, leaf_mode=LeafMode.STABLE_TRANSITION),
        prior=HeuristicPrior(policy),
        leaf_evaluator=HeuristicLeafEvaluator(),
        continuation_policy=policy,
    )
    recorded = []

    class _Recorder:
        def record_policy(self, *, observation, target, perspective_team):
            recorded.append([action.improved_probability for action in target.actions])

    scored = tuple([1.0] + [0.0] * (len(legal) - 1))

    answers = [None, scored]

    class _Teacher:
        def target(self, *args):
            return answers.pop(0)

    played = _PlayedRootRecorder(cheap, _Recorder(), _Teacher())
    played.select(state, TeamColor.RED, root, legal)  # not drawn: no policy row
    assert recorded == []
    played.select(state, TeamColor.RED, root, legal)
    assert recorded == [list(scored)]
