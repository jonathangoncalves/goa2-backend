"""Policy targets from move values (the Gumbel AlphaZero idea, simplified).

Self-play visit counts came out nearly flat (docs v26): the cheap search gives
every move the same material value, so the policy head had nothing to learn.
Here an expensive search scores every root option instead: today's BOUNDED
search (2-round heuristic rollout) with a Gen1 net valuing where the rollout
stops (``HybridLeaf``), every option revealed at the root and given about the
same number of simulations. The target is ``softmax(beta * q)`` over those
values, with q the side's win chance in [0, 1].

Only roots with 2..``max_options`` choices get a target (wide hex choices
would need sequential halving over a sample of options, as in the paper).
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from automata.search.node import Key


@dataclass(frozen=True, slots=True)
class MoveValues:
    """Per legal candidate, in order: mean value (win chance) and visits."""

    q: tuple[float, ...]
    visits: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class MoveValueTeacherSpec:
    """What a generation run asks of the teacher (picklable, goes in meta.json)."""

    model_path: str
    model_digest: str
    fraction: float  # share of eligible roots that get a target (playout cap randomization)
    sims_per_option: int
    beta: float
    max_options: int = 8
    paired: bool = False  # common random numbers across options (docs v33)

    def __post_init__(self) -> None:
        if not 0.0 < self.fraction <= 1.0:
            raise ValueError("teacher fraction must be in (0, 1]")
        if self.beta < 0.0 or not math.isfinite(self.beta):
            raise ValueError("teacher beta must be finite and >= 0")
        if not Path(self.model_path).exists():
            raise ValueError(f"teacher model {self.model_path!r} not found")


class MoveValueTeacher:
    def __init__(
        self,
        runtime: Any,
        *,
        sims_per_option: int = 4,
        max_options: int = 8,
        fraction: float = 1.0,
        beta: float = 0.0,
        seed: int = 0,
        paired: bool = False,
    ) -> None:
        if sims_per_option < 1 or max_options < 2:
            raise ValueError("sims_per_option >= 1 and max_options >= 2")
        self._runtime = runtime
        self.sims_per_option = sims_per_option
        self.max_options = max_options
        self.fraction = fraction
        self.beta = beta
        self._rng = random.Random(seed)
        self._calls = 0
        self.paired = paired

    def target(
        self, state: Any, perspective_team: Any, root_target: Any, legal: Sequence[Key]
    ) -> tuple[float, ...] | None:
        """A policy target for this root, or None: out of scope, or not drawn
        (only ``fraction`` of the eligible roots pay for the expensive search)."""
        if not 2 <= len(legal) <= self.max_options or self._rng.random() >= self.fraction:
            return None
        self._calls += 1
        values = self.evaluate(
            state, perspective_team, root_target, legal, seed=self._rng.randrange(2**31)
        )
        return None if values is None else move_value_target(values.q, self.beta)

    def evaluate(
        self,
        state: Any,
        perspective_team: Any,
        root_target: Any,
        legal: Sequence[Key],
        *,
        seed: int,
    ) -> MoveValues | None:
        """Values for each legal root option, or None when the root is out of
        scope (a single choice, or more than ``max_options``)."""
        from automata.agents.heuristic_agent import HeuristicAgent
        from automata.search.config import SearchConfig
        from automata.search.continuation import AgentContinuationPolicy
        from automata.search.contracts import LeafMode
        from automata.search.heuristic import HeuristicPrior
        from automata.search.ismcts.strategy import ISMCTSStrategy
        from automata.search.learned import HybridLeaf

        legal = tuple(legal)
        n = len(legal)
        if not 2 <= n <= self.max_options:
            return None
        if self.paired:
            return self._evaluate_paired(state, perspective_team, root_target, legal, seed=seed)
        policy = HeuristicAgent(seed=seed, live_hints=True)
        config = SearchConfig(
            iterations=self.sims_per_option * n,
            seed=seed,
            cutoff_limit=2,
            leaf_mode=LeafMode.BOUNDED_CONTINUATION,
            root_widening_c=float(n),  # every option revealed from the first visits
        )
        strategy = ISMCTSStrategy(
            environment_policy=policy,
            config=config,
            prior=HeuristicPrior(policy),
            leaf_evaluator=HybridLeaf(
                self._runtime, HeuristicAgent(seed=seed + 1, live_hints=True)
            ),
            continuation_policy=AgentContinuationPolicy(policy),
        )
        result = strategy.select(state, perspective_team, root_target, legal)
        root = result.search_result.root
        stats = [root.children.get(key) for key in legal]
        seen = [child.q for child in stats if child is not None and child.visits]
        if not seen:
            return None
        fill = sum(seen) / len(seen)  # an unvisited option counts as the average one
        return MoveValues(
            q=tuple(c.q if c is not None and c.visits else fill for c in stats),
            visits=tuple(c.visits if c is not None else 0 for c in stats),
        )

    def _evaluate_paired(
        self,
        state: Any,
        perspective_team: Any,
        root_target: Any,
        legal: tuple[Key, ...],
        *,
        seed: int,
    ) -> MoveValues:
        """Common random numbers: simulation j of every option starts from the
        same sampled hidden cards and the same policy seeds, so the comparison
        between options is paired and most of the shared luck cancels out."""
        from automata.agents.heuristic_agent import HeuristicAgent
        from automata.runtime.determinize import determinize
        from automata.search.config import SearchConfig
        from automata.search.continuation import AgentContinuationPolicy
        from automata.search.contracts import LeafMode, SearchContext

        # ponytail: drives the engine's private simulator and edge evaluation;
        # promote a public "evaluate root edge" helper if paired values stay.
        from automata.search.ismcts.engine import (
            _decision_owner_id,
            _evaluate_selected_edge,
            _Simulator,
        )
        from automata.search.learned import HybridLeaf

        owner = root_target.decision_owner_hero_id
        totals = [0.0] * len(legal)
        for j in range(self.sims_per_option):
            sample = random.Random(seed).randrange(2**31) + j
            cfg = SearchConfig(
                iterations=1,
                seed=sample,
                cutoff_limit=2,
                leaf_mode=LeafMode.BOUNDED_CONTINUATION,
            )
            for index, key in enumerate(legal):
                policy = HeuristicAgent(seed=sample, live_hints=True)
                world = determinize(state, owner, random.Random(sample))
                sim = _Simulator(
                    world,
                    perspective_team,
                    policy,
                    owned_hero_ids=root_target.owned_hero_ids,
                    cfg=cfg,
                )
                decision = sim.advance_to_root(root_target)
                context = SearchContext(
                    root_viewer_id=owner,
                    perspective_team=perspective_team,
                    current_owner_id=owner,
                    decision=decision,
                )
                context = context.for_decision(
                    decision, owner_id=_decision_owner_id(sim.state, decision, context)
                )
                totals[index] += _evaluate_selected_edge(
                    sim,
                    decision,
                    key,
                    cfg,
                    root_target,
                    is_root=True,
                    context=context,
                    continuation_policy=AgentContinuationPolicy(policy),
                    leaf_evaluator=HybridLeaf(
                        self._runtime, HeuristicAgent(seed=sample + 1, live_hints=True)
                    ),
                    cutoff_observer=None,
                )
        k = self.sims_per_option
        return MoveValues(q=tuple(t / k for t in totals), visits=(k,) * len(legal))


def move_value_target(q: Sequence[float], beta: float) -> tuple[float, ...]:
    """``softmax(beta * q)``: beta 0 is uniform, large beta picks the best."""
    top = max(q)
    weights = [math.exp(beta * (value - top)) for value in q]
    total = sum(weights)
    return tuple(weight / total for weight in weights)


__all__ = ["MoveValueTeacher", "MoveValueTeacherSpec", "MoveValues", "move_value_target"]
