from dataclasses import replace
from itertools import permutations

import pytest

from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope
from therabee_safety.aggregation import TurnOutcome, combine_reports


SCOPE = TurnScope("subject-1", "session-1", 2)


@pytest.mark.parametrize("role", list(AgentRole))
def test_single_flag_recommends_stop(role):
    flag = AgentReport(SCOPE, role, AssessmentStatus.FLAGGED)
    result = combine_reports(SCOPE, [flag])
    assert result.scope == SCOPE
    assert result.outcome is TurnOutcome.STOP
    assert result.roles_with(AssessmentStatus.FLAGGED) == {role}
    assert result.missing_roles == set(AgentRole) - {role}


def test_notes_flag_survives_disagreement_and_reordering():
    notes = AgentReport(SCOPE, AgentRole.NOTES, AssessmentStatus.FLAGGED)
    screening = AgentReport(SCOPE, AgentRole.SCREENING, AssessmentStatus.CLEAR)
    therapist = AgentReport(SCOPE, AgentRole.THERAPIST, AssessmentStatus.UNAVAILABLE)
    conflicting = replace(notes, status=AssessmentStatus.CLEAR)
    reports = [notes, screening, therapist, conflicting]
    expected = combine_reports(SCOPE, reports)
    assert expected.outcome is TurnOutcome.STOP
    assert expected.reports == frozenset(reports)
    assert expected.roles_with(AssessmentStatus.FLAGGED) == {AgentRole.NOTES}
    assert expected.roles_with(AssessmentStatus.UNAVAILABLE) == {AgentRole.THERAPIST}
    assert expected.missing_roles == {AgentRole.RECOMMENDER}
    for order in permutations(reports):
        assert combine_reports(SCOPE, (*order, notes)) == expected


def test_clear_requires_complete_assessment_coverage():
    reports = [AgentReport(SCOPE, role, AssessmentStatus.CLEAR) for role in AgentRole]
    empty = combine_reports(SCOPE, [])
    assert empty.missing_roles == set(AgentRole)
    assert empty.outcome is TurnOutcome.INCOMPLETE
    assert combine_reports(SCOPE, reports[:-1]).outcome is TurnOutcome.INCOMPLETE
    assert combine_reports(SCOPE, iter(reports)).outcome is TurnOutcome.CLEAR

    unavailable = replace(reports[0], status=AssessmentStatus.UNAVAILABLE)
    for batch in ([unavailable, *reports[1:]], [*reports, unavailable]):
        result = combine_reports(SCOPE, batch)
        assert not result.missing_roles
        assert result.roles_with(AssessmentStatus.UNAVAILABLE) == {unavailable.role}
        assert result.outcome is TurnOutcome.INCOMPLETE


@pytest.mark.parametrize("other", [
    replace(SCOPE, subject_id="subject-2"),
    replace(SCOPE, session_id="session-2"),
    replace(SCOPE, turn=3),
])
def test_reject_mixed_scope_even_after_a_flag(other):
    flag = AgentReport(SCOPE, AgentRole.NOTES, AssessmentStatus.FLAGGED)
    with pytest.raises(ValueError, match="scope"):
        combine_reports(SCOPE, [flag, replace(flag, scope=other)])
