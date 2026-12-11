import sys
import threading
from typing import Any, TextIO


class ConsoleTelegramBot:
    """Fake-mode stand-in for the Bot API: prints outgoing messages, receives nothing."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream
        self._lock = threading.Lock()

    def send_message(
        self, chat_id: str, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None:
        buttons = [
            f"[{b.get('text')}] {b.get('url', '')}".strip()
            for row in (reply_markup or {}).get("inline_keyboard", [])
            for b in row
        ]
        line = f"[TELEGRAM to {chat_id}] {text}" + "".join(f"\n  {b}" for b in buttons)
        stream = self._stream or sys.stdout
        encoding = getattr(stream, "encoding", None) or "utf-8"
        with self._lock:
            print(line.encode(encoding, "replace").decode(encoding), file=stream, flush=True)

    def get_updates(self, offset: int | None, timeout_seconds: int) -> list[dict[str, Any]]:
        return []
