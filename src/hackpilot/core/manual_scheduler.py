"""A scheduler on a virtual clock: jobs run only when ``advance`` is called.

Used by the lifecycle demo to replay days of an event (retries, scheduled posts,
48-hour reminders) in seconds, deterministically.
"""

import threading
from collections.abc import Callable
from typing import Any

from hackpilot.core.ports import Scheduler


class ManualScheduler(Scheduler):
    def __init__(self) -> None:
        self.now = 0.0
        self._seq = 0
        self._lock = threading.RLock()
        self.jobs: list[tuple[float, int, str, Callable[[str], Any]]] = []

    def schedule_retry(self, row_id: str, delay_seconds: float, job: Callable[[str], Any]) -> None:
        with self._lock:
            self._seq += 1
            self.jobs.append((self.now + max(delay_seconds, 0.0), self._seq, row_id, job))

    def advance(self, seconds: float) -> int:
        """Run every job due within ``seconds`` (jobs may schedule more). Returns jobs run."""
        ran = 0
        with self._lock:
            target = self.now + seconds
            while True:
                due = sorted((j for j in self.jobs if j[0] <= target), key=lambda j: (j[0], j[1]))
                if not due:
                    break
                job = due[0]
                self.jobs.remove(job)
                self.now = job[0]
                job[3](job[2])
                ran += 1
            self.now = target
        return ran

    def pending(self) -> int:
        return len(self.jobs)

    def shutdown(self) -> None:
        with self._lock:
            self.jobs.clear()
