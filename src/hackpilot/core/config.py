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


class Mode(StrEnum):
    FAKE = "fake"
    LIVE = "live"


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    mode: Mode = Mode.FAKE
    log_level: str = "INFO"

    # Public https URL of this server (tunnel), used for links and webhooks.
    public_base_url: str = ""

    google_sheet_id: str = ""
    google_creds_path: Path = Path("creds.json")
    google_worksheet_name: str = "Leaders"

    telegram_bot_token: SecretStr | None = None
    telegram_organizer_chat_id: str = ""
    # Bot @username without the @, for registration invites (https://t.me/<username>).
    telegram_bot_username: str = ""
    telegram_coordinator_chat_ids: dict[str, str] = Field(default_factory=dict)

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


def load_core_settings() -> CoreSettings:
    return CoreSettings()
