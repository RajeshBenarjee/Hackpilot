"""Use case: apply one finished call's result."""

import logging
from dataclasses import replace

from hackpilot.arrival.domain import Action, CallResult, Decision, EscalationPolicy, TravelStatus
from hackpilot.arrival.ports import Notifier, NotifierError, StatusRepository
from hackpilot.arrival.services.messages import AlertComposer
from hackpilot.arrival.services.status_events import publish_status_change
from hackpilot.core.events import EventPublisher, InMemoryEventBus

logger = logging.getLogger(__name__)


class CallResultHandler:
    """Updates the leader's status from a call result and sends the right alerts.

    Returns the policy's decision, or ``None`` when the result is ignored
    because the leader is not currently being called (duplicate/stale report).
    Retries are not scheduled here; the caller acts on ``Action.RETRY``.
    """

    def __init__(
        self,
        repository: StatusRepository,
        notifier: Notifier,
        policy: EscalationPolicy,
        composer: AlertComposer | None = None,
        events: EventPublisher | None = None,
    ) -> None:
        self._repository = repository
        self._notifier = notifier
        self._policy = policy
        self._composer = composer or AlertComposer()
        self._events = events or InMemoryEventBus()

    def handle(self, result: CallResult) -> Decision | None:
        leader = self._repository.get(result.row_id)
        if leader.status is not TravelStatus.CALLING:
            logger.warning(
                "Ignoring call result: leader is not being called",
                extra={
                    "row_id": leader.row_id,
                    "status": leader.status.value,
                    "call_id": result.call_id,
                },
            )
            return None

        decision = self._policy.decide(result, leader.attempts)
        answered = not result.outcome.is_unanswered
        updated = replace(
            leader,
            status=decision.status,
            reached=result.reached if answered else leader.reached,
            eta=result.eta if answered else leader.eta,
            delay_minutes=result.delay_minutes if answered else leader.delay_minutes,
            notes=result.notes or decision.reason,
        )
        self._repository.update(updated)
        publish_status_change(self._events, leader, updated)
        logger.info(
            "Call result applied",
            extra={
                "row_id": leader.row_id,
                "outcome": result.outcome.value,
                "action": decision.action.value,
                "status": decision.status.value,
                "attempts": leader.attempts,
                "reason": decision.reason,
            },
        )

        if decision.action is Action.ALERT:
            self._send_coordinator(
                updated.coordinator, self._composer.coordinator_alert(updated, result, decision)
            )
        elif decision.action is Action.ESCALATE:
            self._send_organizer(self._composer.organizer_escalation(updated, result, decision))
            self._send_coordinator(
                updated.coordinator, self._composer.coordinator_alert(updated, result, decision)
            )
        return decision

    # Notification failures must not lose the status update that already happened.
    def _send_coordinator(self, coordinator: str, message: str) -> None:
        try:
            self._notifier.notify_coordinator(coordinator, message)
        except NotifierError as exc:
            logger.error(
                "Coordinator alert failed", extra={"coordinator": coordinator, "error": str(exc)}
            )

    def _send_organizer(self, message: str) -> None:
        try:
            self._notifier.notify_organizer(message)
        except NotifierError as exc:
            logger.error("Organizer escalation failed", extra={"error": str(exc)})
