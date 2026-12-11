"""Use case: call leaders, react to results, retry and watch for lost reports."""

import logging
import threading
from dataclasses import dataclass, field

from hackpilot.arrival.domain import Action, CallOutcome, CallResult, Decision, TravelStatus
from hackpilot.arrival.ports import (
    CallProvider,
    CallProviderError,
    Scheduler,
    StatusRepository,
)
from hackpilot.arrival.services.result_handler import CallResultHandler
from hackpilot.arrival.services.status_events import publish_status_change
from hackpilot.core.events import EventPublisher, InMemoryEventBus

logger = logging.getLogger(__name__)

CALLABLE_STATUSES = frozenset({TravelStatus.PENDING, TravelStatus.NO_ANSWER})


@dataclass
class CampaignReport:
    started: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    skip_reasons: dict[str, str] = field(default_factory=dict)  # row_id -> why


class CallCampaignService:
    """Places calls and routes their results.

    * ``start()`` calls every PENDING leader.
    * ``handle_result()`` is fed by the webhook (or the fake provider); it
      applies the result and schedules a redial when the policy says RETRY.
    * A watchdog treats a call with no result after ``call_timeout_seconds``
      as FAILED, so a lost webhook can never leave a leader stuck in CALLING.
      If the call is known to be in progress (``mark_in_progress``) at that
      moment, the watchdog waits ``in_progress_grace_seconds`` once more.
    * A report for a superseded attempt is ignored unless it was answered:
      a leader who answers an earlier link after a reminder still counts.
    """

    def __init__(
        self,
        repository: StatusRepository,
        call_provider: CallProvider,
        handler: CallResultHandler,
        scheduler: Scheduler,
        retry_delay_seconds: float,
        call_timeout_seconds: float,
        in_progress_grace_seconds: float = 900,
        events: EventPublisher | None = None,
    ) -> None:
        self._repository = repository
        self._call_provider = call_provider
        self._handler = handler
        self._scheduler = scheduler
        self._retry_delay = retry_delay_seconds
        self._call_timeout = call_timeout_seconds
        self._lock = threading.RLock()
        self._active_calls: dict[str, str] = {}  # row_id -> call id in progress
        self._call_rows: dict[str, str] = {}  # call id -> row_id
        self._grace = in_progress_grace_seconds
        self._in_progress: set[str] = set()  # call ids known to have started
        self._deferred: set[str] = set()  # call ids whose watchdog already waited once
        self._events = events or InMemoryEventBus()

    def start(self) -> CampaignReport:
        report = CampaignReport()
        for leader in self._repository.get_pending():
            outcome, reason = self.try_call(leader.row_id)
            getattr(report, outcome).append(leader.row_id)
            if reason:
                report.skip_reasons[leader.row_id] = reason
        logger.info(
            "Campaign started",
            extra={
                "started": report.started,
                "failed": report.failed,
                "skipped": report.skipped,
            },
        )
        return report

    def call_leader(self, row_id: str) -> str:
        """Call one leader. Returns "started", "failed" or "skipped"."""
        return self.try_call(row_id)[0]

    def try_call(self, row_id: str) -> tuple[str, str]:
        """Like :meth:`call_leader`, plus the reason when the leader was skipped.

        A leader the provider cannot reach at all (e.g. not registered with the
        Telegram bot) is skipped *before* anything changes: status, attempts and
        events stay as they were, and nobody is escalated.
        """
        with self._lock:
            leader = self._repository.get(row_id)
            if leader.status not in CALLABLE_STATUSES:
                logger.info(
                    "Not calling leader", extra={"row_id": row_id, "status": leader.status.value}
                )
                return "skipped", f"status is {leader.status.value}"
            unreachable = self._call_provider.unreachable_reason(leader)
            if unreachable:
                logger.info("Leader not reachable", extra={"row_id": row_id, "reason": unreachable})
                return "skipped", unreachable
            calling = leader.start_call()
            self._repository.update(calling)
        publish_status_change(self._events, leader, calling)
        try:
            call_id = self._call_provider.place_call(calling)
        except CallProviderError as exc:
            logger.error("Could not place call", extra={"row_id": row_id, "error": str(exc)})
            self.handle_result(
                CallResult(
                    row_id=row_id,
                    outcome=CallOutcome.FAILED,
                    notes=f"Call could not be placed: {exc}",
                )
            )
            return "failed", ""
        with self._lock:
            self._active_calls[row_id] = call_id
            self._call_rows[call_id] = row_id
        self._scheduler.schedule_retry(
            row_id, self._call_timeout, lambda rid: self._check_lost_report(rid, call_id)
        )
        logger.info(
            "Call placed", extra={"row_id": row_id, "call_id": call_id, "attempt": calling.attempts}
        )
        return "started", ""

    def row_for_call(self, call_id: str) -> str | None:
        with self._lock:
            return self._call_rows.get(call_id)

    def mark_in_progress(self, call_id: str) -> bool:
        """The conversation for ``call_id`` has started (e.g. the web page said so)."""
        with self._lock:
            if call_id not in self._call_rows:
                return False
            self._in_progress.add(call_id)
            return True

    def handle_result(self, result: CallResult) -> Decision | None:
        with self._lock:
            active = self._active_calls.get(result.row_id)
            superseded = bool(result.call_id and active and active != result.call_id)
            if superseded and result.outcome is not CallOutcome.ANSWERED:
                logger.warning(
                    "Ignoring result for a superseded call",
                    extra={"row_id": result.row_id, "call_id": result.call_id},
                )
                return None
            decision = self._handler.handle(result)
            if decision is not None:
                self._active_calls.pop(result.row_id, None)
        if decision is not None and decision.action is Action.RETRY:
            self._scheduler.schedule_retry(result.row_id, self._retry_delay, self._redial)
        return decision

    def _redial(self, row_id: str) -> None:
        try:
            self.call_leader(row_id)
        except Exception:  # a background job must never die silently
            logger.exception("Redial failed", extra={"row_id": row_id})

    def _check_lost_report(self, row_id: str, call_id: str) -> None:
        with self._lock:
            if self._active_calls.get(row_id) != call_id:
                return
            if call_id in self._in_progress and call_id not in self._deferred:
                self._deferred.add(call_id)
                defer = True
            else:
                defer = False
        if defer:
            logger.info(
                "Call in progress at deadline; waiting longer",
                extra={"row_id": row_id, "call_id": call_id},
            )
            self._scheduler.schedule_retry(
                row_id, self._grace, lambda rid: self._check_lost_report(rid, call_id)
            )
            return
        logger.error(
            "No result received for call; treating as failed",
            extra={"row_id": row_id, "call_id": call_id},
        )
        try:
            self.handle_result(
                CallResult(
                    row_id=row_id,
                    outcome=CallOutcome.FAILED,
                    call_id=call_id,
                    notes="No end-of-call report received",
                )
            )
        except Exception:
            logger.exception("Lost-report check failed", extra={"row_id": row_id})
