"""Reports from individual agents about one turn in a host session."""

import re
from dataclasses import dataclass
from enum import Enum


class AgentRole(str, Enum):
    SCREENING = "screening"
    THERAPIST = "therapist"
    RECOMMENDER = "recommender"
    NOTES = "notes"


class AssessmentStatus(str, Enum):
    CLEAR = "clear"
    FLAGGED = "flagged"
    UNAVAILABLE = "unavailable"


_IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}")


@dataclass(frozen=True, slots=True)
class TurnScope:
    subject_id: str
    session_id: str
    turn: int

    def __post_init__(self) -> None:
        for field in ("subject_id", "session_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
                raise ValueError(f"{field} must be a structured identifier")
        if type(self.turn) is not int or self.turn < 1:
            raise ValueError("turn must be a positive integer")


@dataclass(frozen=True, slots=True)
class AgentReport:
    scope: TurnScope
    role: AgentRole
    status: AssessmentStatus

    def __post_init__(self) -> None:
        if not isinstance(self.scope, TurnScope):
            raise TypeError("scope must be a TurnScope")
        if not isinstance(self.role, AgentRole):
            raise TypeError("role must be an AgentRole")
        if not isinstance(self.status, AssessmentStatus):
            raise TypeError("status must be an AssessmentStatus")
