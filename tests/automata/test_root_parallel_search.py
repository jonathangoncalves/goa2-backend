from __future__ import annotations

import pytest

from automata.agents.heuristic_agent import HeuristicAgent
from automata.search.config import SearchConfig
from automata.search.continuation import AgentContinuationPolicy
from automata.search.contracts import LeafMode
from automata.search.heuristic import HeuristicLeafEvaluator, HeuristicPrior
from automata.search.ismcts import root_parallel
from automata.search.ismcts.root_parallel import RootParallelStrategy
from automata.search.ismcts.strategy import ISMCTSStrategy
from automata.search.root import RootTarget
from goa2.domain.types import HeroID
from goa2.engine.setup import GameSetup

ITERATIONS = 3


@pytest.fixture
def two_workers(monkeypatch):
    monkeypatch.setenv("GOA2_SEARCH_WORKERS", "2")
    root_parallel.shutdown_search_pool()
    yield 2
    root_parallel.shutdown_search_pool()


def _strategy(workers: int) -> tuple[RootParallelStrategy, ISMCTSStrategy]:
    policy = HeuristicAgent(seed=7)
    config = SearchConfig(
        iterations=ITERATIONS,
        decision_timeout_seconds=None,
        seed=7,
        cutoff_limit=1,
        leaf_mode=LeafMode.BOUNDED_CONTINUATION,
    )
    local = ISMCTSStrategy(
        environment_policy=policy,
        config=config,
        prior=HeuristicPrior(policy),
        leaf_evaluator=HeuristicLeafEvaluator(),
        continuation_policy=AgentContinuationPolicy(policy),
    )
    return (
        RootParallelStrategy(
            config=config, workers=workers, local=local, leaf_evaluator=HeuristicLeafEvaluator()
        ),
        local,
    )


def test_root_parallel_sums_the_visits_of_independent_searches(two_workers) -> None:
    state = GameSetup.create_game(
        "src/goa2/data/maps/forgotten_island.json",
        ["Wasp", "Xargatha"],
        ["Arien", "Brogan"],
        game_type="LONG",
        seed=4,
    )
    hero = state.get_hero(HeroID("hero_wasp"))
    assert hero is not None
    target = RootTarget.card(hero_id=hero.id, owned_hero_ids=frozenset({hero.id}))
    legal = tuple(card.id for card in hero.hand)
    strategy, _ = _strategy(two_workers)

    result = strategy.select(state, hero.team, target, legal)

    assert result.candidates == legal
    root = result.search_result.root
    assert root.visits == sum(child.visits for child in root.children.values())
    # Each worker completes its own iteration budget.
    assert root.visits == two_workers * ITERATIONS
    assert result.selected_candidate == max(
        legal,
        key=lambda key: (
            (root.children[key].visits, root.children[key].q) if key in root.children else (0, 0)
        ),
    )


def test_a_forced_root_is_answered_in_process(two_workers) -> None:
    class Local:
        strategy_id = "local"

        def select(self, state, team, target, candidates):
            from automata.search.ismcts.strategy import StrategyResult

            return StrategyResult(tuple(candidates), 0)

    strategy = RootParallelStrategy(
        config=SearchConfig(),
        workers=two_workers,
        local=Local(),
        leaf_evaluator=HeuristicLeafEvaluator(),
    )
    assert strategy.select(None, None, None, ("only",)).selected_candidate == "only"
    assert root_parallel._pool is None
