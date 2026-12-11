"""Response models: they give the OpenAPI schema (and the web client) real types.
Fields mirror what the routes return; contact details are always masked."""

from pydantic import BaseModel


class Count(BaseModel):
    value: str
    count: int


class DayCount(BaseModel):
    date: str
    count: int
    cumulative: int


class GenderShare(BaseModel):
    gender: str
    count: int
    share: float


class AccommodationRow(BaseModel):
    gender: str
    needs_accommodation: int
    participants: int


class ArrivalWindow(BaseModel):
    start: str
    count: int


class StationArrivals(BaseModel):
    station: str
    total: int
    windows: list[ArrivalWindow]


class RejectedRow(BaseModel):
    raw_id: str
    reasons: list[str]
    name: str
    email: str  # masked
    phone: str  # masked
    team: str


class ActionItem(BaseModel):
    kind: str  # team | registration
    id: str
    title: str
    reason: str


class MergeOut(BaseModel):
    kept: str
    merged: str
    matched_on: str


class ReportOut(BaseModel):
    raw_rows: int
    participants: int
    teams: int
    rejected: list[RejectedRow]
    action_items: list[ActionItem]
    rejected_by_reason: dict[str, int]
    duplicates_merged: int
    merges: list[MergeOut]
    issue_counts: dict[str, int]
    team_issue_counts: dict[str, int]
    standardized: dict[str, int]


class DataQualityOut(ReportOut):
    participants_with_issues: int
    clean_share: float


class SummaryOut(BaseModel):
    participants: int
    teams: int
    registrations_over_time: list[DayCount]
    colleges: list[Count]
    cities: list[Count]
    states: list[Count]
    tracks: list[Count]
    skills: list[Count]
    gender: list[GenderShare]
    accommodation: list[AccommodationRow]
    arrivals: list[StationArrivals]
    sources: list[Count]
    data_quality: DataQualityOut
    action_items: list[ActionItem]


class SyncStatusOut(BaseModel):
    interval_seconds: float  # 0 = no timer; pulls happen only from the button
    at: str  # when the last pull finished (ISO), "" before the first
    ok: bool
    new: int
    participants: int
    error: str


class IngestOut(BaseModel):
    received: int
    new: int
    report: ReportOut


class ParticipantOut(BaseModel):
    id: str
    name: str
    email: str  # masked
    phone: str  # masked
    college: str
    city: str
    state: str
    gender: str
    team_id: str
    role: str
    skills: list[str]
    track: str
    needs_accommodation: bool
    arrival_station: str
    arrival_time: str | None
    source: str
    created_at: str | None
    issues: list[str]


class TeamOut(BaseModel):
    team_id: str
    name: str
    leader_participant_id: str
    track: str
    college: str
    size: int
    issues: list[str]


class TeamReason(BaseModel):
    team_id: str
    reason: str


class LeadersPreviewOut(BaseModel):
    rows: list[dict[str, str]]  # Leaders-tab cells per row (phone masked)
    skipped: list[TeamReason]


class LeadersSyncOut(BaseModel):
    inserted: int
    updated: int
    unchanged: int
    writes: int
    skipped: list[TeamReason]
    conflicts: list[TeamReason]
