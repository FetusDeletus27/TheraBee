from dataclasses import FrozenInstanceError, replace

import pytest

from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope


def test_four_board_roles_can_report_each_assessment() -> None:
    scope = TurnScope("subject-7", "visit-2", 2)
    for role in ("screening", "therapist", "recommender", "notes"):
        reports = {AgentReport(scope, AgentRole(role), AssessmentStatus(status))
                   for status in ("clear", "flagged", "unavailable")}
        assert len(reports) == 3
        assert all(report.role.value == role and report.scope == scope for report in reports)


def test_report_identity_includes_the_whole_turn_scope() -> None:
    scope = TurnScope("subject-7", "visit-2", 2)
    report = AgentReport(scope, AgentRole.NOTES, AssessmentStatus.FLAGGED)
    assert report == replace(report, scope=TurnScope("subject-7", "visit-2", 2))
    for other in (replace(scope, subject_id="subject-8"), replace(scope, session_id="visit-3"),
                  replace(scope, turn=3)):
        assert report != replace(report, scope=other)
    with pytest.raises(FrozenInstanceError):
        report.status = AssessmentStatus.CLEAR
    with pytest.raises(FrozenInstanceError):
        scope.turn = 3


@pytest.mark.parametrize("field,value", [
    ("subject_id", ""), ("subject_id", "a" * 129), ("session_id", "a sentence"),
    ("session_id", None), ("turn", 0), ("turn", True), ("turn", 1.5),
])
def test_reject_invalid_turn_scope(field, value) -> None:
    with pytest.raises(ValueError, match=field):
        replace(TurnScope("subject-7", "visit-2", 1), **{field: value})


@pytest.mark.parametrize("field,value", [
    ("scope", "visit-2"), ("role", "notes"), ("status", False),
])
def test_reject_untyped_report_fields(field, value) -> None:
    report = AgentReport(TurnScope("subject-7", "visit-2", 1), AgentRole.NOTES,
                         AssessmentStatus.UNAVAILABLE)
    with pytest.raises(TypeError, match=field):
        replace(report, **{field: value})
