"""Dry runs of a choice: does it do anything before it would stop?

The rules do not let a hero take an action whose first required choice has
nothing to pick (an attack with no target, a spell with no target). Card
texts are too varied to read that statically, so the choice is tried on a
copy of the game up to its first decision: it is offered unless it stops
there, for want of a candidate, before anything observable happened. Steps
before the action that may change the answer (a passive "before attacking",
pre-action movement, picking which piece acts) ask for a choice of their own,
which keeps the action on offer.
"""

from __future__ import annotations

import contextvars
import copy
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from goa2.domain.state import GameState

if TYPE_CHECKING:
    from goa2.domain.input import InputRequest
    from goa2.engine.steps.base import GameStep

_depth: contextvars.ContextVar[int] = contextvars.ContextVar("probe_depth", default=0)


def clone_state(state: GameState) -> GameState:
    """An independent copy of ``state`` that shares the static board geometry.

    Board tiles are shared too: ``GameState`` writes occupancy by replacing a
    tile, never in place, so the copy needs only its own tiles dict.
    """
    board = state.board
    clone = copy.deepcopy(state, {id(board): board})
    new_board = board.model_copy()
    new_board.tiles = dict(board.tiles)
    clone.board = new_board
    return clone


def probing() -> int:
    """How many dry runs enclose the current code (0 in real play)."""
    return _depth.get()


@contextmanager
def _nested() -> Iterator[None]:
    token = _depth.set(_depth.get() + 1)
    try:
        yield
    finally:
        _depth.reset(token)


def choice_does_something(
    state: GameState,
    step: GameStep,
    selection: Any,
    *,
    worth_asking: Callable[[InputRequest], bool] | None = None,
    floor: int | None = None,
) -> bool:
    """Answer ``step`` with ``selection`` on a copy of ``state`` and run on.

    False only when the answer leads to an aborted action (a mandatory choice
    with no candidate) before any further decision and without any event.
    ``worth_asking`` decides whether the next decision counts (default: any
    does); one it rejects counts as nothing to pick. By default only the steps
    the answer pushes are run; ``floor=0`` also runs the steps already waiting
    on the stack below it (a "choose one" whose modes are queued after it).
    """
    trial_state = clone_state(state)
    trial = step.model_copy(deep=True)
    trial.pending_input = {"selection": selection}
    stack = trial_state.execution_stack
    base = len(stack) if floor is None else floor
    context = trial_state.execution_context
    with _nested():
        result = trial.resolve(trial_state, context)
        if not (result.is_finished or result.requires_input or result.abort_action):
            stack.append(trial)
        for _ in range(_STEP_BUDGET):
            if result.abort_action:
                return False
            if result.requires_input:
                request = result.input_request
                return worth_asking is None or request is None or worth_asking(request)
            if result.new_steps:
                stack.extend(reversed(result.new_steps))
            if len(stack) <= base:
                return True
            current = stack.pop()
            if current.should_skip(context):
                result = _SKIPPED
                continue
            result = current.resolve(trial_state, context)
            if result.events:
                return True
            if not result.is_finished:
                stack.append(current)
    # A long chain with no decision is not "nothing to pick": keep it on offer.
    return True


# Steps a dry run may resolve before it gives up and keeps the choice.
_STEP_BUDGET = 500


# Stands in for the result of a step its own condition skipped.
_SKIPPED: Any = SimpleNamespace(abort_action=False, requires_input=False, new_steps=[])
