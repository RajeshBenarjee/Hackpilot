"""Post-event entities."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Recipient:
    participant_id: str
    name: str
    email: str
    team_id: str
    team_name: str
    track: str
    college: str
    award: str = ""  # from the Leaderboard tab; "" = participation
    rank: int | None = None

    @property
    def achievement(self) -> bool:
        return bool(self.award)


@dataclass(frozen=True, slots=True)
class FeedbackResponse:
    email: str
    rating: int | None  # 1-5
    nps: int | None  # 0-10
    liked: str
    better: str
    submitted_at: str = ""

    @property
    def tone(self) -> str:
        if self.liked and self.better:
            return "mixed"
        if self.liked:
            return "positive"
        if self.better:
            return "negative"
        return "blank"


@dataclass(frozen=True, slots=True)
class Theme:
    name: str
    praised: int
    criticised: int

    @property
    def mentions(self) -> int:
        return self.praised + self.criticised


@dataclass(frozen=True, slots=True)
class FeedbackAnalysis:
    invited: int
    responses: int
    average_rating: float | None
    nps: int | None  # -100..100
    promoters: int
    passives: int
    detractors: int
    tones: dict[str, int] = field(default_factory=dict)
    themes: tuple[Theme, ...] = ()
    praise: tuple[str, ...] = ()
    complaints: tuple[str, ...] = ()
    summary: str = ""
    summary_source: str = "template"

    @property
    def response_rate(self) -> float:
        return self.responses / self.invited if self.invited else 0.0
