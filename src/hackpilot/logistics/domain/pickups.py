"""Station pickups as a CP-SAT model.

Teams arriving at the same station within one ``window_minutes`` bucket form a pickup
group, collected at the end of the bucket. Hard rules: a team rides in one vehicle
(teams are never split); a vehicle carries at most its capacity; a vehicle serves one
group at a time, and two groups less than ``turnaround_minutes`` apart need different
vehicles. Objective: leave as few people unserved as possible, then use as few vehicle
trips and empty seats as possible.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from ortools.sat.python import cp_model

from hackpilot.logistics.domain.entities import (
    PickupPlan,
    PlanChange,
    TeamArrival,
    Trip,
    Unassigned,
    Vehicle,
)
from hackpilot.logistics.domain.solver import solve

UNSERVED_PERSON = 100_000
KEEP = 1_000  # re-planning: keeping a team's previous vehicle beats saving a trip
TRIP = 100


def pickup_time(arrival: datetime, window_minutes: int) -> datetime:
    """End of the ``window_minutes`` bucket the arrival falls in."""
    midnight = arrival.replace(hour=0, minute=0, second=0, microsecond=0)
    minutes = int((arrival - midnight).total_seconds() // 60)
    return midnight + timedelta(minutes=(minutes // window_minutes + 1) * window_minutes)


def station_code(station: str) -> str:
    letters = "".join(w[0] for w in station.split() if w[:1].isalnum()).upper()
    return letters[:4] or "STN"


def plan_pickups(
    arrivals: Sequence[TeamArrival],
    vehicles: Sequence[Vehicle],
    *,
    window_minutes: int = 30,
    turnaround_minutes: int = 90,
    time_limit_seconds: float = 10.0,
    previous: PickupPlan | None = None,
) -> PickupPlan:
    """With ``previous`` (re-planning), teams keep their vehicle and pickup time
    unless the new arrival times make that impossible, so only affected teams change."""
    vehicles = sorted(vehicles, key=lambda v: v.vehicle_id)
    unserved: list[Unassigned] = []
    teams: list[TeamArrival] = []
    for arrival in sorted(arrivals, key=lambda a: a.team_id):
        if not arrival.station:
            unserved.append(Unassigned(arrival.team_id, "no arrival station on file"))
        elif arrival.effective is None:
            unserved.append(Unassigned(arrival.team_id, "no valid arrival time on file"))
        elif arrival.people <= 0:
            continue
        elif not any(v.capacity >= arrival.people for v in vehicles):
            unserved.append(
                Unassigned(arrival.team_id, f"{arrival.people} people: no vehicle is big enough")
            )
        else:
            teams.append(arrival)

    groups: dict[tuple[str, datetime], list[int]] = defaultdict(list)
    for ti, team in enumerate(teams):
        assert team.effective is not None
        groups[team.station, pickup_time(team.effective, window_minutes)].append(ti)
    keys = sorted(groups, key=lambda k: (k[1], k[0]))

    model = cp_model.CpModel()
    use = {
        (gi, vi): model.new_bool_var(f"u_{gi}_{vi}")
        for gi in range(len(keys))
        for vi in range(len(vehicles))
    }
    ride: dict[tuple[int, int], cp_model.IntVar] = {}
    left: dict[int, cp_model.IntVar] = {}
    for gi, key in enumerate(keys):
        for vi, vehicle in enumerate(vehicles):
            load = []
            for ti in groups[key]:
                if teams[ti].people <= vehicle.capacity:
                    ride[ti, vi] = model.new_bool_var(f"r_{ti}_{vi}")
                    model.add_implication(ride[ti, vi], use[gi, vi])
                    load.append(teams[ti].people * ride[ti, vi])
            model.add(sum(load) <= vehicle.capacity * use[gi, vi])
        for ti in groups[key]:
            left[ti] = model.new_bool_var(f"left_{ti}")
            model.add(
                sum(ride[ti, vi] for vi in range(len(vehicles)) if (ti, vi) in ride) + left[ti] == 1
            )
    gap = timedelta(minutes=turnaround_minutes)
    for gi, (_, at) in enumerate(keys):
        for hi in range(gi + 1, len(keys)):
            if keys[hi][1] - at < gap:
                for vi in range(len(vehicles)):
                    model.add(use[gi, vi] + use[hi, vi] <= 1)
    kept = []
    if previous is not None:
        group_of = {ti: gi for gi, key in enumerate(keys) for ti in groups[key]}
        for (ti, vi), var in ride.items():
            trip = previous.trip_of(teams[ti].team_id)
            same_time = trip is not None and trip.pickup_at == keys[group_of[ti]][1]
            if same_time and trip is not None and trip.vehicle_id == vehicles[vi].vehicle_id:
                kept.append(var)
    model.minimize(
        sum(UNSERVED_PERSON * teams[ti].people * var for ti, var in left.items())
        + sum((TRIP + vehicles[vi].capacity) * var for (_, vi), var in use.items())
        - KEEP * sum(kept)
    )
    solver = solve(model, time_limit_seconds)

    trips: list[Trip] = []
    for gi, (station, at) in enumerate(keys):
        for vi, vehicle in enumerate(vehicles):
            if not solver.value(use[gi, vi]):
                continue
            riders = tuple(
                teams[ti].team_id
                for ti in groups[station, at]
                if (ti, vi) in ride and solver.value(ride[ti, vi])
            )
            if not riders:
                continue
            seats = sum(
                teams[ti].people for ti in groups[station, at] if teams[ti].team_id in riders
            )
            trip_id = f"{station_code(station)}-{at:%H%M}-{vehicle.vehicle_id}"
            trips.append(
                Trip(trip_id, vehicle.vehicle_id, station, at, riders, seats, vehicle.capacity)
            )
    for ti, var in sorted(left.items()):
        if solver.value(var):
            team = teams[ti]
            assert team.effective is not None
            unserved.append(
                Unassigned(
                    team.team_id,
                    f"no vehicle free around {team.effective:%H:%M}: hire a cab or add a vehicle",
                )
            )
    return PickupPlan(tuple(trips), tuple(sorted(unserved, key=lambda u: u.id)))


def describe(plan: PickupPlan, team_id: str) -> str:
    trip = plan.trip_of(team_id)
    if trip is None:
        return "not scheduled"
    return f"{trip.vehicle_id} at {trip.pickup_at:%H:%M}, {trip.station}"


def diff_plans(
    before: PickupPlan | None, after: PickupPlan, teams: Sequence[str]
) -> list[PlanChange]:
    """Teams whose vehicle, time or station changed (every team when there was no plan)."""
    changes = []
    for team_id in sorted(teams):
        old = describe(before, team_id) if before is not None else "not scheduled"
        new = describe(after, team_id)
        if old != new:
            changes.append(PlanChange(team_id, old, new))
    return changes


def affected_stations(
    plan: PickupPlan, changes: Sequence[PlanChange], before: PickupPlan | None
) -> list[str]:
    stations = set()
    for change in changes:
        for p in (plan, before):
            trip = p.trip_of(change.team_id) if p is not None else None
            if trip is not None:
                stations.add(trip.station)
    return sorted(stations)


def occupancy(plan: PickupPlan) -> Mapping[str, int]:
    return {t.trip_id: t.seats_used for t in plan.trips}
