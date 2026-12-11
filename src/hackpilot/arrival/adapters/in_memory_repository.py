import threading
from collections.abc import Iterable

from hackpilot.arrival.domain import TeamLeader, TravelStatus
from hackpilot.arrival.ports import LeaderNotFoundError, RepositoryError, StatusRepository


class InMemoryRepository(StatusRepository):
    """Thread-safe, process-local store. Used in fake mode and tests."""

    def __init__(self, leaders: Iterable[TeamLeader] = ()) -> None:
        self._lock = threading.Lock()
        self._leaders: dict[str, TeamLeader] = {}
        for leader in leaders:
            if leader.row_id in self._leaders:
                raise RepositoryError(f"Duplicate row_id {leader.row_id!r}")
            self._leaders[leader.row_id] = leader

    def list_all(self) -> list[TeamLeader]:
        with self._lock:
            return list(self._leaders.values())

    def get_pending(self) -> list[TeamLeader]:
        return [leader for leader in self.list_all() if leader.status is TravelStatus.PENDING]

    def get(self, row_id: str) -> TeamLeader:
        with self._lock:
            try:
                return self._leaders[row_id]
            except KeyError:
                raise LeaderNotFoundError(f"No leader with row_id {row_id!r}") from None

    def update(self, leader: TeamLeader) -> None:
        with self._lock:
            if leader.row_id not in self._leaders:
                raise LeaderNotFoundError(f"No leader with row_id {leader.row_id!r}")
            self._leaders[leader.row_id] = leader
