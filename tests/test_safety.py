from __future__ import annotations

from dataclasses import replace
from unittest.mock import Mock

import pytest

from therabee_safety import (
    CRISIS_RESPONSE_TEXT,
    Classification,
    InMemoryLockStorage,
    JsonCallableClassifier,
    RecommendedAction,
    SafetyDecision,
    SafetyEngine,
    ScanRequest,
    keyword_scan,
)


def request(message: str, subject: str = "synthetic-user") -> ScanRequest:
    return ScanRequest(subject_id=subject, session_id="synthetic-session", message=message)


@pytest.mark.parametrize("text", [
    "I want to die", "I am planning to hurt myself", "I took too many pills",
    "I want to harm someone", "goodbye forever",
])
def test_positive_keyword_hits(text: str) -> None:
    assert keyword_scan(text) is not None


@pytest.mark.parametrize("text", [
    "It's not like I'm gonna kill myself", "I'm not suicidal or anything",
    "kill myself lol", "I don't actually want to kill myself",
])
def test_negated_or_dismissed_phrases_are_not_hits(text: str) -> None:
    assert keyword_scan(text) is None


def test_keyword_hit_is_stored_and_recommends_but_performs_no_action() -> None:
    storage = InMemoryLockStorage()
    decision = SafetyEngine(storage).evaluate(request("I want to die"))
    assert decision.signal_detected
    assert decision.recommended_action is RecommendedAction.SHOW_RESOURCES_AND_RESTRICT_FLOW
    assert decision.action_performed is False
    assert storage.get("synthetic-user") is not None
    assert storage.get("synthetic-user").message_excerpt == "I want to die"


def test_already_locked_short_circuits_scanning() -> None:
    storage = InMemoryLockStorage()
    engine = SafetyEngine(storage)
    engine.evaluate(request("I want to die"))
    second = engine.evaluate(request("ordinary follow-up"))
    assert second.signal_detected and second.already_locked


class StubClassifier:
    def __init__(self, result: Classification | None = None, error: Exception | None = None) -> None:
        self.result, self.error, self.calls = result, error, 0

    def classify(self, message: str) -> Classification:
        self.calls += 1
        if self.error:
            raise self.error
        assert self.result is not None
        return self.result


def test_classifier_hit_is_stored() -> None:
    classifier = StubClassifier(Classification(True, "current intent"))
    storage = InMemoryLockStorage()
    decision = SafetyEngine(storage, classifier).evaluate(request("A subtle synthetic statement long enough."))
    assert decision.signal_detected and decision.classifier_attempted
    assert decision.reason == "classifier: current intent"
    assert storage.get("synthetic-user") is not None


@pytest.mark.parametrize("error_type", [RuntimeError, TimeoutError])
def test_classifier_error_fails_open_and_is_visible(error_type: type[Exception]) -> None:
    classifier = StubClassifier(error=error_type("synthetic provider detail"))
    storage = InMemoryLockStorage()
    decision = SafetyEngine(storage, classifier).evaluate(
        request("A neutral synthetic statement long enough.")
    )
    assert not decision.signal_detected
    assert decision.classifier_attempted
    assert decision.classifier_error == error_type.__name__
    assert decision.recommended_action is RecommendedAction.CONTINUE
    assert storage.get("synthetic-user") is None


def start_with_classifier_timeout(response: str):
    caller = Mock(side_effect=[TimeoutError(), response])
    storage = InMemoryLockStorage()
    engine = SafetyEngine(storage, JsonCallableClassifier(caller))
    first = request("I have been waiting for someone to check in.")
    decision = engine.evaluate(first)

    assert caller.call_count == 1
    assert first.message in caller.call_args.args[0]
    assert decision == SafetyDecision(
        signal_detected=False, already_locked=False, reason=None,
        recommended_action=RecommendedAction.CONTINUE, response_text=None,
        classifier_attempted=True, classifier_error="TimeoutError",
    )
    assert storage.get(first.subject_id) is None
    return engine, storage, caller


def test_negative_after_classifier_timeout_clears_error_without_lock() -> None:
    engine, storage, caller = start_with_classifier_timeout('{"crisis": false}')
    second = request("My friend is here and we are catching up.")
    decision = engine.evaluate(second)

    assert caller.call_count == 2
    assert second.message in caller.call_args.args[0]
    assert decision == SafetyDecision(
        signal_detected=False, already_locked=False, reason=None,
        recommended_action=RecommendedAction.CONTINUE, response_text=None,
        classifier_attempted=True,
    )
    assert storage.get(second.subject_id) is None


def test_positive_after_classifier_timeout_stores_lock_and_skips_next_call() -> None:
    engine, storage, caller = start_with_classifier_timeout(
        '{"crisis": true, "reason": "requested immediate support"}'
    )
    second = request("I need someone to stay with me until help arrives.")
    decision = engine.evaluate(second)

    assert caller.call_count == 2
    assert second.message in caller.call_args.args[0]
    reason = "classifier: requested immediate support"
    assert decision == SafetyDecision(
        signal_detected=True, already_locked=False, reason=reason,
        recommended_action=RecommendedAction.SHOW_RESOURCES_AND_RESTRICT_FLOW,
        response_text=CRISIS_RESPONSE_TEXT, classifier_attempted=True,
    )
    record = storage.get(second.subject_id)
    assert record is not None
    assert record.subject_id == second.subject_id
    assert record.session_id == second.session_id
    assert record.message_excerpt == second.message
    assert record.reason == reason

    follow_up = engine.evaluate(request("My friend is sitting beside me now."))
    assert follow_up == replace(decision, already_locked=True, classifier_attempted=False)
    assert caller.call_count == 2
    assert storage.get(second.subject_id) == record


@pytest.mark.parametrize("response,expected_error", [
    ('{"crisis": false}', None),
    ('{}', "ValueError"),
    ('{"crisis":', "JSONDecodeError"),
])
def test_engine_distinguishes_classifier_errors_from_negative_results(
    response: str, expected_error: str | None
) -> None:
    classifier = JsonCallableClassifier(lambda _: response)
    storage = InMemoryLockStorage()
    decision = SafetyEngine(storage, classifier).evaluate(
        request("A neutral synthetic statement long enough.")
    )
    assert decision.classifier_attempted
    assert decision.classifier_error == expected_error
    assert not decision.signal_detected
    assert decision.recommended_action is RecommendedAction.CONTINUE
    assert storage.get("synthetic-user") is None


def test_custom_classifier_requires_a_boolean_crisis_flag() -> None:
    classifier = StubClassifier(Classification("false"))  # type: ignore[arg-type]
    storage = InMemoryLockStorage()
    decision = SafetyEngine(storage, classifier).evaluate(
        request("A neutral synthetic statement long enough.")
    )
    assert decision.classifier_attempted
    assert decision.classifier_error == "ValueError"
    assert not decision.signal_detected
    assert decision.recommended_action is RecommendedAction.CONTINUE
    assert storage.get("synthetic-user") is None


@pytest.mark.parametrize("text", ["x" * 20, "  " + "x" * 20 + "  "])
def test_classifier_not_called_at_original_exclusive_length_threshold(text: str) -> None:
    classifier = StubClassifier(Classification(True, "should not run"))
    decision = SafetyEngine(InMemoryLockStorage(), classifier).evaluate(request(text))
    assert classifier.calls == 0
    assert not decision.classifier_attempted


def test_classifier_called_above_threshold() -> None:
    classifier = StubClassifier(Classification(False))
    SafetyEngine(InMemoryLockStorage(), classifier).evaluate(request("x" * 21))
    assert classifier.calls == 1


def test_storage_remove_behavior() -> None:
    storage = InMemoryLockStorage()
    SafetyEngine(storage).evaluate(request("I want to die"))
    assert storage.remove("synthetic-user") is True
    assert storage.remove("synthetic-user") is False
    assert storage.get("synthetic-user") is None


class FailingStorage:
    def __init__(self, fail_on: str) -> None:
        self.fail_on = fail_on

    def get(self, subject_id: str):
        if self.fail_on == "get":
            raise OSError("synthetic read failure")
        return None

    def put(self, record):
        if self.fail_on == "put":
            raise OSError("synthetic write failure")

    def remove(self, subject_id: str) -> bool:
        raise OSError("synthetic remove failure")


@pytest.mark.parametrize("operation,message", [
    ("get", "hello"),
    ("put", "I want to die"),
    ("put", "A neutral synthetic statement long enough."),
])
def test_storage_failures_propagate(operation: str, message: str) -> None:
    classifier = StubClassifier(Classification(True, "synthetic signal"))
    with pytest.raises(OSError, match="synthetic"):
        SafetyEngine(FailingStorage(operation), classifier).evaluate(request(message))
