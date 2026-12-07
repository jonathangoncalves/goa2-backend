"""A search guided by a learned prior must follow it when values tie.

On 07/12 degrau 2's generation ran with no PUCT weight: the prior only ordered
expansion, UCB spread 8 simulations evenly, and the tie went to the first
listed action, so the games were close to random among the net's favourites.
"""

from __future__ import annotations

import pytest

from automata.agents.heuristic_agent import HeuristicAgent
from automata.decision import DecisionDescriptor
from automata.runtime.effects import register_all_effects
from automata.search.config import LEARNED_ROOT_PUCT_C, SearchConfig, with_learned_root
from automata.search.contracts import LeafEvaluation, LeafMode, PolicyScores, ScoreSemantics
from automata.search.heuristic import HeuristicLeafEvaluator
from automata.search.ismcts import legal_keys, search
from automata.search.ismcts.strategy import ISMCTSStrategy
from automata.search.learned import LearnedSearchPolicy
from automata.search.root import RootTarget
from goa2.domain.models import CardState, GamePhase, TargetType, TeamColor
from goa2.domain.types import HeroID
from goa2.engine.handler import push_steps
from goa2.engine.session import GameSession
from goa2.engine.setup import GameSetup
from goa2.engine.steps import FinalizeHeroTurnStep, SelectStep


def _root():
    register_all_effects()
    state = GameSetup.create_game(
        "src/goa2/data/maps/forgotten_island.json", ["Wasp"], ["Arien"], game_type="QUICK", seed=97
    )
    state.phase = GamePhase.RESOLUTION
    state.pending_inputs.clear()
    state.execution_stack.clear()
    state.current_actor_id = HeroID("hero_wasp")
    state.resolution_owner_id = HeroID("hero_wasp")
    state.unresolved_hero_ids = [HeroID("hero_arien")]
    for hero_id in ("hero_wasp", "hero_arien"):
        hero = state.get_hero(HeroID(hero_id))
        card = hero.hand.pop()
        card.state = CardState.UNRESOLVED
        card.is_facedown = False
        hero.current_turn_card = card
    state.execution_context["hero_wasp"] = "hero_wasp"
    push_steps(
        state,
        [
            SelectStep(
                target_type=TargetType.NUMBER,
                prompt="Which?",
                number_options=[1, 2, 3, 4],
                override_player_id_key="hero_wasp",
            ),
            FinalizeHeroTurnStep(hero_id="hero_wasp"),
        ],
    )
    request = GameSession(state).advance().input_request
    assert request is not None
    target = RootTarget.input(
        request_id=request.id,
        player_id=request.player_id,
        owned_hero_ids=frozenset({"hero_wasp"}),
        decision_owner_hero_id="hero_wasp",
        request=request,
    )
    return state, target, tuple(legal_keys(DecisionDescriptor("INPUT", request=request)))


class _LovesTheLast:
    def score(self, _context, _state, legal):
        legal = tuple(legal)
        return PolicyScores(legal, (0.0,) * (len(legal) - 1) + (8.0,), ScoreSemantics.LOGITS)


class _Tied(HeuristicLeafEvaluator):
    def evaluate(self, *_args):
        return LeafEvaluation(value=0.0)

    def evaluate_stable_value(self, *_args):
        return LeafEvaluation(value=0.0)


class _First:
    def choose(self, _context, _state, _decision, legal):
        return legal[0]


def test_tied_values_follow_the_prior_favourite():
    state, target, legal = _root()
    config = with_learned_root(
        SearchConfig(iterations=8, seed=1, leaf_mode=LeafMode.STABLE_TRANSITION)
    )

    result = search(
        state,
        TeamColor.RED,
        legal,
        HeuristicAgent(0),
        config,
        _LovesTheLast(),
        root_target=target,
        continuation_policy=_First(),
        leaf_evaluator=_Tied(),
    )

    assert result.best_key == legal[-1]
    assert result.root.children[legal[-1]].visits >= 5


def test_a_learned_prior_without_puct_gets_the_root_schedule():
    strategy = ISMCTSStrategy(
        environment_policy=HeuristicAgent(0),
        config=SearchConfig(iterations=8, leaf_mode=LeafMode.STABLE_TRANSITION),
        prior=LearnedSearchPolicy(object()),
    )

    assert strategy._config.root_puct_c == LEARNED_ROOT_PUCT_C


class _NoSimulation(HeuristicLeafEvaluator):
    def evaluate(self, *_args):
        pytest.fail("a root the prior settled was simulated")

    evaluate_stable_value = evaluate


class _NoPreference:
    def score(self, _context, _state, legal):
        legal = tuple(legal)
        return PolicyScores(legal, (1.0,) * len(legal), ScoreSemantics.LOGITS)


def _evidence_strategy(prior, leaf, iterations=9):
    return ISMCTSStrategy(
        environment_policy=HeuristicAgent(0),
        config=SearchConfig(iterations=iterations, seed=1, leaf_mode=LeafMode.STABLE_TRANSITION),
        prior=prior,
        leaf_evaluator=leaf,
        continuation_policy=_First(),
        evidence_z=1.0,
        skip_settled_roots=True,
    )


def test_a_single_favourite_is_played_without_simulating():
    # 9 simulations can never overrule the favourite (8 visits each side), so
    # the hybrid generator spent ~58% of them changing nothing (07/12).
    state, target, legal = _root()

    result = _evidence_strategy(_LovesTheLast(), _NoSimulation()).select(
        state, TeamColor.RED, target, legal
    )

    assert result.selected_candidate == legal[-1]
    assert result.search_result.root.visits == 0


def test_equally_rated_favourites_are_still_searched():
    state, target, legal = _root()

    result = _evidence_strategy(_NoPreference(), _Tied()).select(
        state, TeamColor.RED, target, legal
    )

    assert result.search_result.root.visits == 9


def test_skipping_is_refused_when_the_search_could_overrule_the_favourite():
    with pytest.raises(ValueError, match="may overrule the favourite"):
        _evidence_strategy(_LovesTheLast(), _Tied(), iterations=16)
