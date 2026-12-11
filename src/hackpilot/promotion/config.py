"""Promotion settings: ``CoreSettings`` plus form link, tabs and publishing channels."""

from pathlib import Path

from pydantic import Field, SecretStr

from hackpilot.core.config import CoreSettings
from hackpilot.core.paths import PROJECT_ROOT


class PromotionSettings(CoreSettings):
    # The public registration form; every post links here with its own UTM tags.
    registration_form_url: str = "https://forms.gle/your-registration-form"
    # Google Forms drop ?utm_* parameters. Add a short-answer question ("How did you
    # hear about us?") and put its pre-fill id here (entry.123456789): links then
    # pre-fill it with the UTM tags, which registration reads into `source`.
    registration_form_prefill_field: str = ""

    # Registration's tab (same env var PARTICIPANTS_TAB); only `source` is read.
    participants_tab: str = "Participants"
    promotion_plans_tab: str = "PromotionPlans"
    promotion_posts_tab: str = "PromotionPosts"
    # Export files (Instagram/LinkedIn/WhatsApp text, posters). Git-ignored.
    promotion_export_dir: Path = PROJECT_ROOT / "artifacts" / "promotion"
    promotion_posters: bool = True

    # Telegram channel the bot posts to (@channelname or -100... id); bot must be admin.
    promotion_telegram_channel: str = ""
    # Email: one message per post, list members in Bcc.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_sender: str = ""
    smtp_starttls: bool = True
    promotion_email_recipients: list[str] = Field(default_factory=list)

    # Run the sign-ups-per-source strategy review every day (proposals only).
    promotion_daily_review: bool = False
