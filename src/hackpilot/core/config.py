"""Shared settings, read from environment / ``.env``.

``CoreSettings`` holds what every feature needs (mode, logging, Google Sheet,
Telegram, public URL, proposals, LLM, organizer key). Each feature subclasses it with its own fields
(e.g. ``hackpilot.arrival.config.ArrivalSettings``), so one ``.env`` feeds all
of them under the same variable names.

Every secret is a ``SecretStr`` so it never appears in reprs or logs.
There is no module-level settings instance: call a ``load_*`` function.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from hackpilot.core.paths import PROJECT_ROOT


class Mode(StrEnum):
    FAKE = "fake"
    LIVE = "live"


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    mode: Mode = Mode.FAKE
    log_level: str = "INFO"

    # An event's own catalog additions (colleges.csv, cities.csv, ... in the same format as
    # data/catalogs), merged over the built-in lists. Relative paths start at the project.
    event_catalog_dir: Path | None = None

    # Public https URL of this server (tunnel), used for links and webhooks.
    public_base_url: str = ""

    google_sheet_id: str = ""
    google_creds_path: Path = Path("creds.json")
    google_worksheet_name: str = "Leaders"
    # Live mode: keep each tab's rows this many seconds between reads (0 = always read).
    # Keeps busy portal pages under Google's ~60 reads/minute; writes clear it at once.
    sheet_read_cache_seconds: float = Field(default=5, ge=0, le=60)

    telegram_bot_token: SecretStr | None = None
    telegram_organizer_chat_id: str = ""
    # Bot @username without the @, for registration invites (https://t.me/<username>).
    telegram_bot_username: str = ""
    telegram_coordinator_chat_ids: dict[str, str] = Field(default_factory=dict)

    @field_validator("event_catalog_dir")
    @classmethod
    def _from_project_root(cls, value: Path | None) -> Path | None:
        return value if value is None or value.is_absolute() else PROJECT_ROOT / value

    @field_validator("telegram_coordinator_chat_ids", mode="before")
    @classmethod
    def _chat_ids_as_text(cls, value: object) -> object:
        """Telegram chat ids are numeric; accept JSON numbers as well as strings."""
        if isinstance(value, dict):
            return {str(k): str(v) for k, v in value.items()}
        return value

    # Human-in-the-loop: proposals execute only after approval unless this is true.
    auto_approve: bool = False
    proposals_tab: str = "Proposals"
    audit_log_tab: str = "AuditLog"
    # Required by organizer endpoints in live mode (header X-Organizer-Key).
    organizer_api_key: SecretStr | None = None

    # NVIDIA (build.nvidia.com): LLM via NIM; arrival also uses it for speech.
    nvidia_api_key: SecretStr | None = None
    llm_base_url: str = "https://integrate.api.nvidia.com/v1"
    llm_model: str = "nvidia/llama-3.3-nemotron-super-49b-v1"

    # Outgoing email (live mode). Fake mode writes .eml files to the outbox instead.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_sender: str = ""
    smtp_starttls: bool = True

    # Web portal sign-in (``web/``). Live mode needs SESSION_SECRET (32+ characters);
    # fake mode makes a random one per run. Users: the USERS_TAB Sheet tab (email, name,
    # role, password_hash, station, judge_id) plus ADMIN_EMAIL / ADMIN_PASSWORD_HASH.
    # Hashes: uv run python scripts/hash_password.py
    session_secret: SecretStr | None = None
    session_ttl_hours: float = Field(default=12, gt=0, le=24 * 14)
    # Secure cookies (https only). Empty = on in live mode, off in fake mode.
    session_cookie_secure: bool | None = None
    users_tab: str = "Users"
    admin_email: str = ""
    admin_password_hash: SecretStr | None = None
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)
    # Browser origins allowed to call the API with cookies (the Vite dev server).
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    # Public URL of the web portal; when set, emailed links open the portal pages.
    web_base_url: str = ""


def load_core_settings() -> CoreSettings:
    return CoreSettings()
