"""Logistics ports: where inputs come from and where approved plans go."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from hackpilot.core.ports.exceptions import RepositoryError
from hackpilot.logistics.domain import Guest, PickupPlan, Room, RoomPlan, TeamArrival, Vehicle


@dataclass(frozen=True, slots=True)
class Contact:
    participant_id: str
    name: str
    email: str
    team_id: str


class LogisticsData(ABC):
    """Read-only inputs (shared tabs written by registration and arrival, plus our own)."""

    @abstractmethod
    def guests(self) -> list[Guest]: ...

    @abstractmethod
    def arrivals(self) -> list[TeamArrival]: ...

    @abstractmethod
    def rooms(self) -> list[Room]: ...

    @abstractmethod
    def vehicles(self) -> list[Vehicle]: ...

    @abstractmethod
    def coordinators(self) -> dict[str, str]:
        """Station -> coordinator name (the Notifier resolves the chat)."""

    @abstractmethod
    def contacts(self) -> dict[str, Contact]: ...

    @abstractmethod
    def team_names(self) -> dict[str, str]: ...

    @abstractmethod
    def team_leaders(self) -> dict[str, str]:
        """Team id -> leader participant id (teams with exactly one leader)."""


class PlanStore(ABC):
    @abstractmethod
    def save_rooms(
        self, plan: RoomPlan, rooms: list[Room], contacts: dict[str, Contact]
    ) -> None: ...

    @abstractmethod
    def load_rooms(self) -> RoomPlan | None: ...

    @abstractmethod
    def save_pickups(self, plan: PickupPlan, team_names: dict[str, str]) -> None: ...

    @abstractmethod
    def load_pickups(self) -> PickupPlan | None: ...

    @abstractmethod
    def fill_coordinators(self, by_team: dict[str, str]) -> int:
        """Write a team's station coordinator into the Leaders tab where it is blank
        (people's entries are never overwritten). Returns rows filled."""


__all__ = ["Contact", "LogisticsData", "PlanStore", "RepositoryError"]
