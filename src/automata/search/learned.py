"""Learned-model runtime adapters for the model-neutral classic search contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Never

from automata.models.contracts import (
    ArtifactError,
    DecisionObservation,
    LearnedModelOutput,
    LearnedModelRuntime,
    LearnedPolicyOutput,
    LearnedPolicyRuntime,
    LearnedStableValueOutput,
    LearnedStableValueRuntime,
    StableValueObservation,
)
from automata.observation import encode_search_context, legal_keys_for_decision
from automata.observation.value_encoder import encode_stable_value
from goa2.domain.state import GameState

from .contracts import (
    ComponentInferenceError,
    ComponentUnavailableError,
    LeafEvaluation,
    PolicyScores,
    ScoreSemantics,
    SearchContext,
    StableValueContext,
)


def _translate_runtime_error(exc: Exception) -> Never:
    """Preserve the search component's availability/inference error boundary."""
    if isinstance(exc, ArtifactError):
        raise ComponentUnavailableError(str(exc)) from exc
    if isinstance(exc, RuntimeError):
        raise ComponentInferenceError(str(exc)) from exc
    raise exc


def _evaluate_policy(
    runtime: LearnedPolicyRuntime | LearnedModelRuntime,
    observation: DecisionObservation,
) -> LearnedPolicyOutput | LearnedModelOutput:
    try:
        if isinstance(runtime, LearnedPolicyRuntime):
            return runtime.evaluate_policy(observation)
        return runtime.evaluate(observation)
    except (ComponentUnavailableError, ComponentInferenceError):
        raise
    except Exception as exc:
        _translate_runtime_error(exc)


def _evaluate(runtime: LearnedModelRuntime, observation: DecisionObservation) -> LearnedModelOutput:
    try:
        return runtime.evaluate(observation)
    except (ComponentUnavailableError, ComponentInferenceError):
        raise
    except Exception as exc:
        _translate_runtime_error(exc)


def _evaluate_stable_value(
    runtime: LearnedStableValueRuntime,
    observation: StableValueObservation,
) -> LearnedStableValueOutput:
    try:
        return runtime.evaluate_stable_value(observation)
    except (ComponentUnavailableError, ComponentInferenceError):
        raise
    except Exception as exc:
        _translate_runtime_error(exc)


class LearnedSearchPolicy:
    """Score a canonical observation and return logits in the caller's legal order."""

    def __init__(self, runtime: LearnedPolicyRuntime | LearnedModelRuntime) -> None:
        self.runtime = runtime

    def score(self, context: SearchContext, state: GameState, legal_actions) -> PolicyScores:
        legal = tuple(legal_actions)
        canonical = tuple(legal_keys_for_decision(context.decision))
        if len(legal) != len(canonical) or any(action not in legal for action in canonical):
            raise ValueError("caller actions must contain the exact canonical legal candidates")
        observation = encode_search_context(context, state, canonical)
        output = _evaluate_policy(self.runtime, observation)
        expected = tuple(candidate.candidate_id for candidate in observation.candidates)
        if output.candidate_ids != expected:
            raise ValueError("runtime candidates must preserve exact legal action order")
        canonical_logits = tuple(float(value) for value in output.policy_logits)
        logits = tuple(canonical_logits[canonical.index(action)] for action in legal)
        return PolicyScores(legal, logits, ScoreSemantics.LOGITS)


class LearnedLeafEvaluator:
    """Evaluate a nonterminal leaf from the fixed root perspective."""

    recipe_id = "learned-value-head-v1"

    def __init__(self, runtime: LearnedModelRuntime) -> None:
        self.runtime = runtime

    def evaluate(self, context: SearchContext, state: GameState) -> LeafEvaluation:
        legal = legal_keys_for_decision(context.decision)

        if not legal:
            raise ValueError("leaf decision has no encodable legal candidates")
        output = _evaluate(self.runtime, encode_search_context(context, state, legal))
        return LeafEvaluation(value=output.value)


class LearnedStableValueEvaluator:
    """Evaluate an authoritative stable boundary with native value inference."""

    recipe_id = "learned-stable-boundary-value-v1"

    def __init__(self, runtime: LearnedStableValueRuntime) -> None:
        if not isinstance(runtime, LearnedStableValueRuntime):
            raise TypeError("runtime must implement LearnedStableValueRuntime")
        self.runtime = runtime

    def evaluate_stable_value(
        self, context: StableValueContext, state: GameState
    ) -> LeafEvaluation:
        observation = encode_stable_value(
            state,
            context.boundary,
            viewer_hero_id=context.root_viewer_id,
            perspective_team=context.perspective_team,
        )
        output = _evaluate_stable_value(self.runtime, observation)
        return LeafEvaluation(value=output.value)


class HybridLeaf:
    """Leaf for today's BOUNDED search: wherever the 2-round heuristic rollout
    stops, the same heuristic plays on to the next stable boundary (usually
    just the rest of planning) and the Gen1 net values that position. The net
    was trained only on stable boundaries, so it never sees a mid-step state."""

    recipe_id = "bounded-then-stable-learned-value-v1"

    def __init__(self, runtime: Any, policy: Any) -> None:
        from automata.search.continuation import AgentContinuationPolicy

        self._value = LearnedStableValueEvaluator(runtime)
        self._policy = policy
        self._continuation = AgentContinuationPolicy(policy)

    def evaluate(self, context: Any, state: Any) -> Any:
        from dataclasses import replace

        from automata.runtime.clone import clone_state
        from automata.runtime.value_boundary import detect_stable_value_boundary
        from automata.search.contracts import LeafEvaluation, StableValueContext

        # ponytail: borrows the engine's private simulator; promote a public
        # "advance to stable boundary" helper if this mode graduates.
        from automata.search.ismcts.engine import _Simulator, legal_keys, terminal_reward

        boundary = detect_stable_value_boundary(state)
        if boundary is None:
            state = clone_state(state)  # the leaf state stays as the search left it
            decision = context.decision
            if decision.hero is not None:
                decision = replace(decision, hero=state.get_hero(decision.hero.id))
            context = context.for_decision(decision, owner_id=context.current_owner_id)
            legal = tuple(legal_keys(decision))
            key = self._continuation.choose(context, state, decision, legal) if legal else None
            sim = _Simulator(
                state, context.perspective_team, self._policy, owned_hero_ids=frozenset()
            )
            reached, boundary = sim.apply_stable_transition_root(
                decision, key, continuation_policy=self._continuation, context=context
            )
            if reached.is_terminal:
                won = terminal_reward(reached.winner, context.perspective_team, state=state)
                return LeafEvaluation(value=2.0 * won - 1.0)
        return self._value.evaluate_stable_value(
            StableValueContext(context.root_viewer_id, context.perspective_team, boundary), state
        )


_ARTIFACTS: dict[tuple[str, str], Any] = {}
_ARTIFACT_RUNTIMES: dict[tuple[str, str, tuple[str, ...]], Any] = {}


class ArtifactHybridLeaf:
    """``HybridLeaf`` named by a Gen1 artifact: pickles as path and digest, and
    each process loads the net once (root-parallel workers receive the leaf
    with every decision). The runtime is scoped to the game's own heroes, on
    the LONG forgotten_island scope the nets are trained for."""

    recipe_id = HybridLeaf.recipe_id

    def __init__(self, path: str, digest: str, *, seed: int = 0) -> None:
        self.path, self.digest, self.seed = str(path), digest, seed
        self._leaf: HybridLeaf | None = None

    def __getstate__(self) -> dict[str, Any]:
        return {"path": self.path, "digest": self.digest, "seed": self.seed}

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._leaf = None

    def evaluate(self, context: Any, state: Any) -> Any:
        if self._leaf is None:
            from automata.agents.heuristic_agent import HeuristicAgent

            heroes = tuple(h.name for team in state.teams.values() for h in team.heroes)
            self._leaf = HybridLeaf(
                artifact_runtime(self.path, self.digest, heroes),
                HeuristicAgent(seed=self.seed, live_hints=True),
            )
        return self._leaf.evaluate(context, state)


def preload_artifact(path: str, digest: str) -> Any:
    """The loaded Gen1 artifact (weights and schemas), once per process, from
    the product-side loader (search must not import the training package)."""
    key = (str(path), digest)
    if key not in _ARTIFACTS:
        import json

        import torch

        from automata.models.contracts import ArtifactError
        from automata.models.shared_encoder.artifacts.gen1_io import load_gen1_model_artifact
        from goa2.data.heroes import HeroRegistry

        torch.set_num_threads(1)  # one search process per core already
        manifest = json.loads((Path(path) / "manifest.json").read_text())
        known = set(HeroRegistry.list_heroes())
        heroes = [hero for hero in manifest["supported_heroes"] if hero in known]
        loaded = load_gen1_model_artifact(path, requirements=_gen1_requirements(heroes))
        if loaded.manifest.model_digest != digest:
            raise ArtifactError(f"model digest mismatch for {path}")
        _ARTIFACTS[key] = loaded
    return _ARTIFACTS[key]


def artifact_runtime(path: str, digest: str, heroes: tuple[str, ...]) -> Any:
    """A runtime over that artifact for exactly this game's heroes (cheap once loaded)."""
    key = (str(path), digest, tuple(sorted(heroes)))
    if key not in _ARTIFACT_RUNTIMES:
        from automata.models.shared_encoder.gen1_runtime import Gen1SharedEncoderRuntime

        loaded = preload_artifact(path, digest)
        _ARTIFACT_RUNTIMES[key] = Gen1SharedEncoderRuntime(
            model=loaded.model,
            decision_schema=loaded.decision_schema,
            stable_value_schema=loaded.stable_value_schema,
            requirements=_gen1_requirements(heroes),
            supported_heroes=loaded.manifest.supported_heroes,
            supported_maps=loaded.manifest.supported_maps,
            supported_game_types=loaded.manifest.supported_game_types,
            device="cpu",
        )
    return _ARTIFACT_RUNTIMES[key]


def _gen1_requirements(heroes: Any) -> Any:
    """Gen1 serving requirements for these heroes on the LONG forgotten_island
    scope, built like goa2.server.bot_factory._runtime_requirements."""
    from automata.models.contracts import CURRENT_MAP_SCHEMA_VERSION, Gen1RuntimeRequirements
    from automata.models.contracts.compatibility import GEN1_RUNTIME_COMPATIBILITY_VERSION
    from automata.models.shared_encoder.schema import StableValueTensorSchema, TensorFeatureSchema
    from automata.observation.hero_adapters import HeroObservationAdapterRegistry

    decision, stable = TensorFeatureSchema.current(), StableValueTensorSchema.current()
    adapters = HeroObservationAdapterRegistry()
    versions = adapters.registered_versions
    names = frozenset(heroes)
    return Gen1RuntimeRequirements(
        runtime_compatibility_version=GEN1_RUNTIME_COMPATIBILITY_VERSION,
        decision_observation_schema_version=decision.observation_schema_version,
        stable_value_observation_schema_version=stable.observation_schema_version,
        graph_observation_schema_version=stable.graph_observation_schema_version,
        map_schema_version=CURRENT_MAP_SCHEMA_VERSION,
        heroes=names,
        map_id="forgotten_island",
        game_type="LONG",
        hero_adapter_versions={
            "generic": adapters.generic_version,
            **{name: versions.get(name, adapters.generic_version) for name in sorted(names)},
        },
    )


__all__ = [
    "ArtifactHybridLeaf",
    "HybridLeaf",
    "LearnedLeafEvaluator",
    "LearnedSearchPolicy",
    "LearnedStableValueEvaluator",
]
