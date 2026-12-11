"""Post-event settings."""

from pathlib import Path

from pydantic import Field

from hackpilot.core.config import CoreSettings
from hackpilot.core.paths import ARTIFACTS_DIR, SYNTHETIC_DIR


class PostEventSettings(CoreSettings):
    event_name: str = "HackPilot Hyderabad 2026"
    event_dates: str = "20-21 December 2026"
    certificate_signatory: str = "Organizing Committee, HackPilot"
    participants_tab: str = "Participants"
    teams_tab: str = "Teams"
    leaderboard_tab: str = "Leaderboard"
    # The Google Form linked to this tab collects feedback (fake mode: data/synthetic/).
    feedback_tab: str = "Feedback Responses"
    feedback_form_url: str = "https://forms.gle/your-feedback-form"
    feedback_reminder_hours: float = Field(default=48, gt=0)
    postevent_export_dir: Path = ARTIFACTS_DIR / "postevent"
    synthetic_dir: Path = SYNTHETIC_DIR
