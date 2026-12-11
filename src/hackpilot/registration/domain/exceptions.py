class RegistrationDomainError(Exception):
    """Base class for registration domain errors."""


class InvalidRulesError(RegistrationDomainError):
    """Cleaning rules are inconsistent."""


class RegistrationClosedError(RegistrationDomainError):
    """Raw registrations were purged after the event; nothing more can be ingested."""


class FormNotLinkedError(RegistrationDomainError):
    """The Google Form response tab does not exist (no Form linked to the Sheet yet)."""
