"""Proposal and audit-log entities (immutable)."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class ProposalStatus(StrEnum):
    PENDING = "PENDING"
    EXECUTED = "EXECUTED"  # approved and carried out
    FAILED = "FAILED"  # approved, but execution raised
    REJECTED = "REJECTED"


class AuditOutcome(StrEnum):
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, slots=True)
class Proposal:
    """``kind`` selects the executor, e.g. ``"promotion.publish_post"``.

    ``payload`` must be JSON-serialisable and must not hold raw phone numbers
    or emails (proposals are shown to organizers and stored in the Sheet).
    """

    id: str
    kind: str
    title: str
    summary: str
    payload: dict[str, Any]
    created_at: datetime
    status: ProposalStatus = ProposalStatus.PENDING
    decided_at: datetime | None = None
    decided_by: str = ""
    result: str = ""
    error: str = ""


@dataclass(frozen=True, slots=True)
class AuditEntry:
    at: datetime
    proposal_id: str
    kind: str
    title: str
    actor: str
    outcome: AuditOutcome
    detail: str = field(default="")


class ProposalError(Exception):
    """Base class for proposal errors."""


class ProposalNotFoundError(ProposalError):
    pass


class ProposalStateError(ProposalError):
    """The proposal was already decided."""


class UnknownProposalKindError(ProposalError):
    """No executor is registered for this kind."""
