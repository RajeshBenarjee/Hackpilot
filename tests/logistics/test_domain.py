"""CP-SAT planners and plan helpers."""

from datetime import datetime

import pytest

from hackpilot.logistics.domain import (
    TIMEZONE,
    Guest,
    NoPlanError,
    PickupPlan,
    Room,
    RoomGender,
    TeamArrival,
    Trip,
    Vehicle,
    diff_plans,
    pickup_time,
    plan_pickups,
    plan_rooms,
)
from hackpilot.logistics.domain.messages import (
    coordinator_sheet,
    first_name,
    no_room_email,
    pickup_email,
    replan_coordinator_message,
    replan_email,
    room_email,
    unassigned_alert,
)
from hackpilot.logistics.domain.pickups import affected_stations, describe, occupancy, station_code
from hackpilot.logistics.domain.rooms import allowed
from hackpilot.logistics.domain.serialize import (
    changes_from_list,
    changes_to_list,
    pickup_plan_from_dict,
    pickup_plan_to_dict,
    room_plan_from_dict,
    room_plan_to_dict,
)
from hackpilot.logistics.domain.solver import solve


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 20, hour, minute, tzinfo=TIMEZONE)


def room(rid: str, capacity: int, gender: RoomGender) -> Room:
    return Room(rid, "Block", "1", capacity, gender)


def test_gender_rules() -> None:
    assert allowed("male", RoomGender.MALE) and allowed("male", RoomGender.ANY)
    assert not allowed("female", RoomGender.MALE)
    assert not allowed("other", RoomGender.FEMALE) and allowed("undisclosed", RoomGender.ANY)


def test_rooms_keep_teams_together_and_explain_shortfalls() -> None:
    guests = [
        Guest("P1", "A", "T1", "male"),
        Guest("P2", "B", "T1", "male"),
        Guest("P3", "C", "T2", "male"),
        Guest("P4", "D", "T2", "male"),
        Guest("P5", "E", "T3", "female"),
        Guest("P6", "F", "T3", "female"),
        Guest("P7", "G", "T4", "other"),
        Guest("P8", "H", "T5", "undisclosed"),
    ]
    rooms = [
        room("M1", 2, RoomGender.MALE),
        room("M2", 2, RoomGender.MALE),
        room("F1", 1, RoomGender.FEMALE),
        room("S1", 1, RoomGender.ANY),
        room("X0", 0, RoomGender.MALE),
    ]
    plan = plan_rooms(guests, rooms)
    assert sorted(plan.occupants("M1") + plan.occupants("M2")) == ["P1", "P2", "P3", "P4"]
    assert set(plan.occupants("M1")) in ({"P1", "P2"}, {"P3", "P4"})  # teammates share
    assert plan.room_of("P7") == "S1" or plan.room_of("P8") == "S1"  # any-only guests first
    reasons = {u.id: u.reason for u in plan.unassigned}
    assert len(reasons) == 2 and plan.room_of("nobody") == ""
    female = next(r for pid, r in reasons.items() if pid in ("P5", "P6"))
    assert female.startswith("no female bed left (1 female + 1 shared single beds for 2")
    other = next(r for pid, r in reasons.items() if pid in ("P7", "P8"))
    assert other.startswith("no single room left")


def test_pickup_time_buckets() -> None:
    assert pickup_time(at(9, 10), 30) == at(9, 30)
    assert pickup_time(at(9, 30), 30) == at(10, 0)
    assert station_code("Secunderabad Junction") == "SJ" and station_code("--") == "STN"


def test_pickups_share_vehicles_respect_turnaround_and_report_unserved() -> None:
    arrivals = [
        TeamArrival("T1", "One", "Kacheguda", at(9, 5), 4),
        TeamArrival("T2", "Two", "Kacheguda", at(9, 20), 2),  # same bucket as T1: one SUV
        TeamArrival("T3", "Three", "Nampally", at(9, 40), 4, delay_minutes=-5),
        TeamArrival("T4", "Four", "Nampally", at(9, 50), 9),  # no vehicle big enough
        TeamArrival("T5", "Five", "", at(9, 0), 3),
        TeamArrival("T6", "Six", "Kacheguda", None, 3),
        TeamArrival("T7", "Seven", "Kacheguda", at(9, 0), 0),  # nobody to collect
        TeamArrival("T8", "Eight", "MGBS", at(10, 0), 3),  # fewer people lose the last car
    ]
    plan = plan_pickups(arrivals, [Vehicle("V1", "SUV", 6), Vehicle("V2", "car", 4)])
    first = plan.trip_of("T1")
    assert first is not None and first.team_ids == ("T1", "T2") and first.vehicle_id == "V1"
    assert first.trip_id == "K-0930-V1" and first.seats_used == 6
    second = plan.trip_of("T3")
    assert second is not None and second.vehicle_id == "V2" and second.pickup_at == at(10, 0)
    reasons = {u.id: u.reason for u in plan.unserved}
    assert reasons["T4"] == "9 people: no vehicle is big enough"
    assert reasons["T5"] == "no arrival station on file"
    assert reasons["T6"] == "no valid arrival time on file"
    assert reasons["T8"].startswith("no vehicle free around 10:00")
    assert "T7" not in reasons and plan.trip_of("T7") is None
    assert plan.trips_team_ids() == ["T1", "T2", "T3"]
    assert occupancy(plan) == {"K-0930-V1": 6, "N-1000-V2": 4}


def test_diffs_and_descriptions() -> None:
    trip = Trip("K-0930-V1", "V1", "Kacheguda", at(9, 30), ("T1",), 4, 6)
    later = Trip("K-1030-V1", "V1", "Kacheguda", at(10, 30), ("T1",), 4, 6)
    before, after = PickupPlan((trip,), ()), PickupPlan((later,), ())
    assert describe(before, "T1") == "V1 at 09:30, Kacheguda"
    assert describe(before, "T9") == "not scheduled"
    changes = diff_plans(before, after, ["T1", "T9"])
    assert [(c.team_id, c.before, c.after) for c in changes] == [
        ("T1", "V1 at 09:30, Kacheguda", "V1 at 10:30, Kacheguda")
    ]
    assert diff_plans(None, after, ["T1"])[0].before == "not scheduled"
    assert affected_stations(after, changes, before) == ["Kacheguda"]
    assert affected_stations(after, changes, None) == ["Kacheguda"]


def test_serialization_round_trips() -> None:
    plan = plan_pickups(
        [TeamArrival("T1", "One", "Kacheguda", at(9), 3)], [Vehicle("V1", "car", 4)]
    )
    assert pickup_plan_from_dict(pickup_plan_to_dict(plan)) == plan
    rooms = plan_rooms([Guest("P1", "A", "T1", "male")], [room("M1", 1, RoomGender.MALE)])
    assert room_plan_from_dict(room_plan_to_dict(rooms)) == rooms
    changes = diff_plans(None, plan, ["T1"])
    assert changes_from_list(changes_to_list(changes)) == changes


def test_messages() -> None:
    r = room("B101", 2, RoomGender.FEMALE)
    subject, body = room_email("Asha Rao", r, ["Meena Iyer"], "HP")
    assert subject == "HP: your room is B101" and "Roommates: Meena." in body
    assert "nobody (single room)" in room_email("Asha", r, [], "HP")[1]
    assert "Hi Asha" in no_room_email("Asha Rao", "HP")[1] and first_name("") == ""
    trip = Trip("K-0930-V1", "V1", "Kacheguda", at(9, 30), ("T1",), 4, 6)
    assert "vehicle V1 (SUV)" in pickup_email("Asha", "One", trip, "SUV", "HP")[1]
    plan = PickupPlan((trip,), ())
    assert coordinator_sheet("Kacheguda", plan, {"T1": "One"}).endswith("09:30 V1 [4/6]: One (T1)")
    changes = diff_plans(None, plan, ["T1"])
    assert "One (T1): not scheduled -> V1" in replan_coordinator_message(
        "Kacheguda", changes, {"T1": "One"}
    )
    assert "(was: not scheduled)" in replan_email("Asha", "One", changes[0], "HP")[1]
    alert = unassigned_alert(
        plan_rooms([Guest("P1", "A", "T1", "male")], []).unassigned, {"P1": "Asha"}
    )
    assert alert.startswith("Rooms: 1 guest(s) without a bed:\n- Asha (P1): no male bed left")


def test_solver_raises_when_infeasible() -> None:
    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    x = model.new_bool_var("x")
    model.add(x == 1)
    model.add(x == 0)
    with pytest.raises(NoPlanError, match="INFEASIBLE"):
        solve(model, 1.0)


def test_replanning_keeps_unaffected_teams_on_their_vehicle() -> None:
    vehicles = [Vehicle("V1", "car", 4), Vehicle("V2", "car", 4), Vehicle("V3", "car", 4)]
    arrivals = [
        TeamArrival("T1", "One", "Kacheguda", at(9, 5), 4),
        TeamArrival("T2", "Two", "Nampally", at(9, 10), 4),
        TeamArrival("T3", "Three", "MGBS", at(12, 0), 4),
    ]
    first = plan_pickups(arrivals, vehicles)
    delayed = [*arrivals[:2], TeamArrival("T3", "Three", "MGBS", at(12, 0), 4, delay_minutes=45)]
    second = plan_pickups(delayed, vehicles, previous=first)
    changes = diff_plans(first, second, ["T1", "T2", "T3"])
    assert [c.team_id for c in changes] == ["T3"]
