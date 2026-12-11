"""Short-lived copies of whole tabs, so busy pages do not exceed Google's read quota.

Google Sheets allows about 60 reads a minute. Every portal page refreshes by reading
tabs, so the same tab is read many times a second when several pages are open. Each
tab's rows are kept for ``ttl`` seconds; any write through this process clears that
tab, so the app never acts on its own outdated data. Changes made elsewhere (a new
Form answer, someone editing the Sheet) show up within ``ttl`` seconds.
"""

import threading
import time
from collections.abc import Callable


class ReadCache:
    def __init__(self, ttl: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._values: dict[str, tuple[float, list[list[str]]]] = {}
        self._versions: dict[str, int] = {}

    def read(self, key: str, fetch: Callable[[], list[list[str]]]) -> list[list[str]]:
        """Cached rows of ``key``, or ``fetch()`` (kept unless a write happened meanwhile)."""
        if self._ttl <= 0:
            return fetch()
        with self._lock:
            hit = self._values.get(key)
            if hit is not None and self._clock() - hit[0] < self._ttl:
                return [list(row) for row in hit[1]]
            version = self._versions.get(key, 0)
        values = fetch()
        with self._lock:
            if self._versions.get(key, 0) == version:
                self._values[key] = (self._clock(), [list(row) for row in values])
        return values

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._values.pop(key, None)
            self._versions[key] = self._versions.get(key, 0) + 1
