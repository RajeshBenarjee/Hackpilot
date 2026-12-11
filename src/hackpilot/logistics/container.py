"""Logistics composition: Sheet adapters, services, proposal executors, delay re-planning."""

import logging
from dataclasses import dataclass
from pathlib import Path

from hackpilot.core.config import Mode
from hackpilot.core.events import EventBus, LeaderStatusChanged
from hackpilot.core.mail import Mailer
from hackpilot.core.ports import Notifier
from hackpilot.core.proposals import ProposalService
from hackpilot.core.sheets.csv_seed import seed_tab_from_csv
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.logistics.adapters.sheet_data import SheetLogisticsData, SheetPlanStore
from hackpilot.logistics.config import LogisticsSettings
from hackpilot.logistics.services import (
    PICKUPS_KIND,
    REPLAN_KIND,
    ROOMS_KIND,
    PickupService,
    RoomService,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LogisticsContainer:
    settings: LogisticsSettings
    data: SheetLogisticsData
    rooms: RoomService
    pickups: PickupService


def build_logistics(
    settings: LogisticsSettings,
    spreadsheet: Spreadsheet,
    proposals: ProposalService,
    *,
    mailer: Mailer,
    notifier: Notifier,
    events: EventBus | None = None,
    export_dir: Path | None = None,
) -> LogisticsContainer:
    tab = spreadsheet.worksheet
    if settings.mode is Mode.FAKE:
        for name, file in (
            (settings.rooms_tab, "rooms.csv"),
            (settings.vehicles_tab, "vehicles.csv"),
            (settings.coordinators_tab, "coordinators.csv"),
        ):
            seed_tab_from_csv(tab(name), settings.synthetic_dir / file)
    data = SheetLogisticsData(
        tab(settings.participants_tab),
        tab(settings.teams_tab),
        tab(settings.google_worksheet_name),
        tab(settings.rooms_tab),
        tab(settings.vehicles_tab),
        tab(settings.coordinators_tab),
    )
    store = SheetPlanStore(
        tab(settings.room_assignments_tab),
        tab(settings.pickups_tab),
        tab(settings.logistics_plans_tab),
        tab(settings.google_worksheet_name),
    )
    export = export_dir or settings.logistics_export_dir
    rooms = RoomService(
        data,
        store,
        proposals,
        mailer,
        notifier,
        event_name=settings.event_name,
        export_dir=export,
        time_limit_seconds=settings.solver_time_limit_seconds,
    )
    pickups = PickupService(
        data,
        store,
        proposals,
        mailer,
        notifier,
        event_name=settings.event_name,
        export_dir=export,
        window_minutes=settings.pickup_window_minutes,
        turnaround_minutes=settings.vehicle_turnaround_minutes,
        time_limit_seconds=settings.solver_time_limit_seconds,
    )
    proposals.register(ROOMS_KIND, rooms.execute)
    proposals.register(PICKUPS_KIND, pickups.execute)
    proposals.register(REPLAN_KIND, pickups.execute_replan)
    if events is not None and settings.replan_on_delay:
        events.subscribe(LeaderStatusChanged, pickups.on_status_changed)
    return LogisticsContainer(settings, data, rooms, pickups)
