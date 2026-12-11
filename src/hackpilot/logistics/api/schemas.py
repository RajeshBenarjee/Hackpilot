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
