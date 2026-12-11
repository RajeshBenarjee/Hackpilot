"""Message texts (templates; deterministic, no LLM needed)."""

from collections.abc import Mapping, Sequence

from hackpilot.logistics.domain.entities import PickupPlan, PlanChange, Room, Trip, Unassigned


def first_name(name: str) -> str:
    return name.split()[0] if name.split() else name


def room_email(name: str, room: Room, roommates: Sequence[str], event: str) -> tuple[str, str]:
    mates = ", ".join(first_name(n) for n in roommates) or "nobody (single room)"
    subject = f"{event}: your room is {room.room_id}"
    body = (
        f"Hi {first_name(name)},\n\n"
        f"Your bed for {event} is in room {room.label}.\n"
        f"Roommates: {mates}.\n\n"
        "Check-in is at the help desk on arrival; bring your college ID.\n\n"
        "See you soon,\nThe organizing team"
    )
    return subject, body


def no_room_email(name: str, event: str) -> tuple[str, str]:
    subject = f"{event}: your accommodation"
    body = (
        f"Hi {first_name(name)},\n\n"
        "We're still arranging your accommodation; every bed we booked is taken. An organizer "
        "will contact you within 24 hours with your room.\n\n"
        "Sorry for the wait,\nThe organizing team"
    )
    return subject, body


def unassigned_alert(unassigned: Sequence[Unassigned], names: Mapping[str, str]) -> str:
    lines = [f"Rooms: {len(unassigned)} guest(s) without a bed:"]
    lines += [f"- {names.get(u.id, u.id)} ({u.id}): {u.reason}" for u in unassigned]
    return "\n".join(lines)


def pickup_email(
    name: str, team_name: str, trip: Trip, vehicle_kind: str, event: str
) -> tuple[str, str]:
    subject = f"{event}: pickup at {trip.station} at {trip.pickup_at:%H:%M}"
    body = (
        f"Hi {first_name(name)},\n\n"
        f"Team {team_name} will be picked up at {trip.station} on "
        f"{trip.pickup_at:%d %b} at {trip.pickup_at:%H:%M} by vehicle {trip.vehicle_id} "
        f"({vehicle_kind}). Wait at the main exit; your coordinator will call you.\n\n"
        "If your train or bus is late, just answer our arrival call and we will re-plan.\n\n"
        "Safe travels,\nThe organizing team"
    )
    return subject, body


def coordinator_sheet(station: str, plan: PickupPlan, team_names: Mapping[str, str]) -> str:
    trips = [t for t in plan.trips if t.station == station]
    lines = [f"Pickups at {station} ({len(trips)} trips):"]
    for trip in sorted(trips, key=lambda t: (t.pickup_at, t.vehicle_id)):
        teams = ", ".join(f"{team_names.get(t, t)} ({t})" for t in trip.team_ids)
        lines.append(
            f"{trip.pickup_at:%H:%M} {trip.vehicle_id} [{trip.seats_used}/{trip.capacity}]: {teams}"
        )
    return "\n".join(lines)


def replan_coordinator_message(
    station: str, changes: Sequence[PlanChange], team_names: Mapping[str, str]
) -> str:
    lines = [f"Pickup plan changed at {station}:"]
    lines += [
        f"- {team_names.get(c.team_id, c.team_id)} ({c.team_id}): {c.before} -> {c.after}"
        for c in changes
    ]
    return "\n".join(lines)


def replan_email(name: str, team_name: str, change: PlanChange, event: str) -> tuple[str, str]:
    subject = f"{event}: your pickup changed"
    body = (
        f"Hi {first_name(name)},\n\n"
        f"Thanks for letting us know about the delay. Team {team_name}'s pickup is now: "
        f"{change.after} (was: {change.before}).\n\n"
        "See you soon,\nThe organizing team"
    )
    return subject, body
