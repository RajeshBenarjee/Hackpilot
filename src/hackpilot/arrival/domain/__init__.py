"""Pure domain model: entities, enums and rules. No I/O."""

from hackpilot.arrival.domain.entities import CallResult, TeamLeader
from hackpilot.arrival.domain.enums import Action, CallOutcome, TravelMode, TravelStatus
from hackpilot.arrival.domain.exceptions import (
    DomainError,
    InvalidEntityError,
    InvalidPhoneError,
    InvalidPolicyError,
)
from hackpilot.arrival.domain.phone import to_e164
from hackpilot.arrival.domain.policy import Decision, EscalationPolicy

__all__ = [
    "Action",
    "CallOutcome",
    "CallResult",
    "Decision",
    "DomainError",
    "EscalationPolicy",
    "InvalidEntityError",
    "InvalidPhoneError",
    "InvalidPolicyError",
    "TeamLeader",
    "TravelMode",
    "TravelStatus",
    "to_e164",
]
