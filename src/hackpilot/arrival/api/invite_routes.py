"""Organizer routes: who has not registered with the bot, and an invite Proposal."""

from fastapi import APIRouter

from hackpilot.arrival.api.dependencies import ContainerDep
from hackpilot.arrival.api.schemas import UnregisteredOut
from hackpilot.arrival.services.invites import INVITE_KIND
from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.proposals.api import ProposalOut, ServiceDep

router = APIRouter(prefix="/bot-invites", tags=["arrival"], dependencies=[OrganizerOnly])


@router.get("")
def unregistered(container: ContainerDep) -> list[UnregisteredOut]:
    """Leaders without a Telegram chat (talk links cannot reach them)."""
    return [
        UnregisteredOut(
            row_id=x.row_id, name=x.name, group_name=x.group_name, coordinator=x.coordinator
        )
        for x in container.invites.unregistered()
    ]


@router.post("")
def propose_invites(container: ContainerDep, proposals: ServiceDep) -> ProposalOut | None:
    """Create a "send registration invite" Proposal (``null`` if everyone is registered)."""
    draft = container.invites.proposal()
    if draft is None:
        return None
    title, payload, summary = draft
    return ProposalOut.of(proposals.propose(INVITE_KIND, title, payload, summary))
