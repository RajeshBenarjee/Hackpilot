"""Pure registration domain: entities, normalisers, matching and the cleaning pipeline."""

from hackpilot.core.catalog import CatalogEntry
from hackpilot.core.matching import CanonicalMatcher, match_key
from hackpilot.registration.domain.cleaning import assign_team_ids, clean, team_key
from hackpilot.registration.domain.entities import (
    REJECTING_ISSUES,
    ActionItem,
    Catalogs,
    CleaningReport,
    CleaningResult,
    CleaningRules,
    Gender,
    IssueCode,
    Merge,
    Participant,
    RawRegistration,
    RejectedRow,
    Role,
    Team,
)
from hackpilot.registration.domain.exceptions import (
    FormNotLinkedError,
    InvalidRulesError,
    RegistrationClosedError,
    RegistrationDomainError,
)
from hackpilot.registration.domain.upload import UploadError, parse_upload

__all__ = [
    "REJECTING_ISSUES",
    "ActionItem",
    "CanonicalMatcher",
    "CatalogEntry",
    "Catalogs",
    "CleaningReport",
    "CleaningResult",
    "CleaningRules",
    "FormNotLinkedError",
    "Gender",
    "InvalidRulesError",
    "RegistrationClosedError",
    "IssueCode",
    "Merge",
    "Participant",
    "RawRegistration",
    "RegistrationDomainError",
    "RejectedRow",
    "Role",
    "Team",
    "UploadError",
    "assign_team_ids",
    "clean",
    "match_key",
    "parse_upload",
    "team_key",
]
