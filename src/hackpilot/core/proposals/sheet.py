"""Sheet-backed proposal repository and audit log (``Proposals`` / ``AuditLog`` tabs)."""

import json
import threading
from datetime import datetime

from hackpilot.core.ports import RepositoryError
from hackpilot.core.proposals.model import (
    AuditEntry,
    AuditOutcome,
    Proposal,
    ProposalNotFoundError,
    ProposalStatus,
)
from hackpilot.core.proposals.ports import AuditLog, ProposalRepository
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet

PROPOSAL_COLUMNS = (
    "id",
    "kind",
    "title",
    "summary",
    "payload",
    "status",
    "created_at",
    "decided_at",
    "decided_by",
    "result",
    "error",
)
AUDIT_COLUMNS = ("at", "proposal_id", "kind", "title", "actor", "outcome", "detail")


def _time(value: datetime | None) -> str:
    return value.isoformat() if value else ""


def proposal_to_record(p: Proposal) -> dict[str, str]:
    return {
        "id": p.id,
        "kind": p.kind,
        "title": p.title,
        "summary": p.summary,
        "payload": json.dumps(p.payload, ensure_ascii=False, sort_keys=True),
        "status": p.status.value,
        "created_at": _time(p.created_at),
        "decided_at": _time(p.decided_at),
        "decided_by": p.decided_by,
        "result": p.result,
        "error": p.error,
    }


def record_to_proposal(r: dict[str, str]) -> Proposal:
    try:
        payload = json.loads(r.get("payload") or "{}")
        return Proposal(
            id=r["id"],
            kind=r["kind"],
            title=r.get("title", ""),
            summary=r.get("summary", ""),
            payload=payload if isinstance(payload, dict) else {},
            created_at=datetime.fromisoformat(r["created_at"]),
            status=ProposalStatus(r.get("status") or "PENDING"),
            decided_at=datetime.fromisoformat(r["decided_at"]) if r.get("decided_at") else None,
            decided_by=r.get("decided_by", ""),
            result=r.get("result", ""),
            error=r.get("error", ""),
        )
    except (KeyError, ValueError) as exc:
        raise RepositoryError(f"Malformed proposal row: {exc}") from exc


class SheetProposalRepository(ProposalRepository):
    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, PROPOSAL_COLUMNS)
        self._lock = threading.Lock()

    def add(self, proposal: Proposal) -> None:
        with self._lock:
            self._table.append([proposal_to_record(proposal)])

    def get(self, proposal_id: str) -> Proposal:
        for record in self._table.records():
            if record.get("id") == proposal_id:
                return record_to_proposal(record)
        raise ProposalNotFoundError(f"No proposal {proposal_id!r}")

    def update(self, proposal: Proposal) -> None:
        with self._lock:
            header = self._table.ensure_header()
            for sheet_row, record in self._table.rows():
                if record.get("id") == proposal.id:
                    self._table.update_cells(sheet_row, header, proposal_to_record(proposal))
                    return
        raise ProposalNotFoundError(f"No proposal {proposal.id!r}")

    def find(self, status: ProposalStatus | None = None) -> list[Proposal]:
        found = [record_to_proposal(r) for r in self._table.records()]
        return [p for p in found if status is None or p.status is status]


class SheetAuditLog(AuditLog):
    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, AUDIT_COLUMNS)
        self._lock = threading.Lock()

    def record(self, entry: AuditEntry) -> None:
        with self._lock:
            self._table.append(
                [
                    {
                        "at": entry.at.isoformat(),
                        "proposal_id": entry.proposal_id,
                        "kind": entry.kind,
                        "title": entry.title,
                        "actor": entry.actor,
                        "outcome": entry.outcome.value,
                        "detail": entry.detail,
                    }
                ]
            )

    def entries(self) -> list[AuditEntry]:
        found = []
        for r in self._table.records():
            try:
                found.append(
                    AuditEntry(
                        at=datetime.fromisoformat(r["at"]),
                        proposal_id=r["proposal_id"],
                        kind=r.get("kind", ""),
                        title=r.get("title", ""),
                        actor=r.get("actor", ""),
                        outcome=AuditOutcome(r["outcome"]),
                        detail=r.get("detail", ""),
                    )
                )
            except (KeyError, ValueError) as exc:
                raise RepositoryError(f"Malformed audit row: {exc}") from exc
        return found
