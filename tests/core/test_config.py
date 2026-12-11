import pytest

from hackpilot.arrival.config import ArrivalSettings
from hackpilot.core.config import CoreSettings, Mode, load_core_settings

CORE_FIELDS = {
    "mode",
    "log_level",
    "event_catalog_dir",
    "public_base_url",
    "google_sheet_id",
    "google_creds_path",
    "google_worksheet_name",
    "sheet_read_cache_seconds",
    "telegram_bot_token",
    "telegram_organizer_chat_id",
    "telegram_bot_username",
    "telegram_coordinator_chat_ids",
    "auto_approve",
    "proposals_tab",
    "audit_log_tab",
    "organizer_api_key",
    "nvidia_api_key",
    "llm_base_url",
    "llm_model",
    "smtp_host",
    "smtp_port",
    "smtp_username",
    "smtp_password",
    "smtp_sender",
    "smtp_starttls",
    "session_secret",
    "session_ttl_hours",
    "session_cookie_secure",
    "users_tab",
    "admin_email",
    "admin_password_hash",
    "bcrypt_rounds",
    "cors_origins",
    "web_base_url",
}


def test_core_settings_hold_only_shared_fields() -> None:
    assert set(CoreSettings.model_fields) == CORE_FIELDS


def test_feature_settings_extend_core_under_the_same_env_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODE", "live")
    monkeypatch.setenv("GOOGLE_SHEET_ID", "sheet-1")
    monkeypatch.setenv("MAX_ATTEMPTS", "5")  # arrival-only: ignored by core
    core = CoreSettings(_env_file=None)
    arrival = ArrivalSettings(_env_file=None)
    assert (core.mode, core.google_sheet_id) == (Mode.LIVE, "sheet-1")
    assert not hasattr(core, "max_attempts")
    assert (arrival.mode, arrival.google_sheet_id, arrival.max_attempts) == (
        Mode.LIVE,
        "sheet-1",
        5,
    )
    assert isinstance(arrival, CoreSettings)


def test_load_core_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    assert load_core_settings().log_level == "DEBUG"
