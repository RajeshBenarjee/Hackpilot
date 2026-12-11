"""Keep raw webhook bodies on local disk (live debugging; contains phone + transcript)."""

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class PayloadRecorder:
    """Writes each payload to ``<directory>/<epoch_ms>-<type>.json``. Never raises."""

    def __init__(self, directory: Path | None) -> None:
        self._directory = directory
        self._lock = threading.Lock()

    def record(self, payload: Any) -> None:
        if self._directory is None:
            return
        message = payload.get("message") if isinstance(payload, dict) else None
        kind = message.get("type") if isinstance(message, dict) else None
        safe_kind = "".join(c if c.isalnum() or c == "-" else "_" for c in str(kind))[:40]
        try:
            with self._lock:
                self._directory.mkdir(parents=True, exist_ok=True)
                path = self._directory / f"{time.time_ns() // 1_000_000}-{safe_kind}.json"
                path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), "utf-8")
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("Could not save webhook payload", extra={"error": str(exc)})
