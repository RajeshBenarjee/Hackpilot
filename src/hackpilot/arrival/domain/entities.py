"""Domain entities. Immutable dataclasses; change state with ``dataclasses.replace``."""

from dataclasses import dataclass, replace
from datetime import datetime

from hackpilot.arrival.domain.enums import CallOutcome, TravelMode, TravelStatus
from hackpilot.arrival.domain.exceptions import InvalidEntityError


@dataclass(frozen=True, slots=True)
class TeamLeader:
    """A team leader we call. Fields mirror the Google Sheet columns.

    ``phone`` is stored exactly as it appears in the Sheet; use
    :func:`hackpilot.arrival.domain.phone.to_e164` when dialling.
    ``attempts`` counts calls already placed.
    """

    row_id: str
    name: str
    phone: str
    group_name: str
    mode: TravelMode
    station: str
    expected_arrival: datetime
    coordinator: str
    status: TravelStatus = TravelStatus.PENDING
    reached: bool = False
    attempts: int = 0
    eta: str | None = None
    delay_minutes: int | None = None
    notes: str = ""
    chat_id: str | None = None  # Telegram chat, set when the leader registers with the bot

    def __post_init__(self) -> None:
        for field_name in ("row_id", "name", "phone"):
            if not getattr(self, field_name).strip():
                raise InvalidEntityError(f"TeamLeader.{field_name} must not be empty")
        if self.attempts < 0:
            raise InvalidEntityError("TeamLeader.attempts must be >= 0")
        if self.expected_arrival.tzinfo is None:
            raise InvalidEntityError("TeamLeader.expected_arrival must be timezone-aware")

    def start_call(self) -> "TeamLeader":
        """Return a copy marked as being called, with the attempt counted."""
        return replace(self, status=TravelStatus.CALLING, attempts=self.attempts + 1)


@dataclass(frozen=True, slots=True)
class CallResult:
    """What we learned from one call to a team leader.

    ``problem_reported`` is set explicitly by the call layer (from the voice
    assistant's structured output); the domain never keyword-matches notes.
    """

    row_id: str
    outcome: CallOutcome
    reached: bool = False
    eta: str | None = None
    delay_minutes: int | None = None
    notes: str = ""
    problem_reported: bool = False
    call_id: str | None = None

    def __post_init__(self) -> None:
        if not self.row_id.strip():
            raise InvalidEntityError("CallResult.row_id must not be empty")

    @property
    def effective_delay(self) -> int:
        """Delay in minutes, treating unknown or early arrival as 0."""
        return max(self.delay_minutes or 0, 0)
