"""Logistics settings: ``CoreSettings`` plus tabs and planning knobs."""

from pathlib import Path

from pydantic import Field

from hackpilot.core.config import CoreSettings
from hackpilot.core.paths import ARTIFACTS_DIR, SYNTHETIC_DIR


class LogisticsSettings(CoreSettings):
    event_name: str = "HackPilot Hyderabad 2026"
    # Shared tabs written by registration (read-only here).
    participants_tab: str = "Participants"
    teams_tab: str = "Teams"
    # Inputs organizers maintain (fake mode: loaded from data/synthetic/).
    rooms_tab: str = "Rooms"
    vehicles_tab: str = "Vehicles"
    coordinators_tab: str = "Coordinators"
    # Outputs.
    room_assignments_tab: str = "RoomAssignments"
    pickups_tab: str = "Pickups"
    logistics_plans_tab: str = "LogisticsPlans"
    logistics_export_dir: Path = ARTIFACTS_DIR / "logistics"
    synthetic_dir: Path = SYNTHETIC_DIR

    pickup_window_minutes: int = Field(default=30, ge=5, le=180)
    vehicle_turnaround_minutes: int = Field(default=90, ge=0)
    solver_time_limit_seconds: float = Field(default=10.0, gt=0)
    # Re-plan pickups when arrival reports a delay (the change is still a Proposal).
    replan_on_delay: bool = True
