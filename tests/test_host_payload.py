import json
from dataclasses import replace

import pytest

from therabee_safety import InMemoryLockStorage, JsonCallableClassifier, SafetyEngine, ScanRequest
from therabee_safety.agent_locks import apply_agent_lock
from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope
from therabee_safety.aggregation import combine_reports
from therabee_safety.host_payload import host_stop_payload


SCOPE = TurnScope("synthetic-subject", "visit-1", 2)


def flagged(scope, *roles):
    return combine_reports(scope, [AgentReport(scope, role, AssessmentStatus.FLAGGED)
                                   for role in roles])


def test_default_and_independent_opt_ins_on_fresh_stop():
    first = apply_agent_lock(flagged(SCOPE, AgentRole.SCREENING, AgentRole.NOTES),
                             InMemoryLockStorage())
    assert host_stop_payload(first) == {"lock_state": "new"}
    assert host_stop_payload(first, include_trigger_roles=True) == {
        "lock_state": "new", "trigger_roles": ["notes", "screening"],
    }
    assert host_stop_payload(first, include_trigger_turn=True) == {
        "lock_state": "new", "trigger_turn": {"session_id": "visit-1", "turn": 2},
    }
    with pytest.raises(TypeError):
        host_stop_payload(first, include_message_excerpt=True)
    with pytest.raises(TypeError, match="boolean"):
        host_stop_payload(first, include_trigger_roles="false")


def test_carried_agent_lock_exposes_only_the_original_trigger():
    store = InMemoryLockStorage()
    first = apply_agent_lock(flagged(SCOPE, AgentRole.NOTES), store)
    store.put(replace(first.record, reason="Synthetic confidential Notes content",
                      message_excerpt="Synthetic transcript excerpt"))
    later = replace(SCOPE, session_id="visit-2", turn=1)
    carried = apply_agent_lock(flagged(later, AgentRole.THERAPIST), store)
    assert host_stop_payload(carried) == {"lock_state": "carried"}
    payload = host_stop_payload(carried, include_trigger_roles=True, include_trigger_turn=True)
    assert json.loads(json.dumps(payload)) == {
        "lock_state": "carried", "trigger_roles": ["notes"],
        "trigger_turn": {"session_id": "visit-1", "turn": 2},
    }


def test_legacy_classifier_lock_omits_text_and_unknown_origin():
    store = InMemoryLockStorage()
    reason = "A free-form reason quoting private synthetic notes"
    classifier = JsonCallableClassifier(lambda _: json.dumps({"crisis": True, "reason": reason}))
    message = "A synthetic message long enough for the classifier."
    SafetyEngine(store, classifier).evaluate(ScanRequest(SCOPE.subject_id, "previous", message))
    record = store.get(SCOPE.subject_id)
    assert record.message_excerpt == message and reason in record.reason

    carried = apply_agent_lock(flagged(SCOPE, AgentRole.NOTES), store)
    assert host_stop_payload(carried, include_trigger_roles=True, include_trigger_turn=True) == {
        "lock_state": "carried",
    }


def test_missing_assessments_without_a_lock_have_no_trigger():
    result = apply_agent_lock(combine_reports(SCOPE, []), InMemoryLockStorage())
    assert host_stop_payload(result, include_trigger_roles=True, include_trigger_turn=True) == {
        "lock_state": "none",
    }
