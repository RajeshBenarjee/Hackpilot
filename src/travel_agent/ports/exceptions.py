"""Port-level exceptions. Adapters translate vendor errors into these so that
services never depend on a vendor SDK's exception types."""


class PortError(Exception):
    """Base class for errors raised through any port."""


class RepositoryError(PortError):
    """The status store could not be read or written."""


class LeaderNotFoundError(RepositoryError):
    """No team leader exists with the requested row id."""


class CallProviderError(PortError):
    """An outbound call could not be placed."""


class NotifierError(PortError):
    """A notification could not be delivered."""


class SpeechError(PortError):
    """Speech-to-text or text-to-speech failed."""


class SchedulerError(PortError):
    """A job could not be scheduled."""


class LinkTokenError(PortError):
    """A talk link is unknown, expired or already used."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason  # "unknown" | "expired" | "used"
