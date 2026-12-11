"""Response and request models: the OpenAPI schema (and the web client) get real types."""

from pydantic import BaseModel, Field


class JudgeProgress(BaseModel):
    judge_id: str
    submitted: int
    expected: int


class MissingScore(BaseModel):
    judge_id: str
    judge_name: str
    team_id: str
    team_name: str
    room: str
    end: str | None
    overdue: bool  # the team's slot has ended


class ProgressOut(BaseModel):
    expected: int
    submitted: int
    judges: list[JudgeProgress]
    missing: list[MissingScore] = []


class PanelJudge(BaseModel):
    judge_id: str
    name: str


class SlotOut(BaseModel):
    team_id: str
    team_name: str
    start: str
    end: str


class PanelOut(BaseModel):
    room: str
    judges: list[str]  # judge ids (kept for scripts)
    judge_names: list[PanelJudge]
    slots: list[SlotOut]


class PanelsOut(BaseModel):
    approved: bool
    panels: list[PanelOut]
    conflicts_avoided: list[list[str]]  # [judge_id, team_id]


class StandingOut(BaseModel):
    rank: int
    team_id: str
    team_name: str
    track: str
    score: float
    raw: float
    judges: int
    tied: bool
    tie_break: str


class JudgeProfile(BaseModel):
    judge_id: str
    scored: int
    mean: float
    std: float


class LeaderboardOut(BaseModel):
    released: bool  # results were published
    overall: list[StandingOut]
    action_items: list[str]
    tracks: list[str]
    judges: list[JudgeProfile]


class SimulateOut(BaseModel):
    submitted: int


class Assignment(BaseModel):
    team_id: str
    team_name: str
    track: str
    room: str
    start: str | None
    end: str | None
    submitted: bool
    total: float | None
    criteria: list[str]


class ScoreFormOut(Assignment):
    judge: str
    score_min: int
    score_max: int


class MyJudgingOut(BaseModel):
    judge_id: str
    name: str
    score_min: int
    score_max: int
    assignments: list[Assignment]


class ScoreIn(BaseModel):
    criteria: dict[str, int]
    comment: str = Field(default="", max_length=500)


class ScoreOut(BaseModel):
    team_id: str
    total: float
