"""Composition for the registration feature (adapters chosen here only)."""

from dataclasses import dataclass
from pathlib import Path

from hackpilot.core.config import Mode
from hackpilot.core.events import EventPublisher
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.ports import Scheduler
from hackpilot.core.sheets.csv_seed import seed_tab_from_csv
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.core.threading_scheduler import ThreadingScheduler
from hackpilot.registration.adapters.catalog_csv import load_catalogs, station_modes
from hackpilot.registration.adapters.sheet_stores import (
    LinkedFormSource,
    SheetFormSource,
    SheetLeaderBoard,
    SheetParticipantStore,
    SheetRawRegistrationStore,
)
from hackpilot.registration.config import RegistrationSettings
from hackpilot.registration.domain import Catalogs, CleaningRules
from hackpilot.registration.ports import FormResponseSource
from hackpilot.registration.services import (
    AnalyticsService,
    FormSyncService,
    LeaderSyncService,
    RegistrationService,
)

FAKE_FORM_CSV = PROJECT_ROOT / "data" / "registrations_raw.csv"


@dataclass(frozen=True)
class RegistrationContainer:
    settings: RegistrationSettings
    registrations: RegistrationService
    leader_sync: LeaderSyncService
    analytics: AnalyticsService
    form_sync: FormSyncService
    scheduler: Scheduler

    def start(self) -> None:
        """App startup: begin pulling Form answers if FORM_SYNC_SECONDS > 0."""
        self.form_sync.start(self.scheduler)

    def close(self) -> None:
        self.form_sync.stop()
        self.scheduler.shutdown()


def cleaning_rules(settings: RegistrationSettings) -> CleaningRules:
    return CleaningRules(
        team_size_min=settings.team_size_min,
        team_size_max=settings.team_size_max,
        phone_region=settings.phone_region,
        fuzzy_threshold=settings.fuzzy_match_threshold,
        event_date=settings.event_date,
    )


def seed_form_tab(worksheet: Worksheet, csv_path: Path) -> int:
    """Fake mode: fill an empty form tab from a CSV (header row kept). Returns rows added."""
    return seed_tab_from_csv(worksheet, csv_path)


def build_registration(
    settings: RegistrationSettings,
    spreadsheet: Spreadsheet,
    *,
    events: EventPublisher | None = None,
    catalogs: Catalogs | None = None,
    fake_form_csv: Path = FAKE_FORM_CSV,
    scheduler: Scheduler | None = None,
) -> RegistrationContainer:
    form: FormResponseSource
    if settings.mode is Mode.FAKE:
        form_tab = spreadsheet.worksheet(settings.form_responses_tab)
        seed_form_tab(form_tab, fake_form_csv)
        form = SheetFormSource(form_tab)
    else:  # never create the tab: the linked Form must own the name
        form = LinkedFormSource(spreadsheet, settings.form_responses_tab)
    catalogs = catalogs or load_catalogs(settings.catalog_dir, settings.event_catalog_dir)
    store = SheetParticipantStore(
        spreadsheet.worksheet(settings.participants_tab),
        spreadsheet.worksheet(settings.teams_tab),
    )
    leader_sync = LeaderSyncService(
        store,
        SheetLeaderBoard(spreadsheet.worksheet(settings.google_worksheet_name)),
        station_modes(catalogs),
        events=events,
    )
    registrations = RegistrationService(
        SheetRawRegistrationStore(spreadsheet.worksheet(settings.raw_registrations_tab)),
        form,
        store,
        catalogs,
        cleaning_rules(settings),
        events=events,
        after_clean=(lambda _result: leader_sync.sync()) if settings.auto_sync_leaders else None,
    )
    return RegistrationContainer(
        settings=settings,
        registrations=registrations,
        leader_sync=leader_sync,
        analytics=AnalyticsService(store, registrations.report),
        form_sync=FormSyncService(registrations.ingest_form, settings.form_sync_seconds),
        scheduler=scheduler or ThreadingScheduler(),
    )
