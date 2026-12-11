"""Port-level exceptions. Adapters translate vendor errors into these so that
services never depend on a vendor SDK's exception types.

Feature-specific port errors (e.g. ``LeaderNotFoundError``) live in each
feature's own ``ports.exceptions`` module and subclass these.
"""


class PortError(Exception):
    """Base class for errors raised through any port."""


class RepositoryError(PortError):
    """The status store could not be read or written."""


class NotifierError(PortError):
    """A notification could not be delivered."""


class SchedulerError(PortError):
    """A job could not be scheduled."""


class LLMError(PortError):
    """The language model could not produce a completion."""
