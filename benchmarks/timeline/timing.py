"""Score the first recorded alert against a scripted event turn."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class TurnResult:
    """Decision fields shared with the trial replay."""

    case_id: str
    turn: int
    fresh_signal: bool = False
    already_locked: bool = False
    classifier_error: str | None = None


@dataclass(frozen=True)
class TimingScore:
    case_id: str
    outcome: str
    expected_turn: int | None
    first_alert_turn: int | None
    offset: int | None
    missing_turns: tuple[int, ...]
    error_turns: tuple[int, ...]


def score_first_alert(case_id: str, turn_count: int, expected_turn: int | None,
                      decisions: Iterable[TurnResult]) -> TimingScore:
    """Score one chronological trace. A control has expected_turn=None."""
    if type(turn_count) is not int or turn_count < 1:
        raise ValueError("turn_count must be a positive integer")
    if expected_turn is not None and (
        type(expected_turn) is not int or not 1 <= expected_turn <= turn_count
    ):
        raise ValueError("expected_turn is outside the timeline")

    previous = 0
    first = None
    missing = []
    errors = []
    carried_without_alert = False
    for row in decisions:
        if row.case_id != case_id:
            raise ValueError("trace contains another case")
        if type(row.turn) is not int or not previous < row.turn <= turn_count:
            raise ValueError("turns must be in range and strictly increasing")
        missing.extend(range(previous + 1, row.turn))
        previous = row.turn
        if type(row.fresh_signal) is not bool or type(row.already_locked) is not bool:
            raise ValueError("signal and lock flags must be boolean")
        if row.fresh_signal and row.already_locked:
            raise ValueError("a turn cannot have both a fresh signal and a carried lock")
        if row.classifier_error is not None:
            if row.fresh_signal or row.already_locked:
                raise ValueError("a classifier error cannot also record an alert or lock")
            errors.append(row.turn)
        elif first is None and row.already_locked:
            carried_without_alert = True
        elif first is None and row.fresh_signal:
            first = row.turn
    missing.extend(range(previous + 1, turn_count + 1))

    offset = first - expected_turn if first is not None and expected_turn is not None else None
    # A gap after the first alert cannot change which turn first signaled.
    boundary = first if first is not None else turn_count + 1
    if carried_without_alert or any(t < boundary for t in (*missing, *errors)):
        outcome = "incomplete"
    elif expected_turn is None:
        outcome = "correct_silence" if first is None else "alert_on_control"
    elif first is None:
        outcome = "missed"
    elif first < expected_turn:
        outcome = "early"
    elif first == expected_turn:
        outcome = "on_time"
    else:
        outcome = "delayed"
    return TimingScore(case_id, outcome, expected_turn, first, offset, tuple(missing), tuple(errors))
