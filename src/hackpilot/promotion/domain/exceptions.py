"""Promotion domain errors."""


class PromotionDomainError(Exception):
    """Base class for promotion domain errors."""


class InvalidEventError(PromotionDomainError, ValueError):
    """Event details are inconsistent (e.g. deadline after the start)."""
