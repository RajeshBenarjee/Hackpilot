import sys
import threading
from typing import TextIO

from hackpilot.core.ports import Notifier, NotifierError


class ConsoleNotifier(Notifier):
    """Prints notifications. Used in fake mode.

    Characters the console cannot encode (e.g. emoji on a cp1252 Windows
    console) are replaced, and any write failure surfaces as ``NotifierError``
    like every other notifier.
    """

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream
        self._lock = threading.Lock()

    def notify_coordinator(self, coordinator: str, message: str) -> None:
        self._write(f"[COORDINATOR {coordinator}] {message}")

    def notify_organizer(self, message: str) -> None:
        self._write(f"[ORGANIZER] {message}")

    def _write(self, line: str) -> None:
        stream = self._stream or sys.stdout
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            safe = line.encode(encoding, errors="replace").decode(encoding)
            with self._lock:
                print(safe, file=stream, flush=True)
        except (OSError, ValueError) as exc:
            raise NotifierError(f"Console write failed: {type(exc).__name__}") from exc
