"""In-memory proposal repository and audit log (tests, embedded use)."""

import threading

from hackpilot.core.proposals.model import (
    AuditEntry,
    Proposal,
    ProposalNotFoundError,
    ProposalStatus,
)
from hackpilot.core.proposals.ports import AuditLog, ProposalRepository


class InMemoryProposalRepository(ProposalRepository):
    def __init__(self) -> None:
        self._items: dict[str, Proposal] = {}
        self._lock = threading.Lock()

    def add(self, proposal: Proposal) -> None:
        with self._lock:
            self._items[proposal.id] = proposal

    def get(self, proposal_id: str) -> Proposal:
        with self._lock:
            try:
                return self._items[proposal_id]
            except KeyError:
                raise ProposalNotFoundError(f"No proposal {proposal_id!r}") from None

    def update(self, proposal: Proposal) -> None:
        with self._lock:
            if proposal.id not in self._items:
                raise ProposalNotFoundError(f"No proposal {proposal.id!r}")
            self._items[proposal.id] = proposal

    def find(self, status: ProposalStatus | None = None) -> list[Proposal]:
        with self._lock:
            items = list(self._items.values())
        return [p for p in items if status is None or p.status is status]


class InMemoryAuditLog(AuditLog):
    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []
        self._lock = threading.Lock()

    def record(self, entry: AuditEntry) -> None:
        with self._lock:
            self._entries.append(entry)

    def entries(self) -> list[AuditEntry]:
        with self._lock:
            return list(self._entries)
