from abc import ABC, abstractmethod

from hackpilot.core.proposals.model import AuditEntry, Proposal, ProposalStatus


class ProposalRepository(ABC):
    @abstractmethod
    def add(self, proposal: Proposal) -> None: ...

    @abstractmethod
    def get(self, proposal_id: str) -> Proposal:
        """Raises ``ProposalNotFoundError``."""

    @abstractmethod
    def update(self, proposal: Proposal) -> None:
        """Replace the stored proposal with the same id. Raises ``ProposalNotFoundError``."""

    @abstractmethod
    def find(self, status: ProposalStatus | None = None) -> list[Proposal]:
        """Oldest first."""


class AuditLog(ABC):
    @abstractmethod
    def record(self, entry: AuditEntry) -> None: ...

    @abstractmethod
    def entries(self) -> list[AuditEntry]:
        """Oldest first."""
