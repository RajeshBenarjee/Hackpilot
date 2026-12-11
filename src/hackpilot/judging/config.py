"""Judging settings: ``CoreSettings`` plus tabs, rooms and the slot grid."""

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import Field

from hackpilot.core.catalog import CATALOG_DIR
from hackpilot.core.config import CoreSettings
from hackpilot.core.paths import ARTIFACTS_DIR, SYNTHETIC_DIR


class JudgingSettings(CoreSettings):
    event_name: str = "HackPilot Hyderabad 2026"
    participants_tab: str = "Participants"
    teams_tab: str = "Teams"
    judges_tab: str = "Judges"
    judging_plans_tab: str = "JudgingPlans"
    judging_schedule_tab: str = "JudgingSchedule"
    score_links_tab: str = "ScoreLinks"
    scores_tab: str = "Scores"
    leaderboard_tab: str = "Leaderboard"
    # Fake mode only: how simulated judges score (data/synthetic/).
    judge_styles_tab: str = "JudgeStyles"
    team_strengths_tab: str = "TeamStrengths"
    synthetic_dir: Path = SYNTHETIC_DIR
    judging_export_dir: Path = ARTIFACTS_DIR / "judging"

    judging_rooms: list[str] = Field(default_factory=lambda: ["Hall A", "Hall B", "Hall C"])
    judges_per_room: int = Field(default=4, ge=1)
    judging_start: datetime = datetime.fromisoformat("2026-12-21T10:00:00+05:30")
    slot_minutes: int = Field(default=15, ge=1)
    buffer_minutes: int = Field(default=5, ge=0)
    # CP-SAT deterministic time units (about 2-3 s of wall-clock each).
    judging_time_limit_seconds: float = Field(default=4.0, gt=0)
    score_link_ttl_hours: float = Field(default=24, gt=0)
    # First tie-break for equal normalised scores (then judge agreement, then the
    # earlier submission). One of: innovation, technical, impact, presentation.
    judging_main_criterion: Literal["innovation", "technical", "impact", "presentation"] = (
        "innovation"
    )
    # Conflict of interest: colleges are matched like registration does (same catalog,
    # same FUZZY_MATCH_THRESHOLD), so "IIT-H" counts as "IIT Hyderabad".
    catalog_dir: Path = CATALOG_DIR
    fuzzy_match_threshold: int = Field(default=85, ge=0, le=100)
