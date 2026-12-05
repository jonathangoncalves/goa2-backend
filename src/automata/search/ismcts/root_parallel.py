"""Root-parallel ISMCTS: one decision searched by several processes at once.

Each worker runs an independent search of the same root with its own seed, so
it samples its own hidden-information worlds and rollouts. Root visits and
values are summed and the most-visited action wins, the same rule a single
search uses. Threads would share one core (the GIL); processes do not.

Only the classic heuristic search runs here: the worker rebuilds the policy,
prior and continuation the way ``agent_for_spec`` does for a heuristic ISMCTS
bot (with or without its live hints), and uses the caller's leaf evaluator. The configured iteration budget
applies per worker.

Workers are enabled with ``GOA2_SEARCH_WORKERS`` (searches per decision,
default 1 = off).
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import pickle
import random
import threading
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import replace

from goa2.domain.models import TeamColor
from goa2.domain.state import GameState

from ..config import PROD_SEARCH_CONCURRENCY, SearchConfig
from ..contracts import LeafEvaluator
from ..node import Key, Node
from ..root import RootTarget
from .engine import (
    SearchResult,
    _root_action_diagnostics,
    choose_root_action,
    is_defense,
    root_priors,
    search,
)
from .strategy import SearchStrategy, StrategyResult

logger = logging.getLogger(__name__)

# search() stops at 90% of its timeout to leave room for delivering the
# result; workers aim at that same instant, and the caller waits up to 95%
# for their answers to arrive, inside the server's hard timeout.
_DEADLINE_FRACTION = 0.9
_COLLECT_FRACTION = 0.95

# visits, total_value, total_squared_value of each root action, and the prior
# probability of each (None without a prior)
RootStats = tuple[dict[Key, tuple[int, float, float]], dict[Key, float] | None]


def search_workers() -> int:
    return max(1, int(os.environ.get("GOA2_SEARCH_WORKERS", "1")))


def _search_root(payload: bytes, seed: int, deadline: float | None) -> RootStats | str:
    """Worker side: one independent search. Returns root stats, or why it failed
    (as text: engine errors do not all survive pickling)."""
    from automata.agents.heuristic_agent import HeuristicAgent
    from automata.search.continuation import AgentContinuationPolicy
    from automata.search.heuristic import HeuristicPrior

    state, team, target, legal, cfg, leaf, live_hints = pickle.loads(payload)
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "no time left when the worker started"
        cfg = replace(cfg, decision_timeout_seconds=remaining / _DEADLINE_FRACTION)
    policy = HeuristicAgent(seed=seed, live_hints=live_hints)
    try:
        result = search(
            state,
            team,
            legal,
            policy,
            replace(cfg, seed=seed),
            HeuristicPrior(policy),
            root_target=target,
            continuation_policy=AgentContinuationPolicy(policy),
            leaf_evaluator=leaf,
            root_prior=HeuristicPrior(
                HeuristicAgent(seed=seed, live_hints=live_hints, exact_cards=True)
            ),
        )
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"
    stats = {
        key: (child.visits, child.total_value, child.total_squared_value)
        for key, child in result.root.children.items()
    }
    return stats, root_priors(result)


class RootParallelStrategy:
    strategy_id = "ismcts-root-parallel"

    def __init__(
        self,
        *,
        config: SearchConfig,
        workers: int,
        local: SearchStrategy,
        leaf_evaluator: LeafEvaluator,
        evidence_z: float | None = None,
        live_hints: bool = False,
    ) -> None:
        """``local`` answers forced (single-candidate) roots in process;
        ``evidence_z`` as in ``choose_root_action``; ``live_hints`` as in
        ``HeuristicAgent``, matching the caller's policy."""
        self._evidence_z = evidence_z
        self._live_hints = live_hints
        self._cfg = config
        self._workers = workers
        self._local = local
        self._leaf = leaf_evaluator
        self._rng = random.Random(config.seed)

    def select(
        self,
        state: GameState,
        perspective_team: TeamColor,
        root_target: RootTarget,
        legal_candidates: Sequence[Key],
    ) -> StrategyResult[Key]:
        legal = tuple(legal_candidates)
        if len(legal) < 2:
            return self._local.select(state, perspective_team, root_target, legal)

        timeout = self._cfg.decision_timeout_seconds
        started = time.monotonic()
        deadline = None if timeout is None else started + timeout * _DEADLINE_FRACTION
        payload = pickle.dumps(
            (state, perspective_team, root_target, legal, self._cfg, self._leaf, self._live_hints),
            protocol=pickle.HIGHEST_PROTOCOL,
        )
        seeds = [self._rng.getrandbits(63) for _ in range(self._workers)]
        pool = search_pool()
        try:
            futures = [pool.submit(_search_root, payload, seed, deadline) for seed in seeds]
        except (BrokenProcessPool, RuntimeError):
            _discard_search_pool(pool)
            raise
        done, late = wait(
            futures,
            timeout=(
                None
                if timeout is None
                else started + timeout * _COLLECT_FRACTION - time.monotonic()
            ),
        )
        for future in late:
            future.cancel()

        root = Node()
        priors: dict[Key, float] | None = None
        errors = [f"{len(late)} worker(s) late"] if late else []
        for future in futures:
            if future not in done:
                continue
            try:
                stats = future.result()
            except BrokenProcessPool:
                _discard_search_pool(pool)
                raise
            if isinstance(stats, str):
                errors.append(stats)
                continue
            children, worker_priors = stats
            priors = priors or worker_priors
            for key, (visits, total, squared) in children.items():
                child = root.children.setdefault(key, Node())
                child.visits += visits
                child.total_value += total
                child.total_squared_value += squared
                root.visits += visits
                root.total_value += total
                root.total_squared_value += squared
        if root.visits == 0:
            raise RuntimeError("root-parallel search completed no simulation: " + "; ".join(errors))
        if errors:
            logger.warning("root-parallel search: %s", "; ".join(errors))

        # Same rule as a single search, over the summed statistics.
        best = choose_root_action(
            root, legal, priors, self._evidence_z, defense=is_defense(root_target.request)
        )
        result = SearchResult(root, best, _root_action_diagnostics(root, legal, priors))
        return StrategyResult(legal, legal.index(best), search_result=result)


_pool: ProcessPoolExecutor | None = None
_pool_guard = threading.Lock()


def _init_worker() -> None:
    # A spawned worker starts with an empty card-effect registry.
    from goa2.bootstrap import register_all_effects

    register_all_effects()
    hybrid = os.environ.get("GOA2_HYBRID_VALUE_MODEL")
    if hybrid:
        # Load the experimental hybrid leaf's net now, not inside the first
        # decision's time budget (see goa2.server.bot_factory).
        from automata.search.learned import preload_artifact

        path, _, digest = hybrid.rpartition(":")
        preload_artifact(path, digest)


def search_pool() -> ProcessPoolExecutor:
    """The shared pool: room for every concurrent search to use all its workers.

    "spawn" because the server forks from a process that already runs threads.
    """
    global _pool
    with _pool_guard:
        if _pool is None:
            _pool = ProcessPoolExecutor(
                max_workers=search_workers() * PROD_SEARCH_CONCURRENCY,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_init_worker,
            )
        return _pool


def _discard_search_pool(failed: ProcessPoolExecutor) -> None:
    global _pool
    with _pool_guard:
        if _pool is failed:
            _pool = None
    failed.shutdown(wait=False, cancel_futures=True)


def prewarm_search_pool() -> None:
    """Start every worker now; each takes seconds to spawn and import the engine."""
    pool = search_pool()
    wait([pool.submit(os.getpid) for _ in range(search_workers() * PROD_SEARCH_CONCURRENCY)])


def shutdown_search_pool() -> None:
    global _pool
    with _pool_guard:
        pool, _pool = _pool, None
    if pool is not None:
        # Wait: without it the server's exit can leave the workers running as
        # orphans (each holds the engine in memory).
        pool.shutdown(wait=True, cancel_futures=True)


__all__ = [
    "RootParallelStrategy",
    "prewarm_search_pool",
    "search_pool",
    "search_workers",
    "shutdown_search_pool",
]
