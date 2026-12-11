"""Registration settings: ``CoreSettings`` plus tabs, team rules and cleaning knobs."""

from datetime import date
from pathlib import Path

from pydantic import Field

from hackpilot.core.config import CoreSettings
from hackpilot.core.paths import PROJECT_ROOT


class RegistrationSettings(CoreSettings):
    # Google Form response tab (the Form's default name is "Form Responses 1").
    form_responses_tab: str = "Form Responses 1"
    raw_registrations_tab: str = "RawRegistrations"
    participants_tab: str = "Participants"
    teams_tab: str = "Teams"

    team_size_min: int = Field(default=2, ge=1)
    team_size_max: int = Field(default=4, ge=1)
    phone_region: str = "IN"
    # rapidfuzz token_sort_ratio score (0-100) needed to standardise a college/city/station.
    fuzzy_match_threshold: int = Field(default=85, ge=0, le=100)
    # Date used for time-only arrival answers such as "9:30 AM".
    event_date: date | None = None
    # Canonical lists: colleges.csv, cities.csv, states.csv, stations.csv, tracks.csv, skills.csv
    catalog_dir: Path = PROJECT_ROOT / "data" / "catalogs"
    # Re-sync team leaders into the Leaders tab after every ingest.
    auto_sync_leaders: bool = True
