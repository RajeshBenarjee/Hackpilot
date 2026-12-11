"""Response models for the logistics API (names and ids only, no contact details)."""

from pydantic import BaseModel


class Occupant(BaseModel):
    participant_id: str
    name: str
    team_id: str


class RoomOut(BaseModel):
    room_id: str
    building: str
    floor: str
    gender: str
    capacity: int
    occupants: list[Occupant]


class Unassigned(BaseModel):
    participant_id: str
    name: str
    reason: str


class RoomsOut(BaseModel):
    approved: bool
    rooms: list[RoomOut]
    unassigned: list[Unassigned]
    guests: int
    beds: int


class TeamRef(BaseModel):
    team_id: str
    name: str


class TripOut(BaseModel):
    trip_id: str
    vehicle_id: str
    station: str
    coordinator: str
    pickup_at: str
    teams: list[TeamRef]
    seats_used: int
    capacity: int


class UnservedOut(BaseModel):
    team_id: str
    name: str
    reason: str


class PickupsOut(BaseModel):
    approved: bool
    trips: list[TripOut]
    unserved: list[UnservedOut]


class TeamArrivalOut(BaseModel):
    team_id: str
    team_name: str
    station: str
    expected: str
    delay_minutes: int
    effective: str
    people: int
    status: str


class ChangeOut(BaseModel):
    team_id: str
    team_name: str
    before: str
    after: str


class ReplanOut(BaseModel):
    """One pickup re-plan proposal (a delay moved teams between trips)."""

    proposal_id: str
    title: str
    status: str
    created_at: str
    decided_at: str | None
    decided_by: str
    result: str
    changes: list[ChangeOut]
