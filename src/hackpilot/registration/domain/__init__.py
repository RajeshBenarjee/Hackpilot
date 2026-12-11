"""Pure registration domain: entities, normalisers, matching and the cleaning pipeline."""

from hackpilot.registration.domain.cleaning import assign_team_ids, clean, team_key
from hackpilot.registration.domain.entities import (
    REJECTING_ISSUES,
    CatalogEntry,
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
from hackpilot.registration.domain.exceptions import InvalidRulesError, RegistrationDomainError
from hackpilot.registration.domain.matching import CanonicalMatcher, match_key

__all__ = [
    "REJECTING_ISSUES",
    "CanonicalMatcher",
    "CatalogEntry",
    "Catalogs",
    "CleaningReport",
    "CleaningResult",
    "CleaningRules",
    "Gender",
    "InvalidRulesError",
    "IssueCode",
    "Merge",
    "Participant",
    "RawRegistration",
    "RegistrationDomainError",
    "RejectedRow",
    "Role",
    "Team",
    "assign_team_ids",
    "clean",
    "match_key",
    "team_key",
]
