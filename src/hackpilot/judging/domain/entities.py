"""Judging entities."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Kolkata")
CRITERIA = ("innovation", "technical", "impact", "presentation")
SCORE_MIN, SCORE_MAX = 1, 10


@dataclass(frozen=True, slots=True)
class Judge:
    judge_id: str
    name: str
    email: str
    college: str
    tracks: tuple[str, ...]
    max_teams: int


@dataclass(frozen=True, slots=True)
class JudgingTeam:
    team_id: str
    name: str
    track: str
    college: str


@dataclass(frozen=True, slots=True)
class Panel:
    room: str
    judge_ids: tuple[str, ...]
    team_ids: tuple[str, ...]  # in presentation order


@dataclass(frozen=True, slots=True)
class Slot:
    team_id: str
    room: str
    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class JudgingPlan:
    panels: tuple[Panel, ...]
    slots: tuple[Slot, ...]
    conflicts_avoided: tuple[tuple[str, str], ...] = ()  # (judge_id, team_id)

    def panel_of(self, team_id: str) -> Panel | None:
        return next((p for p in self.panels if team_id in p.team_ids), None)

    def slot_of(self, team_id: str) -> Slot | None:
        return next((s for s in self.slots if s.team_id == team_id), None)

    def assignments(self) -> list[tuple[str, str]]:
        """Every (judge_id, team_id) pair that must be scored."""
        return [(j, t) for p in self.panels for t in p.team_ids for j in p.judge_ids]


@dataclass(frozen=True, slots=True)
class Score:
    judge_id: str
    team_id: str
    criteria: Mapping[str, int] = field(default_factory=dict)
    comment: str = ""
    submitted_at: datetime | None = None

    @property
    def total(self) -> float:
        return sum(self.criteria.values()) / len(self.criteria) if self.criteria else 0.0


@dataclass(frozen=True, slots=True)
class Standing:
    rank: int
    team_id: str
    team_name: str
    track: str
    normalized: float  # mean per-judge z-score, full precision
    raw: float  # mean raw score (1-10)
    judges: int
    tied: bool = False  # shares its rank: every tie-break was equal too
    # Which tie-break put this team below the team above it, when their scores were
    # equal: "" (scores differ), "main criterion", "judge agreement", "earlier submission".
    tie_break: str = ""
