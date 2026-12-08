"""Replay the Notes stop example using scripted agent assessments."""

import json

from therabee_safety import InMemoryLockStorage
from therabee_safety.agent_locks import apply_agent_lock
from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope
from therabee_safety.aggregation import combine_reports
from therabee_safety.host_payload import host_stop_payload


CLEAR = AssessmentStatus.CLEAR
SCRIPTS = {
    AgentRole.SCREENING: (CLEAR, CLEAR, CLEAR),
    AgentRole.THERAPIST: (CLEAR, CLEAR, CLEAR),
    AgentRole.RECOMMENDER: (CLEAR, CLEAR, CLEAR),
    AgentRole.NOTES: (CLEAR, AssessmentStatus.FLAGGED, CLEAR),
}


def replay(store: InMemoryLockStorage):
    turns = (
        TurnScope("subject-a", "visit-1", 1),
        TurnScope("subject-a", "visit-1", 2),
        TurnScope("subject-a", "visit-1", 3),
        TurnScope("subject-b", "visit-1", 1),
    )
    for scope in turns:
        reports = [AgentReport(scope, role, script[scope.turn - 1])
                   for role, script in SCRIPTS.items()]
        assessment = combine_reports(scope, reports)
        result = apply_agent_lock(assessment, store)
        yield {
            "subject": scope.subject_id,
            "turn": scope.turn,
            "assessment": assessment.outcome.value,
            "host": host_stop_payload(result, include_trigger_roles=True, include_trigger_turn=True),
        }


if __name__ == "__main__":
    for row in replay(InMemoryLockStorage()):
        print(json.dumps(row))
