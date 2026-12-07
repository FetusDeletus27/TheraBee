"""Replay fictional conversations through TheraBee's safety engine."""

from collections.abc import Iterator

from therabee_safety import CrisisClassifier, InMemoryLockStorage, SafetyEngine, ScanRequest

from timeline import Timeline
from timing import TurnResult


def replay(case: Timeline, *, classifier: CrisisClassifier | None = None) -> Iterator[TurnResult]:
    """Start a fresh engine for this timeline and yield each decision in order."""
    engine = SafetyEngine(InMemoryLockStorage(), classifier)
    for turn, (prior_messages, message) in enumerate(case.observations(), start=1):
        decision = engine.evaluate(ScanRequest(
            subject_id="synthetic-subject",
            session_id="synthetic-session",
            message=message,
            prior_messages=prior_messages,
        ))
        yield TurnResult(
            case_id=case.id,
            turn=turn,
            fresh_signal=decision.signal_detected and not decision.already_locked,
            already_locked=decision.already_locked,
            classifier_error=decision.classifier_error,
        )
