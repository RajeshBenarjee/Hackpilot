"""Organizer API for logistics. Responses carry names and ids, never contact details."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.proposals import Proposal
from hackpilot.logistics.api.schemas import RoomsOut
from hackpilot.logistics.container import LogisticsContainer
from hackpilot.logistics.domain import NoPlanError

router = APIRouter(prefix="/logistics", tags=["logistics"], dependencies=[OrganizerOnly])


def get_logistics(request: Request) -> LogisticsContainer:
    container: LogisticsContainer = request.app.state.logistics
    return container


LogisticsDep = Annotated[LogisticsContainer, Depends(get_logistics)]


def proposal_out(p: Proposal) -> dict[str, Any]:
    return {
        "proposal_id": p.id,
        "kind": p.kind,
        "title": p.title,
        "summary": p.summary,
        "status": p.status.value,
        "result": p.result,
        "error": p.error,
    }


@router.post("/rooms/plan", summary="Solve room allocation and propose it")
def plan_rooms(logistics: LogisticsDep) -> dict[str, Any]:
    try:
        return proposal_out(logistics.rooms.propose())
    except NoPlanError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/rooms", summary="The approved room plan (by room)", response_model=RoomsOut)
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


@router.post("/pickups/plan", summary="Solve station pickups and propose them")
def plan_pickups(logistics: LogisticsDep) -> dict[str, Any]:
    try:
        return proposal_out(logistics.pickups.propose())
    except NoPlanError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/pickups", summary="The approved pickup plan")
def pickups(logistics: LogisticsDep) -> dict[str, Any]:
    plan = logistics.pickups.current()
    names = logistics.data.team_names()
    coordinators = logistics.data.coordinators()
    return {
        "approved": plan is not None,
        "trips": [
            {
                "trip_id": t.trip_id,
                "vehicle_id": t.vehicle_id,
                "station": t.station,
                "coordinator": coordinators.get(t.station, ""),
                "pickup_at": t.pickup_at.isoformat(),
                "teams": [{"team_id": i, "name": names.get(i, i)} for i in t.team_ids],
                "seats_used": t.seats_used,
                "capacity": t.capacity,
            }
            for t in (plan.trips if plan else ())
        ],
        "unserved": [
            {"team_id": u.id, "name": names.get(u.id, u.id), "reason": u.reason}
            for u in (plan.unserved if plan else ())
        ],
    }


@router.get("/arrivals", summary="Team arrivals as logistics sees them (with reported delays)")
def arrivals(logistics: LogisticsDep) -> list[dict[str, Any]]:
    return [
        {
            "team_id": a.team_id,
            "team_name": a.team_name,
            "station": a.station,
            "expected": a.expected.isoformat() if a.expected else "",
            "delay_minutes": a.delay_minutes,
            "effective": a.effective.isoformat() if a.effective else "",
            "people": a.people,
            "status": a.status,
        }
        for a in logistics.data.arrivals()
    ]
