"""Pure domain model: entities, enums and rules. No I/O."""

from travel_agent.domain.entities import CallResult, TeamLeader
from travel_agent.domain.enums import Action, CallOutcome, TravelMode, TravelStatus
from travel_agent.domain.exceptions import (
    DomainError,
    InvalidEntityError,
    InvalidPhoneError,
    InvalidPolicyError,
)
from travel_agent.domain.phone import to_e164
from travel_agent.domain.policy import Decision, EscalationPolicy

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
