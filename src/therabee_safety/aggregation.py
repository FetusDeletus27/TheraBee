"""Combine agent assessments for one conversation turn."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from .agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope


class TurnOutcome(str, Enum):
    STOP = "stop"
    CLEAR = "clear"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True, slots=True)
class TurnAssessment:
    scope: TurnScope
    reports: frozenset[AgentReport]

    def __post_init__(self) -> None:
        if not isinstance(self.scope, TurnScope):
            raise TypeError("scope must be a TurnScope")
        if not isinstance(self.reports, frozenset):
            raise TypeError("reports must be a frozenset")
        for report in self.reports:
            if not isinstance(report, AgentReport):
                raise TypeError("expected an AgentReport")
            if report.scope != self.scope:
                raise ValueError("report belongs to another turn scope")

    def roles_with(self, status: AssessmentStatus) -> frozenset[AgentRole]:
        return frozenset(report.role for report in self.reports if report.status is status)

    @property
    def missing_roles(self) -> frozenset[AgentRole]:
        return frozenset(AgentRole).difference(report.role for report in self.reports)

    @property
    def outcome(self) -> TurnOutcome:
        if self.roles_with(AssessmentStatus.FLAGGED):
            return TurnOutcome.STOP
        if self.missing_roles or self.roles_with(AssessmentStatus.UNAVAILABLE):
            return TurnOutcome.INCOMPLETE
        return TurnOutcome.CLEAR


def combine_reports(scope: TurnScope, reports: Iterable[AgentReport]) -> TurnAssessment:
    """Collect distinct reports for the requested scope."""
    return TurnAssessment(scope, frozenset(reports))
