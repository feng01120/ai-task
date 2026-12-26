"""Task state machine.

States:
    draft -> evidence_ready -> skills_selected -> executing -> review -> done
    any non-terminal state --(reason required)--> blocked
    blocked --(reason required)--> any non-terminal state (manual resume)
    review --(rework)--> executing

Illegal transitions are rejected with :class:`StateTransitionError`.
"""

from __future__ import annotations

from .errors import StateTransitionError

STATES = (
    "draft",
    "evidence_ready",
    "skills_selected",
    "executing",
    "review",
    "done",
    "blocked",
)

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("evidence_ready", "blocked"),
    "evidence_ready": ("skills_selected", "blocked"),
    "skills_selected": ("executing", "blocked"),
    "executing": ("review", "blocked"),
    "review": ("done", "executing", "blocked"),
    "blocked": ("draft", "evidence_ready", "skills_selected", "executing", "review"),
    "done": (),
}

TERMINAL_STATES = ("done",)


def can_transition(from_state: str, to_state: str) -> bool:
    return to_state in TRANSITIONS.get(from_state, ())


def allowed_next(from_state: str) -> tuple[str, ...]:
    return TRANSITIONS.get(from_state, ())


def assert_transition(from_state: str, to_state: str) -> None:
    if from_state not in STATES:
        raise StateTransitionError(f"unknown state: {from_state!r}")
    if to_state not in STATES:
        raise StateTransitionError(f"unknown state: {to_state!r}")
    if not can_transition(from_state, to_state):
        allowed = ", ".join(TRANSITIONS.get(from_state, ())) or "(none: terminal state)"
        raise StateTransitionError(
            f"illegal state transition {from_state} -> {to_state}; allowed from {from_state}: {allowed}"
        )