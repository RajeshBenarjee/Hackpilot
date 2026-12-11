"""Create, approve, reject and execute proposals; audit every decision."""

import json
import logging
import threading
import uuid
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from hackpilot.core.events import EventPublisher, ProposalCreated, ProposalDecided
from hackpilot.core.proposals.model import (
    AuditEntry,
    AuditOutcome,
    Proposal,
    ProposalStateError,
    ProposalStatus,
    UnknownProposalKindError,
)
from hackpilot.core.proposals.ports import AuditLog, ProposalRepository

logger = logging.getLogger(__name__)

# Carries out an approved proposal and returns a short human-readable result.
Executor = Callable[[Mapping[str, Any]], str]
AUTO_ACTOR = "auto"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> str:
    return "PR-" + uuid.uuid4().hex[:10]


class ProposalService:
    def __init__(
        self,
        repository: ProposalRepository,
        audit_log: AuditLog,
        *,
        auto_approve: bool = False,
        clock: Callable[[], datetime] = _utc_now,
        new_id: Callable[[], str] = _new_id,
        events: EventPublisher | None = None,
    ) -> None:
        self._repository = repository
        self._events = events
        self._audit = audit_log
        self._auto_approve = auto_approve
        self._clock = clock
        self._new_id = new_id
        self._executors: dict[str, Executor] = {}
        # decide + execute happen exactly once; reentrant so an executor may propose
        # follow-up proposals (which auto-approve under AUTO_APPROVE=true)
        self._lock = threading.RLock()

    @property
    def auto_approve(self) -> bool:
        return self._auto_approve

    def register(self, kind: str, executor: Executor) -> None:
        self._executors[kind] = executor

    def kinds(self) -> list[str]:
        return sorted(self._executors)

    def propose(
        self, kind: str, title: str, payload: Mapping[str, Any], summary: str = ""
    ) -> Proposal:
        if kind not in self._executors:
            raise UnknownProposalKindError(f"No executor registered for {kind!r}")
        data = json.loads(json.dumps(dict(payload)))  # must be JSON; stored as a copy
        proposal = Proposal(
            id=self._new_id(),
            kind=kind,
            title=title,
            summary=summary,
            payload=data,
            created_at=self._clock(),
        )
        self._repository.add(proposal)
        logger.info("Proposal created", extra={"proposal_id": proposal.id, "kind": kind})
        if self._events is not None:
            self._events.publish(ProposalCreated(proposal_id=proposal.id, kind=kind, title=title))
        if self._auto_approve:
            return self.approve(proposal.id, AUTO_ACTOR)
        return proposal

    def approve(self, proposal_id: str, actor: str) -> Proposal:
        with self._lock:
            proposal = self._pending(proposal_id)
            executor = self._executors.get(proposal.kind)
            if executor is None:
                raise UnknownProposalKindError(f"No executor registered for {proposal.kind!r}")
            decided = replace(proposal, decided_at=self._clock(), decided_by=actor)
            try:
                result = executor(proposal.payload)
            except Exception as exc:  # the executor's failure is recorded, not raised
                logger.exception("Proposal execution failed", extra={"proposal_id": proposal_id})
                done = replace(decided, status=ProposalStatus.FAILED, error=str(exc) or "error")
                self._finish(done, AuditOutcome.FAILED, done.error)
                return done
            done = replace(decided, status=ProposalStatus.EXECUTED, result=result)
            self._finish(done, AuditOutcome.EXECUTED, result)
            return done

    def reject(self, proposal_id: str, actor: str, reason: str = "") -> Proposal:
        with self._lock:
            proposal = self._pending(proposal_id)
            done = replace(
                proposal,
                status=ProposalStatus.REJECTED,
                decided_at=self._clock(),
                decided_by=actor,
                result=reason,
            )
            self._finish(done, AuditOutcome.REJECTED, reason)
            return done

    def get(self, proposal_id: str) -> Proposal:
        return self._repository.get(proposal_id)

    def find(self, status: ProposalStatus | None = None) -> list[Proposal]:
        return self._repository.find(status)

    def audit_entries(self) -> list[AuditEntry]:
        return self._audit.entries()

    def _pending(self, proposal_id: str) -> Proposal:
        proposal = self._repository.get(proposal_id)
        if proposal.status is not ProposalStatus.PENDING:
            raise ProposalStateError(f"Proposal {proposal_id} is already {proposal.status.value}")
        return proposal

    def _finish(self, proposal: Proposal, outcome: AuditOutcome, detail: str) -> None:
        self._repository.update(proposal)
        self._audit.record(
            AuditEntry(
                at=proposal.decided_at or self._clock(),
                proposal_id=proposal.id,
                kind=proposal.kind,
                title=proposal.title,
                actor=proposal.decided_by,
                outcome=outcome,
                detail=detail,
            )
        )
        if self._events is not None:
            self._events.publish(
                ProposalDecided(
                    proposal_id=proposal.id, kind=proposal.kind, status=proposal.status.value
                )
            )
        logger.info(
            "Proposal decided",
            extra={
                "proposal_id": proposal.id,
                "outcome": outcome.value,
                "actor": proposal.decided_by,
            },
        )
