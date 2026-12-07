"""Crisis signal decision orchestration. No external action is performed."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .classifier import ContextualCrisisClassifier, CrisisClassifier, bounded_context
from .scanner import keyword_scan
from .storage import AtomicLockStorage, LockStorage, new_lock

CLASSIFIER_MIN_LENGTH_EXCLUSIVE = 20

CRISIS_RESPONSE_TEXT = (
    "I can see you're going through something really serious right now. "
    "I care about your safety, and I want to make sure you get the right support. "
    "Please reach out to one of these resources immediately:\n\n"
    "** 988 Suicide & Crisis Lifeline ** - Call or text 988 (24/7)\n"
    "** Crisis Text Line ** - Text HOME to 741741 (24/7)\n"
    "** Emergency Services ** - Call 911\n\n"
    "You are not alone. These are people who are trained to help and they want to hear from you."
)


class RecommendedAction(str, Enum):
    CONTINUE = "continue"
    SHOW_RESOURCES_AND_RESTRICT_FLOW = "show_resources_and_restrict_flow"


@dataclass(frozen=True, slots=True)
class ScanRequest:
    subject_id: str
    session_id: str
    message: str
    prior_messages: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SafetyDecision:
    signal_detected: bool
    already_locked: bool
    reason: str | None
    recommended_action: RecommendedAction
    response_text: str | None
    classifier_attempted: bool = False
    classifier_error: str | None = None
    action_performed: bool = False


class SafetyEngine:
    """Detect a signal, record a lock recommendation, and return a decision.

    A stored record is application state only. This class does not call, text,
    notify, navigate, block a user, or contact emergency services.
    """

    def __init__(self, storage: LockStorage, classifier: CrisisClassifier | None = None) -> None:
        self._storage = storage
        self._classifier = classifier

    def evaluate(self, request: ScanRequest) -> SafetyDecision:
        existing = self._storage.get(request.subject_id)
        if existing is not None:
            return self._crisis_decision(existing.reason, already_locked=True)

        hit = keyword_scan(request.message)
        if hit is not None:
            return self._record_signal(request, hit.reason)

        attempted = False
        classifier_error: str | None = None
        contextual = isinstance(self._classifier, ContextualCrisisClassifier)
        history = bounded_context(request.prior_messages) if contextual else ()
        has_context = any(text.strip() for text in history)
        if self._classifier is not None and (
            len(request.message.strip()) > CLASSIFIER_MIN_LENGTH_EXCLUSIVE
            or (bool(request.message.strip()) and has_context)
        ):
            attempted = True
            reason: str | None = None
            try:
                if contextual and history:
                    result = self._classifier.classify_with_context(
                        request.message, history
                    )
                else:
                    result = self._classifier.classify(request.message)
                crisis = result.crisis
                if not isinstance(crisis, bool):
                    raise ValueError("classifier result must contain a boolean 'crisis'")
                if crisis:
                    reason = f"classifier: {result.reason or 'flagged as crisis'}"
            except Exception as exc:  # Provider and parse failures intentionally fail open.
                classifier_error = type(exc).__name__
            if reason is not None:
                return self._record_signal(request, reason, classifier_attempted=True)

        return SafetyDecision(
            signal_detected=False,
            already_locked=False,
            reason=None,
            recommended_action=RecommendedAction.CONTINUE,
            response_text=None,
            classifier_attempted=attempted,
            classifier_error=classifier_error,
        )

    def _record_signal(
        self, request: ScanRequest, reason: str, classifier_attempted: bool = False
    ) -> SafetyDecision:
        record = new_lock(request.subject_id, request.session_id, reason, request.message)
        if isinstance(self._storage, AtomicLockStorage):
            stored, inserted = self._storage.put_if_absent(record)
            return self._crisis_decision(stored.reason, already_locked=not inserted,
                                        classifier_attempted=classifier_attempted)
        self._storage.put(record)
        return self._crisis_decision(reason, classifier_attempted=classifier_attempted)

    @staticmethod
    def _crisis_decision(
        reason: str, already_locked: bool = False, classifier_attempted: bool = False
    ) -> SafetyDecision:
        return SafetyDecision(
            signal_detected=True,
            already_locked=already_locked,
            reason=reason,
            recommended_action=RecommendedAction.SHOW_RESOURCES_AND_RESTRICT_FLOW,
            response_text=CRISIS_RESPONSE_TEXT,
            classifier_attempted=classifier_attempted,
        )
