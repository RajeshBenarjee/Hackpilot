import logging
import threading
from collections.abc import Callable

from hackpilot.core.ports import Scheduler, SchedulerError

logger = logging.getLogger(__name__)


class ThreadingScheduler(Scheduler):
    """Runs each job once on a daemon ``threading.Timer``. Jobs are not persisted."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._timers: set[threading.Timer] = set()
        self._closed = False

    def schedule_retry(
        self, row_id: str, delay_seconds: float, job: Callable[[str], object]
    ) -> None:
        if delay_seconds < 0:
            raise SchedulerError("delay_seconds must be >= 0")

        def fire() -> None:
            with self._lock:
                self._timers.discard(timer)
            try:
                job(row_id)
            except Exception:
                logger.exception("Scheduled job failed", extra={"row_id": row_id})

        timer = threading.Timer(delay_seconds, fire)
        timer.daemon = True
        with self._lock:
            if self._closed:
                raise SchedulerError("Scheduler is shut down")
            self._timers.add(timer)
        timer.start()

    @property
    def pending(self) -> int:
        with self._lock:
            return len(self._timers)

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
            timers, self._timers = self._timers, set()
        for timer in timers:
            timer.cancel()
