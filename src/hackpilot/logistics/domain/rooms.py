"""Room allocation as a CP-SAT model.

Hard rules: a guest gets at most one bed; a room holds at most ``capacity``; men sleep in
male or "any" rooms, women in female or "any" rooms, other/undisclosed only in "any"
(single) rooms. Objective, in priority order: house as many guests as possible (guests
who can only use "any" rooms first), then keep teammates together (fewest rooms per
team and gender).
Guests left over get a reason an organizer can act on.
"""

from collections import Counter, defaultdict
from collections.abc import Sequence

from ortools.sat.python import cp_model

from hackpilot.logistics.domain.entities import (
    Guest,
    Room,
    RoomAssignment,
    RoomGender,
    RoomPlan,
    Unassigned,
)
from hackpilot.logistics.domain.solver import solve

HOUSED = 1000
ANY_ONLY_BONUS = 100  # guests with nowhere else to go win the "any" rooms


def allowed(gender: str, room: RoomGender) -> bool:
    if room is RoomGender.ANY:
        return True
    return gender == room.value


def plan_rooms(
    guests: Sequence[Guest], rooms: Sequence[Room], *, time_limit_seconds: float = 10.0
) -> RoomPlan:
    """Teammates of the same gender are interchangeable, so the model counts beds per
    (team, gender) group and room; the people are placed afterwards (by id)."""
    guests = sorted(guests, key=lambda g: g.participant_id)
    rooms = sorted(rooms, key=lambda r: r.room_id)
    groups: dict[tuple[str, str], list[Guest]] = defaultdict(list)
    for guest in guests:
        groups[guest.team_id or guest.participant_id, guest.gender].append(guest)
    keys = sorted(groups)

    model = cp_model.CpModel()
    beds: dict[tuple[int, int], cp_model.IntVar] = {}
    used: dict[tuple[int, int], cp_model.IntVar] = {}
    for ki, (_, gender) in enumerate(keys):
        size = len(groups[keys[ki]])
        for ri, room in enumerate(rooms):
            if room.capacity > 0 and allowed(gender, room.gender):
                top = min(size, room.capacity)
                beds[ki, ri] = model.new_int_var(0, top, f"n_{ki}_{ri}")
                used[ki, ri] = model.new_bool_var(f"y_{ki}_{ri}")
                model.add(beds[ki, ri] <= top * used[ki, ri])
                model.add(beds[ki, ri] >= used[ki, ri])
    for ki, key in enumerate(keys):
        model.add(sum(v for (k, _), v in beds.items() if k == ki) <= len(groups[key]))
    for ri, room in enumerate(rooms):
        model.add(sum(v for (_, r), v in beds.items() if r == ri) <= room.capacity)

    def weight(gender: str) -> int:
        any_only = gender not in (RoomGender.MALE.value, RoomGender.FEMALE.value)
        return HOUSED + (ANY_ONLY_BONUS if any_only else 0)

    model.maximize(sum(weight(keys[ki][1]) * v for (ki, _), v in beds.items()) - sum(used.values()))
    solver = solve(model, time_limit_seconds)

    assignments: list[RoomAssignment] = []
    for ki, key in enumerate(keys):
        queue = list(groups[key])
        for ri, room in enumerate(rooms):
            if (ki, ri) in beds:
                for _ in range(solver.value(beds[ki, ri])):
                    assignments.append(RoomAssignment(queue.pop(0).participant_id, room.room_id))
    assignments.sort(key=lambda a: (a.room_id, a.participant_id))
    housed = {a.participant_id for a in assignments}
    left = [g for g in guests if g.participant_id not in housed]
    return RoomPlan(tuple(assignments), tuple(_reasons(left, rooms, guests)))


def _reasons(
    left: Sequence[Guest], rooms: Sequence[Room], guests: Sequence[Guest]
) -> list[Unassigned]:
    beds = Counter[str]()
    for room in rooms:
        beds[room.gender.value] += room.capacity
    demand = Counter(g.gender for g in guests)
    found = []
    for guest in left:
        if guest.gender in (RoomGender.MALE.value, RoomGender.FEMALE.value):
            reason = (
                f"no {guest.gender} bed left ({beds[guest.gender]} {guest.gender} + "
                f"{beds['any']} shared single beds for {demand[guest.gender]} {guest.gender} "
                "guests): book extra rooms or a hotel"
            )
        else:
            reason = (
                f"no single room left ({beds['any']} for {demand[guest.gender]} guests who "
                "need one): book an extra single room"
            )
        found.append(Unassigned(guest.participant_id, reason))
    return found
