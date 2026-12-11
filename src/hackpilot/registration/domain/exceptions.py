class RegistrationDomainError(Exception):
    """Base class for registration domain errors."""


class InvalidRulesError(RegistrationDomainError):
    """Cleaning rules are inconsistent."""
