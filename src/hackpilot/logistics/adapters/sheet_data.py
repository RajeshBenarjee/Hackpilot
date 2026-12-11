"""Logistics inputs and plans in the Google Sheet (or the in-memory one in fake mode)."""

import json
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from hackpilot.core.sheets.leaders_tab import LEADERS_DATETIME_FORMAT, LEADERS_TIMEZONE
from hackpilot.core.sheets.participants_tab import PARTICIPANT_LEADER_ROLE, PARTICIPANT_TRUE
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.logistics.domain import (
    TIMEZONE,
    Guest,
    PickupPlan,
    Room,
    RoomGender,
    RoomPlan,
    TeamArrival,
    Vehicle,
)
from hackpilot.logistics.domain.serialize import (
    pickup_plan_from_dict,
    pickup_plan_to_dict,
    room_plan_from_dict,
    room_plan_to_dict,
)
from hackpilot.logistics.ports import Contact, LogisticsData, PlanStore

ROOM_COLUMNS = ("room_id", "building", "floor", "capacity", "gender")
VEHICLE_COLUMNS = ("vehicle_id", "type", "capacity")
COORDINATOR_COLUMNS = ("name", "station", "chat_id")
ASSIGNMENT_COLUMNS = ("participant_id", "name", "team_id", "room_id", "building", "floor", "note")
PICKUP_COLUMNS = ("trip_id", "vehicle_id", "station", "pickup_at", "teams", "seats", "note")
PLAN_COLUMNS = ("kind", "saved_at", "plan_json")


def _int(text: str, default: int = 0) -> int:
    try:
        return int(float(text))
    except ValueError:
        return default


def _leader_time(text: str) -> datetime | None:
    try:
        naive = datetime.strptime(text.strip(), LEADERS_DATETIME_FORMAT)
    except ValueError:
        return None
    return naive.replace(tzinfo=ZoneInfo(LEADERS_TIMEZONE))


def _iso_time(text: str) -> datetime | None:
    try:
        value = datetime.fromisoformat(text.strip())
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=TIMEZONE)


class SheetLogisticsData(LogisticsData):
    def __init__(
        self,
        participants: Worksheet,
        teams: Worksheet,
        leaders: Worksheet,
        rooms: Worksheet,
        vehicles: Worksheet,
        coordinators: Worksheet,
    ) -> None:
        self._participants = SheetTable(participants, ())
        self._teams = SheetTable(teams, ())
        self._leaders = SheetTable(leaders, ())
        self._rooms = SheetTable(rooms, ROOM_COLUMNS)
        self._vehicles = SheetTable(vehicles, VEHICLE_COLUMNS)
        self._coordinators = SheetTable(coordinators, COORDINATOR_COLUMNS)

    def _people(self) -> list[dict[str, str]]:
        return [r for r in self._participants.records() if r.get("id")]

    def guests(self) -> list[Guest]:
        return [
            Guest(r["id"], r.get("name", ""), r.get("team_id", ""), r.get("gender", "undisclosed"))
            for r in self._people()
            if r.get("needs_accommodation", "") == PARTICIPANT_TRUE
        ]

    def arrivals(self) -> list[TeamArrival]:
        members: dict[str, list[dict[str, str]]] = defaultdict(list)
        for r in self._people():
            if r.get("team_id"):
                members[r["team_id"]].append(r)
        leaders = {r.get("row_id", ""): r for r in self._leaders.records()}
        names = self.team_names()
        found = []
        for team_id, people in sorted(members.items()):
            row = leaders.get(team_id)
            if row is not None and row.get("station"):
                station = row["station"]
                expected = _leader_time(row.get("expected_arrival", ""))
                delay = _int(row.get("delay_minutes", ""))
                status = row.get("status", "")
            else:
                stations = Counter(p["arrival_station"] for p in people if p.get("arrival_station"))
                station = stations.most_common(1)[0][0] if stations else ""
                times = [t for p in people if (t := _iso_time(p.get("arrival_time", "")))]
                expected = min(times) if times else None
                delay, status = 0, ""
            found.append(
                TeamArrival(
                    team_id,
                    names.get(team_id, team_id),
                    station,
                    expected,
                    len(people),
                    delay,
                    status,
                )
            )
        return found

    def rooms(self) -> list[Room]:
        found = []
        for r in self._rooms.records():
            if not r.get("room_id"):
                continue
            gender = r.get("gender", "any").strip().lower()
            found.append(
                Room(
                    r["room_id"],
                    r.get("building", ""),
                    r.get("floor", ""),
                    _int(r.get("capacity", "")),
                    RoomGender(gender)
                    if gender in RoomGender._value2member_map_
                    else RoomGender.ANY,
                )
            )
        return found

    def vehicles(self) -> list[Vehicle]:
        return [
            Vehicle(r["vehicle_id"], r.get("type", ""), _int(r.get("capacity", "")))
            for r in self._vehicles.records()
            if r.get("vehicle_id")
        ]

    def coordinators(self) -> dict[str, str]:
        return {
            r["station"]: r.get("name", "")
            for r in self._coordinators.records()
            if r.get("station") and r.get("name")
        }

    def contacts(self) -> dict[str, Contact]:
        return {
            r["id"]: Contact(r["id"], r.get("name", ""), r.get("email", ""), r.get("team_id", ""))
            for r in self._people()
        }

    def team_names(self) -> dict[str, str]:
        return {r["team_id"]: r.get("name", "") for r in self._teams.records() if r.get("team_id")}

    def team_leaders(self) -> dict[str, str]:
        found: dict[str, list[str]] = defaultdict(list)
        for r in self._people():
            if r.get("role") == PARTICIPANT_LEADER_ROLE and r.get("team_id"):
                found[r["team_id"]].append(r["id"])
        return {team: ids[0] for team, ids in found.items() if len(ids) == 1}


class SheetPlanStore(PlanStore):
    """Readable tabs for people (RoomAssignments, Pickups) plus the exact plan as JSON."""

    def __init__(
        self,
        assignments: Worksheet,
        pickups: Worksheet,
        plans: Worksheet,
        leaders: Worksheet | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._leaders = SheetTable(leaders, ()) if leaders is not None else None
        self._assignments = SheetTable(assignments, ASSIGNMENT_COLUMNS)
        self._pickups = SheetTable(pickups, PICKUP_COLUMNS)
        self._plans = SheetTable(plans, PLAN_COLUMNS)
        self._clock = clock or (lambda: datetime.now(TIMEZONE))

    def _save(self, kind: str, data: dict[str, Any]) -> None:
        self._plans.append(
            [{"kind": kind, "saved_at": self._clock().isoformat(), "plan_json": json.dumps(data)}]
        )

    def _load(self, kind: str) -> dict[str, Any] | None:
        rows = [r for r in self._plans.records() if r.get("kind") == kind and r.get("plan_json")]
        if not rows:
            return None
        data: dict[str, Any] = json.loads(rows[-1]["plan_json"])
        return data

    def save_rooms(self, plan: RoomPlan, rooms: list[Room], contacts: dict[str, Contact]) -> None:
        by_id = {r.room_id: r for r in rooms}
        rows = []
        for a in plan.assignments:
            room = by_id.get(a.room_id)
            who = contacts.get(a.participant_id)
            rows.append(
                {
                    "participant_id": a.participant_id,
                    "name": who.name if who else "",
                    "team_id": who.team_id if who else "",
                    "room_id": a.room_id,
                    "building": room.building if room else "",
                    "floor": room.floor if room else "",
                    "note": "",
                }
            )
        for u in plan.unassigned:
            who = contacts.get(u.id)
            rows.append(
                {
                    "participant_id": u.id,
                    "name": who.name if who else "",
                    "team_id": who.team_id if who else "",
                    "note": u.reason,
                }
            )
        self._assignments.ensure_header()
        self._assignments.replace_all(rows)
        self._save("rooms", room_plan_to_dict(plan))

    def load_rooms(self) -> RoomPlan | None:
        data = self._load("rooms")
        return room_plan_from_dict(data) if data is not None else None

    def save_pickups(self, plan: PickupPlan, team_names: dict[str, str]) -> None:
        rows = [
            {
                "trip_id": t.trip_id,
                "vehicle_id": t.vehicle_id,
                "station": t.station,
                "pickup_at": t.pickup_at.strftime("%Y-%m-%d %H:%M"),
                "teams": "; ".join(f"{team_names.get(i, i)} ({i})" for i in t.team_ids),
                "seats": f"{t.seats_used}/{t.capacity}",
                "note": "",
            }
            for t in plan.trips
        ]
        rows += [
            {"teams": f"{team_names.get(u.id, u.id)} ({u.id})", "note": u.reason}
            for u in plan.unserved
        ]
        self._pickups.ensure_header()
        self._pickups.replace_all(rows)
        self._save("pickups", pickup_plan_to_dict(plan))

    def load_pickups(self) -> PickupPlan | None:
        data = self._load("pickups")
        return pickup_plan_from_dict(data) if data is not None else None

    def fill_coordinators(self, by_team: dict[str, str]) -> int:
        if self._leaders is None:
            return 0
        header = self._leaders.header()
        if "coordinator" not in header:
            return 0
        filled = 0
        for number, row in self._leaders.rows():
            name = by_team.get(row.get("row_id", ""), "")
            if name and not row.get("coordinator", "").strip():
                self._leaders.update_cells(number, header, {"coordinator": name})
                filled += 1
        return filled
