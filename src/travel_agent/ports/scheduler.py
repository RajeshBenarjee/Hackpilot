from abc import ABC, abstractmethod
from collections.abc import Callable


class Scheduler(ABC):
    @abstractmethod
    def schedule_retry(
        self, row_id: str, delay_seconds: float, job: Callable[[str], object]
    ) -> None:
        """Run ``job(row_id)`` once after ``delay_seconds``."""

    @abstractmethod
    def shutdown(self) -> None:
        """Cancel pending jobs and release resources."""
