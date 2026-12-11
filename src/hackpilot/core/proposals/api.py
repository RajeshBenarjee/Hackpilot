"""Organizer API for proposals: list, inspect, approve, reject; read the audit log."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.auth.web import session_principal
from hackpilot.core.proposals.model import (
    AuditEntry,
    Proposal,
    ProposalNotFoundError,
    ProposalStateError,
    ProposalStatus,
)
from hackpilot.core.proposals.service import ProposalService

router = APIRouter(tags=["proposals"], dependencies=[OrganizerOnly])


def get_proposals(request: Request) -> ProposalService:
    service: ProposalService = request.app.state.proposals
    return service


ServiceDep = Annotated[ProposalService, Depends(get_proposals)]


class ProposalOut(BaseModel):
    id: str
    kind: str
    title: str
    summary: str
    payload: dict[str, Any]
    status: ProposalStatus
    created_at: datetime
    decided_at: datetime | None
    decided_by: str
    result: str
    error: str

    @classmethod
    def of(cls, p: Proposal) -> "ProposalOut":
        return cls(
            id=p.id,
            kind=p.kind,
            title=p.title,
            summary=p.summary,
            payload=p.payload,
            status=p.status,
            created_at=p.created_at,
            decided_at=p.decided_at,
            decided_by=p.decided_by,
            result=p.result,
            error=p.error,
        )


class ProposalRefOut(BaseModel):
    """What a "plan/propose" endpoint returns: the proposal it created."""

    proposal_id: str
    kind: str
    title: str
    summary: str
    status: ProposalStatus
    result: str
    error: str


class AuditOut(BaseModel):
    at: datetime
    proposal_id: str
    kind: str
    title: str
    actor: str
    outcome: str
    detail: str

    @classmethod
    def of(cls, e: AuditEntry) -> "AuditOut":
        return cls(
            at=e.at,
            proposal_id=e.proposal_id,
            kind=e.kind,
            title=e.title,
            actor=e.actor,
            outcome=e.outcome.value,
            detail=e.detail,
        )


class DecisionIn(BaseModel):
    by: str = Field(min_length=1, max_length=100)
    reason: str = Field(default="", max_length=500)


def _actor(request: Request, body: DecisionIn) -> str:
    """Who decided: the signed-in user's email, or the name a script sent with the key."""
    principal = session_principal(request)
    return principal.email if principal else body.by


def _decide(action: Any, proposal_id: str, *args: str) -> ProposalOut:
    try:
        return ProposalOut.of(action(proposal_id, *args))
    except ProposalNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such proposal") from None
    except ProposalStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/proposals")
def list_proposals(service: ServiceDep, status: ProposalStatus | None = None) -> list[ProposalOut]:
    return [ProposalOut.of(p) for p in service.find(status)]


@router.get("/proposals/{proposal_id}")
def get_proposal(proposal_id: str, service: ServiceDep) -> ProposalOut:
    return _decide(lambda pid: service.get(pid), proposal_id)


@router.post("/proposals/{proposal_id}/approve")
def approve(
    proposal_id: str, body: DecisionIn, service: ServiceDep, request: Request
) -> ProposalOut:
    return _decide(service.approve, proposal_id, _actor(request, body))


@router.post("/proposals/{proposal_id}/reject")
def reject(
    proposal_id: str, body: DecisionIn, service: ServiceDep, request: Request
) -> ProposalOut:
    return _decide(service.reject, proposal_id, _actor(request, body), body.reason)


@router.get("/audit-log")
def audit_log(service: ServiceDep) -> list[AuditOut]:
    return [AuditOut.of(e) for e in service.audit_entries()]
