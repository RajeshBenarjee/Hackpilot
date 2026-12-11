from pydantic import BaseModel

from hackpilot.arrival.adapters.sheet_mapper import format_datetime
from hackpilot.arrival.domain import TeamLeader


class LeaderOut(BaseModel):
    row_id: str
    name: str
    group_name: str
    mode: str
    station: str
    expected_arrival: str
    coordinator: str
    status: str
    reached: bool
    attempts: int
    eta: str | None
    delay_minutes: int | None
    notes: str
    registered_with_bot: bool  # has a Telegram chat id (the id itself is never exposed)

    @classmethod
    def from_leader(cls, leader: TeamLeader) -> "LeaderOut":
        return cls(
            row_id=leader.row_id,
            name=leader.name,
            group_name=leader.group_name,
            mode=leader.mode.value,
            station=leader.station,
            expected_arrival=format_datetime(leader.expected_arrival),
            coordinator=leader.coordinator,
            status=leader.status.value,
            reached=leader.reached,
            attempts=leader.attempts,
            eta=leader.eta,
            delay_minutes=leader.delay_minutes,
            notes=leader.notes,
            registered_with_bot=bool(leader.chat_id),
        )


class CampaignOut(BaseModel):
    started: list[str]
    failed: list[str]
    skipped: list[str]
    skip_reasons: dict[str, str] = {}  # row_id -> why it was skipped


class UnregisteredOut(BaseModel):
    """A leader with no Telegram chat yet (talk links cannot reach them)."""

    row_id: str
    name: str
    group_name: str
    coordinator: str


class WebhookOut(BaseModel):
    handled: bool
    row_id: str | None = None
    action: str | None = None
    status: str | None = None
    detail: str = ""
