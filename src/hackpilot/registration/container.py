"""Composition for the registration feature (adapters chosen here only)."""

import csv
from dataclasses import dataclass
from pathlib import Path

from hackpilot.core.config import Mode
from hackpilot.core.events import EventPublisher
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.registration.adapters.catalog_csv import load_catalogs, station_modes
from hackpilot.registration.adapters.sheet_stores import (
    SheetFormSource,
    SheetLeaderBoard,
    SheetParticipantStore,
    SheetRawRegistrationStore,
)
from hackpilot.registration.config import RegistrationSettings
from hackpilot.registration.domain import Catalogs, CleaningRules
from hackpilot.registration.services import (
    AnalyticsService,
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
    table = SheetTable(worksheet, ())
    if table.header() or not csv_path.exists():
        return 0
    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = [dict(r) for r in reader]
        header = list(reader.fieldnames or [])
    SheetTable(worksheet, header).append(rows)
    return len(rows)


def build_registration(
    settings: RegistrationSettings,
    spreadsheet: Spreadsheet,
    *,
    events: EventPublisher | None = None,
    catalogs: Catalogs | None = None,
    fake_form_csv: Path = FAKE_FORM_CSV,
) -> RegistrationContainer:
    form_tab = spreadsheet.worksheet(settings.form_responses_tab)
    if settings.mode is Mode.FAKE:
        seed_form_tab(form_tab, fake_form_csv)
    catalogs = catalogs or load_catalogs(settings.catalog_dir)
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
        SheetFormSource(form_tab),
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
    )
