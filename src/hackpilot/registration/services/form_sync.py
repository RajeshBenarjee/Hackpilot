"""Use case: pull new Google Form answers on a timer, and remember how the last pull went."""

import contextlib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from hackpilot.core.ports import PortError, Scheduler
from hackpilot.registration.domain import RegistrationDomainError
from hackpilot.registration.services.ingestion import IngestResult

logger = logging.getLogger(__name__)

JOB_KEY = "registration-form-sync"


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class SyncStatus:
    """``at`` is when the last pull finished ("" before the first); ``error`` is ""
    when it worked."""

    interval_seconds: float
    at: str
    ok: bool
    new: int
    participants: int
    error: str


class FormSyncService:
    """Runs ``ingest`` every ``interval_seconds``. Failures (no Form linked yet, the
    Sheet unreachable, registration closed) are recorded and logged once per change,
    never raised, so the timer keeps going."""

    def __init__(
        self,
        ingest: Callable[[], IngestResult],
        interval_seconds: float,
        *,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._ingest = ingest
        self._interval = interval_seconds
        self._clock = clock
        self._stop = threading.Event()
        self._status = SyncStatus(interval_seconds, "", True, 0, 0, "")

    def status(self) -> SyncStatus:
        return self._status

    def pull(self) -> IngestResult:
        """Ingest now and record the outcome. Raises what ``ingest`` raises."""
        try:
            result = self._ingest()
        except (RegistrationDomainError, PortError) as exc:
            error = str(exc) or type(exc).__name__
            if error != self._status.error:
                logger.warning("Form sync failed", extra={"error": error})
            self._status = SyncStatus(self._interval, self._now(), False, 0, 0, error)
            raise
        if result.new or not self._status.ok:
            logger.info("Form synced", extra={"new_rows": result.new})
        self._status = SyncStatus(
            self._interval, self._now(), True, result.new, result.report.participants, ""
        )
        return result

    def run_once(self) -> SyncStatus:
        """Timer tick: like :meth:`pull`, but failures are only recorded."""
        with contextlib.suppress(RegistrationDomainError, PortError):
            self.pull()
        return self._status

    def _now(self) -> str:
        return self._clock().isoformat()

    def start(self, scheduler: Scheduler) -> None:
        """Pull now-ish and then every interval, until :meth:`stop`. No-op when 0."""
        if self._interval <= 0:
            return

        def tick(_key: str) -> None:
            if self._stop.is_set():
                return
            self.run_once()
            if not self._stop.is_set():
                scheduler.schedule_retry(JOB_KEY, self._interval, tick)

        scheduler.schedule_retry(JOB_KEY, 1.0, tick)

    def stop(self) -> None:
        self._stop.set()
