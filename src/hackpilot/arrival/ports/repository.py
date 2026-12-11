from abc import ABC, abstractmethod

from hackpilot.arrival.domain import TeamLeader


class StatusRepository(ABC):
    """Stores team leaders and their live travel status."""

    @abstractmethod
    def list_all(self) -> list[TeamLeader]:
        """Every leader, in storage order."""

    @abstractmethod
    def get_pending(self) -> list[TeamLeader]:
        """Leaders whose status is PENDING."""

    @abstractmethod
    def get(self, row_id: str) -> TeamLeader:
        """Return one leader. Raises ``LeaderNotFoundError`` if absent."""

    @abstractmethod
    def update(self, leader: TeamLeader) -> None:
        """Persist ``leader`` (matched by ``row_id``). Raises ``LeaderNotFoundError``."""
