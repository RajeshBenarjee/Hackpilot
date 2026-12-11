from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class LinkToken:
    """A personal talk link.

    ``token`` goes in the URL; ``attempt_id`` identifies the call attempt and is
    the only id the browser passes on to Vapi. Neither reveals the leader.
    A token allows one conversation: it is spent once the call has started.
    """

    token: str
    row_id: str
    attempt_id: str
    expires_at: datetime
    started_at: datetime | None = None


class LinkTokenStore(ABC):
    @abstractmethod
    def issue(self, row_id: str, attempt_id: str) -> LinkToken:
        """Create a new random, expiring token."""

    @abstractmethod
    def get_usable(self, token: str) -> LinkToken:
        """Return the token if it exists, has not expired and no call has started.

        Raises ``LinkTokenError`` otherwise. Does not consume it (safe for GETs).
        """

    @abstractmethod
    def mark_started(self, token: str) -> LinkToken:
        """Record that the conversation started; the token cannot start another."""

    @abstractmethod
    def find_by_attempt(self, attempt_id: str) -> LinkToken | None: ...
