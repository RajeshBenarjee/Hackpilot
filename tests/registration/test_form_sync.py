"""Live Google Form sync: the response tab is found (never created) and pulled on a timer."""

import logging
from datetime import UTC, datetime

import pytest

from hackpilot.core.config import Mode
from hackpilot.core.manual_scheduler import ManualScheduler
from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
from hackpilot.core.sheets.worksheet import column_letter
from hackpilot.registration.adapters.sheet_stores import LinkedFormSource
from hackpilot.registration.config import RegistrationSettings
from hackpilot.registration.container import build_registration
from hackpilot.registration.domain import (
    CleaningReport,
    FormNotLinkedError,
    RegistrationClosedError,
)
from hackpilot.registration.services import FormSyncService, IngestResult
from tests.registration.helpers import row

FORM_TAB = "Form Responses 1"


def form_sheet(*rows: dict[str, str], title: str = FORM_TAB) -> InMemorySpreadsheet:
    header = list(rows[0]) if rows else ["Timestamp"]
    return InMemorySpreadsheet({title: [header, *[list(r.values()) for r in rows]]})


def test_linked_form_without_the_tab_says_how_to_link_and_creates_nothing() -> None:
    sheet = InMemorySpreadsheet({"Leaders": [["row_id"]]})
    with pytest.raises(FormNotLinkedError, match="Link the Google Form"):
        LinkedFormSource(sheet, FORM_TAB).fetch()
    assert sheet.titles() == ["Leaders"]


def test_linked_form_names_the_response_tab_google_actually_made() -> None:
    sheet = form_sheet(row(), title="Form Responses 2")
    with pytest.raises(FormNotLinkedError, match="'Form Responses 2': set FORM_RESPONSES_TAB"):
        LinkedFormSource(sheet, FORM_TAB).fetch()


def test_linked_form_reads_a_tab_that_appears_after_startup() -> None:
    sheet = InMemorySpreadsheet()
    source = LinkedFormSource(sheet, FORM_TAB)
    with pytest.raises(FormNotLinkedError):
        source.fetch()
    answer_row = row()
    sheet.worksheet(FORM_TAB).update(
        range_name=f"A1:{column_letter(len(answer_row) - 1)}2",
        values=[list(answer_row), list(answer_row.values())],
        value_input_option="RAW",
    )
    [answer] = source.fetch()
    assert answer.origin == "form" and answer.data["Full Name"] == "asha rao"


def live_settings(**kw: object) -> RegistrationSettings:
    return RegistrationSettings(_env_file=None, mode=Mode.LIVE, **kw)  # type: ignore[arg-type]


def test_live_container_leaves_the_form_tab_to_google() -> None:
    sheet = InMemorySpreadsheet()
    reg = build_registration(live_settings(), sheet, scheduler=ManualScheduler())
    assert FORM_TAB not in sheet.titles()
    with pytest.raises(FormNotLinkedError):
        reg.form_sync.pull()
    assert reg.form_sync.status().ok is False


def test_live_container_pulls_on_its_timer_and_stops_on_close() -> None:
    sheet = form_sheet(row())
    scheduler = ManualScheduler()
    reg = build_registration(live_settings(form_sync_seconds=300), sheet, scheduler=scheduler)
    reg.start()
    scheduler.advance(1)
    status = reg.form_sync.status()
    assert status.ok and status.new == 1 and status.participants == 1
    assert scheduler.pending() == 1
    reg.close()
    assert scheduler.pending() == 0


def result(new: int) -> IngestResult:
    return IngestResult(received=new, new=new, report=CleaningReport(new, 7, 2, (), (), {}, {}, {}))


class Ingest:
    """Fails with each queued error, then succeeds."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    def __call__(self) -> IngestResult:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return result(3)


def clock() -> datetime:
    return datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def test_timer_records_failures_logs_each_change_once_and_keeps_going(
    caplog: pytest.LogCaptureFixture,
) -> None:
    ingest = Ingest(
        FormNotLinkedError("no tab"),
        FormNotLinkedError("no tab"),
        RepositoryError("quota"),
        RegistrationClosedError("purged"),
    )
    sync = FormSyncService(ingest, 60, clock=clock)
    assert sync.status().at == "" and sync.status().interval_seconds == 60
    scheduler = ManualScheduler()
    with caplog.at_level(logging.INFO, logger="hackpilot.registration.services.form_sync"):
        sync.start(scheduler)
        scheduler.advance(1)
        assert sync.status().error == "no tab" and not sync.status().ok
        scheduler.advance(60)
        scheduler.advance(60)
        assert sync.status().error == "quota"
        scheduler.advance(60)
        assert sync.status().error == "purged"
        scheduler.advance(60)
    status = sync.status()
    assert status.ok and status.new == 3 and status.participants == 7 and status.error == ""
    assert status.at == "2026-12-01T09:00:00+00:00"
    failures = [r for r in caplog.records if r.getMessage() == "Form sync failed"]
    assert len(failures) == 3  # "no tab" twice is logged once
    assert [r.getMessage() for r in caplog.records].count("Form synced") == 1
    sync.stop()
    scheduler.advance(600)
    assert ingest.calls == 5


def test_pull_raises_for_the_button_and_zero_interval_means_no_timer() -> None:
    sync = FormSyncService(Ingest(FormNotLinkedError("no tab")), 0)
    with pytest.raises(FormNotLinkedError):
        sync.pull()
    assert sync.run_once().ok
    scheduler = ManualScheduler()
    sync.start(scheduler)
    assert scheduler.pending() == 0


def test_a_quiet_successful_pull_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    sync = FormSyncService(lambda: result(0), 60)
    with caplog.at_level(logging.INFO, logger="hackpilot.registration.services.form_sync"):
        sync.run_once()
    assert not [r for r in caplog.records if r.getMessage() == "Form synced"]
