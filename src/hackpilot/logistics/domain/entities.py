"""Logistics entities. Immutable; times are timezone-aware (Asia/Kolkata)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Kolkata")


class RoomGender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    ANY = "any"  # single rooms anyone may use (and the only option for other/undisclosed)


@dataclass(frozen=True, slots=True)
class Room:
    room_id: str
    building: str
    floor: str
    capacity: int
    gender: RoomGender

    @property
    def label(self) -> str:
        return f"{self.room_id} ({self.building}, floor {self.floor})"


@dataclass(frozen=True, slots=True)
class Guest:
    """A participant who asked for accommodation."""

    participant_id: str
    name: str
    team_id: str
    gender: str  # male | female | other | undisclosed


@dataclass(frozen=True, slots=True)
class RoomAssignment:
    participant_id: str
    room_id: str


@dataclass(frozen=True, slots=True)
class Unassigned:
    id: str  # participant id (rooms) or team id (pickups)
    reason: str


@dataclass(frozen=True, slots=True)
class RoomPlan:
    assignments: tuple[RoomAssignment, ...]
    unassigned: tuple[Unassigned, ...]

    def room_of(self, participant_id: str) -> str:
        return next((a.room_id for a in self.assignments if a.participant_id == participant_id), "")

    def occupants(self, room_id: str) -> list[str]:
        return [a.participant_id for a in self.assignments if a.room_id == room_id]


@dataclass(frozen=True, slots=True)
class TeamArrival:
    team_id: str
    team_name: str
    station: str
    expected: datetime | None
    people: int
    delay_minutes: int = 0
    status: str = ""

    @property
    def effective(self) -> datetime | None:
        if self.expected is None:
            return None
        return self.expected + timedelta(minutes=max(self.delay_minutes, 0))


@dataclass(frozen=True, slots=True)
class Vehicle:
    vehicle_id: str
    kind: str
    capacity: int


@dataclass(frozen=True, slots=True)
class Trip:
    trip_id: str
    vehicle_id: str
    station: str
    pickup_at: datetime
    team_ids: tuple[str, ...]
    seats_used: int
    capacity: int


@dataclass(frozen=True, slots=True)
class PickupPlan:
    trips: tuple[Trip, ...]
    unserved: tuple[Unassigned, ...]

    def trip_of(self, team_id: str) -> Trip | None:
        return next((t for t in self.trips if team_id in t.team_ids), None)

    def trips_team_ids(self) -> list[str]:
        return [team for trip in self.trips for team in trip.team_ids]


@dataclass(frozen=True, slots=True)
class PlanChange:
    team_id: str
    before: str  # "V3 at 10:30, Secunderabad" or "not scheduled"
    after: str
