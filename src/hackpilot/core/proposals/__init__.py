"""Human-in-the-loop proposals and the audit log.

Any action that reaches people or commits resources is created as a
:class:`Proposal`; it executes only after an organizer approves it (or at once
when ``AUTO_APPROVE=true``). Every decision is written to the audit log.
"""

from hackpilot.core.proposals.model import (
    AuditEntry,
    AuditOutcome,
    Proposal,
    ProposalError,
    ProposalNotFoundError,
    ProposalStateError,
    ProposalStatus,
    UnknownProposalKindError,
)
from hackpilot.core.proposals.ports import AuditLog, ProposalRepository
from hackpilot.core.proposals.service import Executor, ProposalService

__all__ = [
    "AuditEntry",
    "AuditLog",
    "AuditOutcome",
    "Executor",
    "Proposal",
    "ProposalError",
    "ProposalNotFoundError",
    "ProposalRepository",
    "ProposalService",
    "ProposalStateError",
    "ProposalStatus",
    "UnknownProposalKindError",
]
