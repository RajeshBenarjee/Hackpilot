"""Application settings, read from environment / ``.env``.

Every secret is a ``SecretStr`` so it never appears in reprs or logs.
There is no module-level settings instance: call :func:`load_settings`.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Mode(StrEnum):
    FAKE = "fake"
    LIVE = "live"


class CallChannel(StrEnum):
    TELEGRAM_LINK = "telegram_link"  # free: Telegram message with a web-call link
    PHONE = "phone"  # paid: Vapi outbound PSTN call


class SpeechBackend(StrEnum):
    NEMOTRON = "nemotron"
    VAPI = "vapi"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    mode: Mode = Mode.FAKE
    log_level: str = "INFO"

    max_attempts: int = Field(default=2, ge=1)
    delay_threshold_min: int = Field(default=30, ge=1)
    retry_delay_seconds: float = Field(default=300, ge=0)
    # A call with no end-of-call report after this long is treated as FAILED.
    call_timeout_seconds: float = Field(default=900, gt=0)
    # Fake mode only: delay before a scripted call result is "delivered".
    fake_call_delay_seconds: float = Field(default=2, ge=0)

    public_base_url: str = ""

    vapi_api_key: SecretStr | None = None
    vapi_assistant_id: str = ""
    vapi_phone_number_id: str = ""
    vapi_webhook_secret: SecretStr | None = None
    # Public (client-side) key for the Vapi Web SDK on the /talk page.
    vapi_public_key: str = ""

    call_channel: CallChannel = CallChannel.TELEGRAM_LINK
    # telegram_link channel: talk links expire after this long (single conversation each).
    talk_link_ttl_seconds: float = Field(default=1800, gt=0)
    # telegram_link channel: no completed call this long after a link -> reminder / escalation.
    link_response_timeout_seconds: float = Field(default=600, gt=0)
    # Extra time granted once when a call is in progress at the response deadline.
    call_in_progress_grace_seconds: float = Field(default=900, gt=0)

    google_sheet_id: str = ""
    google_creds_path: Path = Path("creds.json")
    google_worksheet_name: str = "Leaders"

    telegram_bot_token: SecretStr | None = None
    telegram_organizer_chat_id: str = ""
    telegram_coordinator_chat_ids: dict[str, str] = Field(default_factory=dict)

    @field_validator("telegram_coordinator_chat_ids", mode="before")
    @classmethod
    def _chat_ids_as_text(cls, value: object) -> object:
        """Telegram chat ids are numeric; accept JSON numbers as well as strings."""
        if isinstance(value, dict):
            return {str(k): str(v) for k, v in value.items()}
        return value

    nvidia_api_key: SecretStr | None = None
    speech_backend: SpeechBackend = SpeechBackend.NEMOTRON


def load_settings() -> Settings:
    return Settings()
