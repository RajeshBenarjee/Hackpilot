"""Use case: keep the shared Leaders tab in step with Teams + Participants."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from hackpilot.core.events import EventPublisher, InMemoryEventBus, LeadersSynced
from hackpilot.registration.domain.leaders import LeaderRow, SkippedTeam, leader_rows
from hackpilot.registration.ports import BoardSyncResult, LeaderBoard, ParticipantStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LeaderPlan:
    rows: tuple[LeaderRow, ...]
    skipped: tuple[SkippedTeam, ...]


@dataclass(frozen=True, slots=True)
class LeaderSyncOutcome:
    result: BoardSyncResult
    skipped: tuple[SkippedTeam, ...]


class LeaderSyncService:
    """Idempotent: re-running updates existing rows and never duplicates them."""

    def __init__(
        self,
        store: ParticipantStore,
        board: LeaderBoard,
        station_modes: Mapping[str, str],
        *,
        events: EventPublisher | None = None,
    ) -> None:
        self._store = store
        self._board = board
        self._modes = dict(station_modes)
        self._events = events or InMemoryEventBus()

    def plan(self) -> LeaderPlan:
        rows, skipped = leader_rows(self._store.participants(), self._store.teams(), self._modes)
        return LeaderPlan(tuple(rows), tuple(skipped))

    def sync(self) -> LeaderSyncOutcome:
        plan = self.plan()
        result = self._board.upsert(plan.rows)
        logger.info(
            "Leaders synced",
            extra={
                "inserted": result.inserted,
                "updated": result.updated,
                "unchanged": result.unchanged,
                "skipped": [s.team_id for s in plan.skipped],
                "conflicts": [team_id for team_id, _ in result.conflicts],
            },
        )
        self._events.publish(LeadersSynced(inserted=result.inserted, updated=result.updated))
        return LeaderSyncOutcome(result, plan.skipped)
