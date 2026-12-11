"""Domain-layer exceptions. Pure: no I/O, no third-party imports."""


class DomainError(Exception):
    """Base class for every error raised by the domain layer."""


class InvalidEntityError(DomainError):
    """An entity was constructed with values that break its invariants."""


class InvalidPolicyError(DomainError):
    """An escalation policy was configured with invalid parameters."""


class InvalidPhoneError(DomainError):
    """A phone number could not be normalised."""
