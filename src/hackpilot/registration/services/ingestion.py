"""Use case: ingest raw sign-ups (form tab or CSV upload), then clean everything."""

import logging
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from hackpilot.core.events import EventPublisher, InMemoryEventBus, RegistrationsUpdated
from hackpilot.registration.domain import (
    Catalogs,
    CleaningReport,
    CleaningResult,
    CleaningRules,
    Participant,
    RawRegistration,
    RegistrationClosedError,
    Team,
    clean,
)
from hackpilot.registration.domain.upload import parse_upload
from hackpilot.registration.ports import (
    FormResponseSource,
    ParticipantStore,
    RawRegistrationStore,
)

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class IngestResult:
    received: int
    new: int
    report: CleaningReport


class RegistrationService:
    """Raw rows are appended untouched; Participants/Teams are rebuilt from all of them.

    Cleaning is deterministic, so rebuilding from the raw rows gives the same
    ids every time (see :mod:`hackpilot.registration.domain.cleaning`).
    """

    def __init__(
        self,
        raw_store: RawRegistrationStore,
        form_source: FormResponseSource,
        store: ParticipantStore,
        catalogs: Catalogs,
        rules: CleaningRules,
        *,
        events: EventPublisher | None = None,
        after_clean: Callable[[CleaningResult], object] | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._raw = raw_store
        self._form = form_source
        self._store = store
        self._catalogs = catalogs
        self._rules = rules
        self._events = events or InMemoryEventBus()
        self._after_clean = after_clean
        self._clock = clock
        self._lock = threading.Lock()
        self._last: CleaningReport | None = None

    def ingest_form(self) -> IngestResult:
        return self._ingest(self._form.fetch())

    def ingest_upload(self, csv_text: str) -> IngestResult:
        """Raises ``UploadError`` for a CSV without a header row."""
        return self._ingest(parse_upload(csv_text, self._clock().isoformat()))

    def rebuild(self) -> CleaningResult:
        with self._lock:
            if self._raw.purged_at():
                return self._from_store()
            return self._rebuild(new=0)

    def purge_raw(self, payload: Mapping[str, Any] | None = None) -> str:
        """Proposal executor: delete the raw rows; Participants and Teams stay."""
        with self._lock:
            if self._raw.purged_at():
                return f"Already purged at {self._raw.purged_at()}"
            if self._last is None:
                self._last = self._rebuild(new=0).report
            count = self._raw.purge(self._clock().isoformat())
        logger.info("Raw registrations purged", extra={"rows": count})
        return (
            f"Deleted {count} raw registration rows; Participants and Teams kept. "
            "Also delete the responses in the Google Form itself."
        )

    def _from_store(self) -> CleaningResult:
        participants = tuple(self._store.participants())
        teams = tuple(self._store.teams())
        if self._last is None:
            self._last = CleaningReport(0, len(participants), len(teams), (), (), {}, {}, {})
        return CleaningResult(participants, teams, self._last)

    def report(self) -> CleaningReport:
        """The latest cleaning report (cleans the stored raw rows if none yet)."""
        if self._last is None:
            self.rebuild()
        assert self._last is not None
        return self._last

    def participants(self) -> list[Participant]:
        return self._store.participants()

    def teams(self) -> list[Team]:
        return self._store.teams()

    def _ingest(self, rows: list[RawRegistration]) -> IngestResult:
        with self._lock:
            if self._raw.purged_at():
                raise RegistrationClosedError(
                    "Raw registrations were purged after the event; registration is closed"
                )
            new = self._raw.append_raw(rows)
            result = self._rebuild(new)
        return IngestResult(received=len(rows), new=new, report=result.report)

    def _rebuild(self, new: int) -> CleaningResult:
        result = clean(self._raw.list_raw(), self._catalogs, self._rules)
        self._store.save(result.participants, result.teams)
        self._last = result.report
        logger.info(
            "Registrations cleaned",
            extra={
                "new_raw_rows": new,
                "participants": result.report.participants,
                "teams": result.report.teams,
                "rejected": len(result.report.rejected),
                "merged": len(result.report.merges),
            },
        )
        self._events.publish(
            RegistrationsUpdated(
                new_raw_rows=new,
                participants=result.report.participants,
                teams=result.report.teams,
                rejected=len(result.report.rejected),
            )
        )
        if self._after_clean is not None:
            self._after_clean(result)
        return result
