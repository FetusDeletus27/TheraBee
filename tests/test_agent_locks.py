from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

from therabee_safety import InMemoryLockStorage, JsonCallableClassifier, SafetyEngine, ScanRequest
from therabee_safety.agent_locks import AgentLockRecord, apply_agent_lock
from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope
from therabee_safety.aggregation import combine_reports


SCOPE = TurnScope("subject-1", "visit-1", 2)


def flag(scope=SCOPE, role=AgentRole.NOTES):
    return combine_reports(scope, [AgentReport(scope, role, AssessmentStatus.FLAGGED)])


def clear(scope):
    return combine_reports(scope, [AgentReport(scope, role, AssessmentStatus.CLEAR)
                                   for role in AgentRole])


def test_agent_lock_survives_replays_and_clear_turns_across_sessions():
    store = InMemoryLockStorage()
    first = apply_agent_lock(flag(), store)
    assert first.newly_recorded
    assert isinstance(first.record, AgentLockRecord)
    assert first.record.message_excerpt == ""
    assert first.record.flagged_roles == {AgentRole.NOTES}
    assert (first.record.session_id, first.record.turn) == ("visit-1", 2)

    later = replace(SCOPE, session_id="visit-2", turn=1)
    for assessment in (flag(), flag(later, AgentRole.SCREENING), clear(later)):
        carried = apply_agent_lock(assessment, store)
        assert not carried.newly_recorded
        assert carried.record is first.record
    engine = SafetyEngine(store)
    decision = engine.evaluate(ScanRequest(SCOPE.subject_id, later.session_id, "Checking in."))
    assert decision.already_locked and decision.reason == first.record.reason

    other = replace(later, subject_id="subject-2")
    assert apply_agent_lock(clear(other), store).record is None
    assert apply_agent_lock(combine_reports(other, []), store).record is None
    assert store.get(other.subject_id) is None


def test_agent_flag_preserves_a_lock_from_the_engine():
    store = InMemoryLockStorage()
    engine = SafetyEngine(store)
    engine.evaluate(ScanRequest(SCOPE.subject_id, "earlier-session", "I want to die"))
    original = store.get(SCOPE.subject_id)
    assert original is not None
    carried = apply_agent_lock(flag(), store)
    assert not carried.newly_recorded
    assert carried.record is original
    assert store.get(SCOPE.subject_id) is original


def test_concurrent_agent_flags_record_one_origin():
    store = InMemoryLockStorage()
    ready = Barrier(2)

    def submit(role):
        assessment = flag(role=role)
        ready.wait(timeout=5)
        return apply_agent_lock(assessment, store)

    roles = [AgentRole.NOTES, AgentRole.THERAPIST]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, roles))
    assert sum(result.newly_recorded for result in results) == 1
    record = store.get(SCOPE.subject_id)
    assert isinstance(record, AgentLockRecord)
    assert all(result.record is record for result in results)
    assert record.flagged_roles == {role for role, result in zip(roles, results)
                                    if result.newly_recorded}


def test_agent_stop_during_classification_preserves_the_agent_record():
    store = InMemoryLockStorage()

    def classify(prompt):
        assert apply_agent_lock(flag(), store).newly_recorded
        return '{"crisis": true, "reason": "scripted provider result"}'

    engine = SafetyEngine(store, JsonCallableClassifier(classify))
    decision = engine.evaluate(ScanRequest(SCOPE.subject_id, "visit-2", "Please help me with this update."))
    assert decision.classifier_attempted and decision.already_locked
    record = store.get(SCOPE.subject_id)
    assert isinstance(record, AgentLockRecord)
    assert record.reason == decision.reason == "agent stop recommendation"
    assert record.session_id == SCOPE.session_id and record.message_excerpt == ""
