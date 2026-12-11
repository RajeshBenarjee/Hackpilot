"""Interfaces the registration services depend on."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

from hackpilot.registration.domain import Participant, RawRegistration, Team
from hackpilot.registration.domain.leaders import LeaderRow


class RawRegistrationStore(ABC):
    """Append-only store of untouched sign-up rows (``RawRegistrations`` tab)."""

    @abstractmethod
    def list_raw(self) -> list[RawRegistration]:
        """In the order they were stored."""

    @abstractmethod
    def append_raw(self, rows: Sequence[RawRegistration]) -> int:
        """Store rows whose ``raw_id`` is new; return how many were added."""


class FormResponseSource(ABC):
    """Rows of the Google Form response tab."""

    @abstractmethod
    def fetch(self) -> list[RawRegistration]: ...


class ParticipantStore(ABC):
    """Cleaned data (``Participants`` and ``Teams`` tabs), rewritten on every clean."""

    @abstractmethod
    def save(self, participants: Sequence[Participant], teams: Sequence[Team]) -> None: ...

    @abstractmethod
    def participants(self) -> list[Participant]: ...

    @abstractmethod
    def teams(self) -> list[Team]: ...


@dataclass(frozen=True, slots=True)
class BoardSyncResult:
    inserted: int
    updated: int
    unchanged: int
    writes: int  # worksheet write calls made


class LeaderBoard(ABC):
    """The shared ``Leaders`` tab, as registration sees it."""

    @abstractmethod
    def upsert(self, rows: Sequence[LeaderRow]) -> BoardSyncResult:
        """Insert new rows; on existing rows touch only registration-owned columns."""


__all__ = [
    "BoardSyncResult",
    "FormResponseSource",
    "LeaderBoard",
    "ParticipantStore",
    "RawRegistrationStore",
]
