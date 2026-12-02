"""The hybrid arena leaf hands the net only real stable boundaries."""

from automata.agents.heuristic_agent import HeuristicAgent
from automata.decision import DecisionDescriptor
from automata.models.contracts import LearnedStableValueOutput
from automata.runtime.effects import register_all_effects
from automata.runtime.value_boundary import detect_stable_value_boundary
from automata.search.contracts import SearchContext
from automata.search.learned import HybridLeaf
from goa2.domain.models import GamePhase, TeamColor
from goa2.domain.types import HeroID
from goa2.engine.session import GameSession
from goa2.engine.setup import GameSetup


class _Net:
    def __init__(self) -> None:
        self.boundaries: list[str] = []

    def evaluate_stable_value(self, observation):
        self.boundaries.append(observation.boundary_kind)
        return LearnedStableValueOutput(value=0.25)


def test_hybrid_leaf_plays_on_to_a_stable_boundary_before_the_net_values_it() -> None:
    register_all_effects()
    state = GameSetup.create_game(
        "src/goa2/data/maps/forgotten_island.json",
        ["Wasp"],
        ["Arien"],
        game_type="LONG",
        seed=73,
    )
    wasp = state.get_hero(HeroID("hero_wasp"))
    arien = state.get_hero(HeroID("hero_arien"))
    assert wasp is not None and arien is not None
    net = _Net()
    leaf = HybridLeaf(net, HeuristicAgent(seed=1))
    context = SearchContext(
        root_viewer_id="hero_wasp",
        perspective_team=TeamColor.RED,
        current_owner_id="hero_wasp",
        decision=DecisionDescriptor("CARD", hero=wasp),
    )

    # Clean planning is itself a stable boundary: valued as it stands.
    assert leaf.evaluate(context, state).value == 0.25
    assert net.boundaries == ["PLANNING_READY"]

    # Arien already committed: not stable, so Wasp's card is played out first.
    GameSession(state).commit_card(HeroID("hero_arien"), arien.hand[0])
    assert detect_stable_value_boundary(state) is None
    hand = len(wasp.hand)
    assert leaf.evaluate(context, state).value == 0.25
    assert net.boundaries[-1] == "ACTOR_READY"
    assert state.phase is GamePhase.PLANNING and len(wasp.hand) == hand  # leaf state untouched


def test_artifact_hybrid_leaf_pickles_as_its_artifact_name() -> None:
    import pickle

    from automata.search.learned import ArtifactHybridLeaf

    leaf = ArtifactHybridLeaf("runs/gen1/some-model", "abc", seed=3)
    leaf._leaf = object()  # a loaded net never travels to the search workers
    copy = pickle.loads(pickle.dumps(leaf))
    assert (copy.path, copy.digest, copy.seed, copy._leaf) == (
        "runs/gen1/some-model",
        "abc",
        3,
        None,
    )
