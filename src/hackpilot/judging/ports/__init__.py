"""Judging ports."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from hackpilot.judging.domain import Judge, JudgeStyle, JudgingPlan, JudgingTeam, Score, Standing


@dataclass(frozen=True, slots=True)
class ScoreLink:
    token_hash: str
    judge_id: str
    team_id: str
    expires_at: datetime
    used_at: datetime | None = None


class JudgingData(ABC):
    @abstractmethod
    def judges(self) -> list[Judge]: ...

    @abstractmethod
    def teams(self) -> list[JudgingTeam]: ...

    @abstractmethod
    def leader_contacts(self) -> dict[str, tuple[str, str]]:
        """Team id -> (leader name, email)."""


class JudgingStore(ABC):
    @abstractmethod
    def save_plan(
        self, plan: JudgingPlan, teams: dict[str, JudgingTeam], judges: dict[str, Judge]
    ) -> None: ...

    @abstractmethod
    def load_plan(self) -> JudgingPlan | None: ...

    @abstractmethod
    def add_links(self, links: list[ScoreLink]) -> None: ...

    @abstractmethod
    def find_link(self, token_hash: str) -> ScoreLink | None: ...

    @abstractmethod
    def mark_used(self, token_hash: str, at: datetime) -> None: ...

    @abstractmethod
    def links(self) -> list[ScoreLink]: ...

    @abstractmethod
    def add_score(self, score: Score, at: datetime) -> None: ...

    @abstractmethod
    def scores(self) -> list[Score]: ...

    @abstractmethod
    def save_leaderboard(self, rows: list[tuple[Standing, str]]) -> None:
        """(standing, award) rows, overall order."""


class SimulationData(ABC):
    """Fake mode: how each simulated judge scores and each team's true strength."""

    @abstractmethod
    def styles(self) -> dict[str, JudgeStyle]: ...

    @abstractmethod
    def strengths(self) -> dict[str, float]: ...
