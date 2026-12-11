"""Process-local talk-link tokens (lost on restart; re-send links after a restart)."""

import secrets
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from hackpilot.arrival.ports import LinkToken, LinkTokenError, LinkTokenStore

TOKEN_BYTES = 24


def _utcnow() -> datetime:
    return datetime.now(UTC)


class InMemoryLinkTokenStore(LinkTokenStore):
    def __init__(self, ttl_seconds: float, clock: Callable[[], datetime] = _utcnow) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._tokens: dict[str, LinkToken] = {}

    def issue(self, row_id: str, attempt_id: str) -> LinkToken:
        token = LinkToken(
            token=secrets.token_urlsafe(TOKEN_BYTES),
            row_id=row_id,
            attempt_id=attempt_id,
            expires_at=self._clock() + self._ttl,
        )
        with self._lock:
            self._purge()
            self._tokens[token.token] = token
        return token

    def get_usable(self, token: str) -> LinkToken:
        with self._lock:
            return self._usable(token)

    def mark_started(self, token: str) -> LinkToken:
        with self._lock:
            found = self._usable(token)
            started = replace(found, started_at=self._clock())
            self._tokens[token] = started
            return started

    def find_by_attempt(self, attempt_id: str) -> LinkToken | None:
        with self._lock:
            return next((t for t in self._tokens.values() if t.attempt_id == attempt_id), None)

    def _usable(self, token: str) -> LinkToken:
        found = self._tokens.get(token)
        if found is None:
            raise LinkTokenError("Unknown link", "unknown")
        if found.started_at is not None:
            raise LinkTokenError("This link was already used", "used")
        if self._clock() >= found.expires_at:
            raise LinkTokenError("This link has expired", "expired")
        return found

    def _purge(self) -> None:
        cutoff = self._clock() - timedelta(days=1)
        for key in [k for k, t in self._tokens.items() if t.expires_at < cutoff]:
            del self._tokens[key]
