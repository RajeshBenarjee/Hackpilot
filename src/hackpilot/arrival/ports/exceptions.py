"""Arrival-specific port exceptions; the shared base classes come from core."""

from hackpilot.core.ports.exceptions import NotifierError as NotifierError
from hackpilot.core.ports.exceptions import PortError as PortError
from hackpilot.core.ports.exceptions import RepositoryError as RepositoryError
from hackpilot.core.ports.exceptions import SchedulerError as SchedulerError


class LeaderNotFoundError(RepositoryError):
    """No team leader exists with the requested row id."""


class CallProviderError(PortError):
    """An outbound call could not be placed."""


class SpeechError(PortError):
    """Speech-to-text or text-to-speech failed."""


class LinkTokenError(PortError):
    """A talk link is unknown, expired or already used."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason  # "unknown" | "expired" | "used"
