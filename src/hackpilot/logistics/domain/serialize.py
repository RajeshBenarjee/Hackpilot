"""Plans <-> JSON-safe dicts (proposal payloads and the Sheet). Ids only, no contacts."""

from datetime import datetime
from typing import Any

from hackpilot.logistics.domain.entities import (
    PickupPlan,
    PlanChange,
    RoomAssignment,
    RoomPlan,
    Trip,
    Unassigned,
)


def room_plan_to_dict(plan: RoomPlan) -> dict[str, Any]:
    return {
        "assignments": [[a.participant_id, a.room_id] for a in plan.assignments],
        "unassigned": [[u.id, u.reason] for u in plan.unassigned],
    }


def room_plan_from_dict(data: dict[str, Any]) -> RoomPlan:
    return RoomPlan(
        tuple(RoomAssignment(p, r) for p, r in data.get("assignments", [])),
        tuple(Unassigned(i, reason) for i, reason in data.get("unassigned", [])),
    )


def pickup_plan_to_dict(plan: PickupPlan) -> dict[str, Any]:
    return {
        "trips": [
            {
                "trip_id": t.trip_id,
                "vehicle_id": t.vehicle_id,
                "station": t.station,
                "pickup_at": t.pickup_at.isoformat(),
                "team_ids": list(t.team_ids),
                "seats_used": t.seats_used,
                "capacity": t.capacity,
            }
            for t in plan.trips
        ],
        "unserved": [[u.id, u.reason] for u in plan.unserved],
    }


def pickup_plan_from_dict(data: dict[str, Any]) -> PickupPlan:
    return PickupPlan(
        tuple(
            Trip(
                t["trip_id"],
                t["vehicle_id"],
                t["station"],
                datetime.fromisoformat(t["pickup_at"]),
                tuple(t["team_ids"]),
                int(t["seats_used"]),
                int(t["capacity"]),
            )
            for t in data.get("trips", [])
        ),
        tuple(Unassigned(i, reason) for i, reason in data.get("unserved", [])),
    )


def changes_to_list(changes: list[PlanChange]) -> list[list[str]]:
    return [[c.team_id, c.before, c.after] for c in changes]


def changes_from_list(rows: list[list[str]]) -> list[PlanChange]:
    return [PlanChange(t, b, a) for t, b, a in rows]
