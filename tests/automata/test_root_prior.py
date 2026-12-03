"""The search scores its root decision with ``root_prior`` when given (the
exact, costlier card check on the real position) and every other node with
``prior``."""

from __future__ import annotations

from automata.agents.heuristic_agent import HeuristicAgent
from automata.search.config import SearchConfig
from automata.search.contracts import LeafMode, PolicyScores, ScoreSemantics
from automata.search.heuristic import HeuristicLeafEvaluator, HeuristicPrior
from automata.search.ismcts.engine import root_priors, search
from tests.automata.test_move_value_teacher import _planning_root


class _Prefer:
    def __init__(self, favourite: str) -> None:
        self.favourite = favourite

    def score(self, context, state, legal):
        return PolicyScores(
            tuple(legal),
            tuple(1.0 if key == self.favourite else 0.0 for key in legal),
            ScoreSemantics.PROBABILITIES,
        )


def test_root_prior_scores_the_root_and_prior_the_rest() -> None:
    state, root, legal = _planning_root()
    policy = HeuristicAgent(seed=1)
    favourite = legal[-1]

    result = search(
        state,
        state.get_hero(root.hero_id).team,
        legal,
        policy,
        SearchConfig(iterations=4, seed=1, leaf_mode=LeafMode.STABLE_TRANSITION),
        HeuristicPrior(policy),
        root_target=root,
        leaf_evaluator=HeuristicLeafEvaluator(),
        root_prior=_Prefer(favourite),
    )

    assert root_priors(result) == {key: float(key == favourite) for key in legal}
