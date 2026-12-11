from abc import ABC, abstractmethod


class Notifier(ABC):
    """Sends human-readable alerts."""

    @abstractmethod
    def notify_coordinator(self, coordinator: str, message: str) -> None:
        """Alert the pickup coordinator named ``coordinator``."""

    @abstractmethod
    def notify_organizer(self, message: str) -> None:
        """Escalate to the human organizer."""
