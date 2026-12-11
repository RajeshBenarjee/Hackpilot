"""Organizer API for logistics. Responses carry names and ids, never contact details."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from hackpilot.core.api_auth import OrganizerOnly, StaffDep
from hackpilot.core.proposals import Proposal
from hackpilot.core.proposals.api import ProposalRefOut
from hackpilot.logistics.api.schemas import (
    ChangeOut,
    PickupsOut,
    ReplanOut,
    RoomsOut,
    TeamArrivalOut,
    TeamRef,
    TripOut,
    UnservedOut,
)
from hackpilot.logistics.container import LogisticsContainer
from hackpilot.logistics.domain import NoPlanError

router = APIRouter(prefix="/logistics", tags=["logistics"])


def get_logistics(request: Request) -> LogisticsContainer:
    container: LogisticsContainer = request.app.state.logistics
    return container


LogisticsDep = Annotated[LogisticsContainer, Depends(get_logistics)]


def proposal_out(p: Proposal) -> ProposalRefOut:
    return ProposalRefOut(
        proposal_id=p.id,
        kind=p.kind,
        title=p.title,
        summary=p.summary,
        status=p.status,
        result=p.result,
        error=p.error,
    )


@router.post(
    "/rooms/plan", summary="Solve room allocation and propose it", dependencies=[OrganizerOnly]
)
def plan_rooms(logistics: LogisticsDep) -> ProposalRefOut:
    try:
        return proposal_out(logistics.rooms.propose())
    except NoPlanError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get(
    "/rooms",
    summary="The approved room plan (by room)",
    response_model=RoomsOut,
    dependencies=[OrganizerOnly],
)
def rooms(logistics: LogisticsDep) -> dict[str, Any]:
    plan = logistics.rooms.current()
    contacts = logistics.data.contacts()
    all_rooms = logistics.data.rooms()

    def name(pid: str) -> str:
        return contacts[pid].name if pid in contacts else pid

    return {
        "approved": plan is not None,
        "rooms": [
            {
                "room_id": r.room_id,
                "building": r.building,
                "floor": r.floor,
                "gender": r.gender.value,
                "capacity": r.capacity,
                "occupants": [
                    {
                        "participant_id": p,
                        "name": name(p),
                        "team_id": contacts[p].team_id if p in contacts else "",
                    }
                    for p in (plan.occupants(r.room_id) if plan else [])
                ],
            }
            for r in all_rooms
        ],
        "unassigned": [
            {"participant_id": u.id, "name": name(u.id), "reason": u.reason}
            for u in (plan.unassigned if plan else ())
        ],
        "guests": len(logistics.data.guests()),
        "beds": sum(r.capacity for r in all_rooms),
    }


@router.post(
    "/pickups/plan", summary="Solve station pickups and propose them", dependencies=[OrganizerOnly]
)
def plan_pickups(logistics: LogisticsDep) -> ProposalRefOut:
    try:
        return proposal_out(logistics.pickups.propose())
    except NoPlanError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/pickups", summary="The approved pickup plan (a coordinator: their station)")
def pickups(logistics: LogisticsDep, viewer: StaffDep) -> PickupsOut:
    plan = logistics.pickups.current()
    names = logistics.data.team_names()
    coordinators = logistics.data.coordinators()
    mine = viewer.station if viewer is not None else None
    trips = [t for t in (plan.trips if plan else ()) if mine is None or t.station == mine]
    unserved = list(plan.unserved if plan else ())
    if mine is not None:
        here = {a.team_id for a in logistics.data.arrivals() if a.station == mine}
        unserved = [u for u in unserved if u.id in here]
    return PickupsOut(
        approved=plan is not None,
        trips=[
            TripOut(
                trip_id=t.trip_id,
                vehicle_id=t.vehicle_id,
                station=t.station,
                coordinator=coordinators.get(t.station, ""),
                pickup_at=t.pickup_at.isoformat(),
                teams=[TeamRef(team_id=i, name=names.get(i, i)) for i in t.team_ids],
                seats_used=t.seats_used,
                capacity=t.capacity,
            )
            for t in trips
        ],
        unserved=[
            UnservedOut(team_id=u.id, name=names.get(u.id, u.id), reason=u.reason) for u in unserved
        ],
    )


@router.get("/arrivals", summary="Team arrivals with reported delays (a coordinator: theirs)")
def arrivals(logistics: LogisticsDep, viewer: StaffDep) -> list[TeamArrivalOut]:
    return [
        TeamArrivalOut(
            team_id=a.team_id,
            team_name=a.team_name,
            station=a.station,
            expected=a.expected.isoformat() if a.expected else "",
            delay_minutes=a.delay_minutes,
            effective=a.effective.isoformat() if a.effective else "",
            people=a.people,
            status=a.status,
        )
        for a in logistics.data.arrivals()
        if viewer is None or a.station == viewer.station
    ]


@router.get(
    "/replans",
    summary="Pickup re-plans caused by delays, newest first",
    dependencies=[OrganizerOnly],
)
def replans(logistics: LogisticsDep) -> list[ReplanOut]:
    names = logistics.data.team_names()
    return [
        ReplanOut(
            proposal_id=p.id,
            title=p.title,
            status=p.status.value,
            created_at=p.created_at.isoformat(),
            decided_at=p.decided_at.isoformat() if p.decided_at else None,
            decided_by=p.decided_by,
            result=p.result,
            changes=[
                ChangeOut(team_id=t, team_name=names.get(t, t), before=b, after=a)
                for t, b, a in p.payload.get("changes", [])
            ],
        )
        for p in logistics.pickups.replans()
    ]
