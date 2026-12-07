"""Apply one turn's agent assessment to subject lock storage."""

from dataclasses import dataclass
from datetime import datetime, timezone

from .agent_reports import AgentRole, AssessmentStatus
from .aggregation import TurnAssessment, TurnOutcome
from .storage import AtomicLockStorage, LockRecord


@dataclass(frozen=True, slots=True)
class AgentLockRecord(LockRecord):
    turn: int
    flagged_roles: frozenset[AgentRole]


@dataclass(frozen=True, slots=True)
class AgentLockResult:
    record: LockRecord | None
    newly_recorded: bool


def apply_agent_lock(assessment: TurnAssessment, storage: AtomicLockStorage) -> AgentLockResult:
    scope = assessment.scope
    if assessment.outcome is not TurnOutcome.STOP:
        return AgentLockResult(storage.get(scope.subject_id), False)

    candidate = AgentLockRecord(
        subject_id=scope.subject_id,
        session_id=scope.session_id,
        reason="agent stop recommendation",
        message_excerpt="",
        triggered_at=datetime.now(timezone.utc),
        turn=scope.turn,
        flagged_roles=assessment.roles_with(AssessmentStatus.FLAGGED),
    )
    record, inserted = storage.put_if_absent(candidate)
    return AgentLockResult(record, inserted)
