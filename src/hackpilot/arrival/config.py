"""Arrival-confirmation settings: ``CoreSettings`` plus the calling knobs."""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr

from hackpilot.core.config import CoreSettings
from hackpilot.core.paths import SYNTHETIC_DIR


class CallChannel(StrEnum):
    TELEGRAM_LINK = "telegram_link"  # free: Telegram message with a web-call link
    PHONE = "phone"  # paid: Vapi outbound PSTN call


class SpeechBackend(StrEnum):
    NEMOTRON = "nemotron"
    VAPI = "vapi"


class ArrivalSettings(CoreSettings):
    max_attempts: int = Field(default=2, ge=1)
    delay_threshold_min: int = Field(default=30, ge=1)
    retry_delay_seconds: float = Field(default=300, ge=0)
    # A call with no end-of-call report after this long is treated as FAILED.
    call_timeout_seconds: float = Field(default=900, gt=0)
    # Fake mode only: delay before a scripted call result is "delivered".
    fake_call_delay_seconds: float = Field(default=2, ge=0)
    # Fake mode: scripted call outcomes per team (written by ``python -m hackpilot.seed``).
    # Missing file (or unset) -> the built-in demo scenarios, in Sheet order.
    fake_arrivals_csv: Path | None = SYNTHETIC_DIR / "arrivals.csv"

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

    speech_backend: SpeechBackend = SpeechBackend.NEMOTRON


def load_settings() -> ArrivalSettings:
    return ArrivalSettings()
