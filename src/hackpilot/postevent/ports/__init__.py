"""Post-event ports."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from hackpilot.postevent.domain import Recipient


class PostEventData(ABC):
    @abstractmethod
    def recipients(self) -> list[Recipient]: ...

    @abstractmethod
    def feedback_rows(self) -> list[dict[str, str]]: ...

    @abstractmethod
    def leaderboard(self) -> list[dict[str, str]]: ...

    @abstractmethod
    def registration_stats(self) -> dict[str, Any]: ...

    @abstractmethod
    def arrival_statuses(self) -> dict[str, int]: ...


class CertificateRenderer(ABC):
    @abstractmethod
    def render(self, recipient: Recipient, path: Path) -> Path: ...


class ReportRenderer(ABC):
    @abstractmethod
    def render(self, markdown: str, path: Path) -> Path: ...
