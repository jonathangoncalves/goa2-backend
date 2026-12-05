from __future__ import annotations

from automata.search.ismcts.engine import choose_root_action
from automata.search.node import Node


def _root(stats: dict[str, list[float]]) -> Node:
    root = Node()
    for key, values in stats.items():
        child = root.children.setdefault(key, Node())
        for value in values:
            child.update(value)
            root.update(value)
    return root


PRIORS = {"move": 0.6, "hold": 0.1, "skill": 0.3}


def test_without_evidence_z_the_most_visited_action_is_played() -> None:
    root = _root({"move": [0.5] * 3, "hold": [0.5] * 5, "skill": [0.5] * 2})
    assert choose_root_action(root, list(PRIORS), PRIORS, None) == "hold"


def test_noise_does_not_override_the_prior() -> None:
    # hold looks a bit better, but well inside the spread of the rollouts.
    root = _root({"move": [0.2, 0.8, 0.3, 0.7], "hold": [0.3, 0.9, 0.4, 0.8], "skill": [0.5, 0.5]})
    assert choose_root_action(root, list(PRIORS), PRIORS, 2.0) == "move"


def test_a_clear_advantage_overrides_the_prior() -> None:
    root = _root(
        {"move": [0.40, 0.42, 0.41, 0.39] * 2, "hold": [0.70, 0.72, 0.71, 0.69] * 2, "skill": [0.5]}
    )
    assert choose_root_action(root, list(PRIORS), PRIORS, 2.0) == "hold"


def test_a_clear_advantage_on_too_few_rollouts_does_not_override() -> None:
    root = _root({"move": [0.40, 0.42], "hold": [0.70, 0.72], "skill": [0.5]})
    assert choose_root_action(root, list(PRIORS), PRIORS, 2.0) == "move"


def test_an_unexplored_favourite_falls_back_to_the_most_visited() -> None:
    root = _root({"hold": [0.5] * 3, "skill": [0.5] * 2})
    assert choose_root_action(root, list(PRIORS), PRIORS, 2.0) == "hold"


def test_among_equally_rated_actions_the_search_decides() -> None:
    tied = {"move": 0.4, "hold": 0.4, "skill": 0.2}
    root = _root({"move": [0.5] * 2, "hold": [0.5] * 4, "skill": [0.5] * 3})
    assert choose_root_action(root, list(tied), tied, 2.0) == "hold"


def test_a_tiny_gap_between_noiseless_actions_is_not_evidence() -> None:
    root = _root({"move": [0.500] * 8, "hold": [0.505] * 8, "skill": [0.5]})
    assert choose_root_action(root, list(PRIORS), PRIORS, 2.0) == "move"


def test_once_the_favourite_is_ruled_out_the_prior_picks_among_the_rest() -> None:
    # move is clearly worse; hold edges skill, but well inside the noise.
    root = _root(
        {
            "move": [0.30, 0.32, 0.31, 0.29] * 2,
            "hold": [0.50, 0.70, 0.60, 0.65] * 2,
            "skill": [0.45, 0.65, 0.55, 0.60] * 2,
        }
    )
    assert choose_root_action(root, list(PRIORS), PRIORS, 2.0) == "skill"


def test_letting_a_hero_die_needs_stronger_evidence_than_other_overrides() -> None:
    """05/12: Tali passed with Ancestral Totem in hand and died on noise."""
    priors = {"totem": 0.9, "PASS": 0.1}
    # PASS ahead by ~2.4 standard errors: an ordinary override at z=2, not
    # enough to give up the defense that saves the hero.
    root = _root({"totem": [0.30, 0.50] * 6, "PASS": [0.40, 0.60] * 6})
    assert choose_root_action(root, list(priors), priors, 2.0) == "PASS"
    assert choose_root_action(root, list(priors), priors, 2.0, defense=True) == "totem"
    # A large gap still lets the hero die (NebKher back beside his beach).
    root = _root({"totem": [0.20, 0.30] * 6, "PASS": [0.50, 0.60] * 6})
    assert choose_root_action(root, list(priors), priors, 2.0, defense=True) == "PASS"
    # With no saving card the prior favours PASS: nothing changes.
    weak = {"PASS": 0.9, "weak": 0.1}
    root = _root({"PASS": [0.30, 0.50] * 6, "weak": [0.40, 0.60] * 6})
    assert choose_root_action(root, list(weak), weak, 2.0, defense=True) == "weak"
