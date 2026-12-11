from pathlib import Path

import pytest

from hackpilot.app import AppSettings
from hackpilot.arrival.config import ArrivalSettings, SpeechBackend
from hackpilot.arrival.container import build_policy
from hackpilot.core.config import Mode

SECRET = "sk-super-secret-value-123"


def make(**kwargs: object) -> ArrivalSettings:
    return ArrivalSettings(_env_file=None, **kwargs)  # type: ignore[arg-type]


def test_defaults_are_fake_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("MODE", "MAX_ATTEMPTS", "DELAY_THRESHOLD_MIN", "SPEECH_BACKEND"):
        monkeypatch.delenv(var, raising=False)
    s = make()
    assert s.mode is Mode.FAKE
    assert (s.max_attempts, s.delay_threshold_min, s.retry_delay_seconds) == (2, 30, 300)
    assert s.speech_backend is SpeechBackend.NEMOTRON


def test_secrets_never_leak_in_repr_or_dump() -> None:
    s = make(
        vapi_api_key=SECRET,
        vapi_webhook_secret=SECRET,
        telegram_bot_token=SECRET,
        nvidia_api_key=SECRET,
    )
    assert SECRET not in repr(s)
    assert SECRET not in str(s)
    assert SECRET not in s.model_dump_json()
    assert s.vapi_api_key is not None
    assert s.vapi_api_key.get_secret_value() == SECRET


def test_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODE", "live")
    monkeypatch.setenv("MAX_ATTEMPTS", "3")
    monkeypatch.setenv("TELEGRAM_COORDINATOR_CHAT_IDS", '{"Coordinator One": "111"}')
    s = make()
    assert s.mode is Mode.LIVE
    assert s.max_attempts == 3
    assert s.telegram_coordinator_chat_ids == {"Coordinator One": "111"}


def test_env_example_lists_every_setting() -> None:
    example = Path(__file__).resolve().parents[3] / ".env.example"
    keys = {
        line.split("=", 1)[0].strip()
        for line in example.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    assert {name.upper() for name in AppSettings.model_fields} == keys


def test_build_policy_uses_settings() -> None:
    policy = build_policy(make(max_attempts=4, delay_threshold_min=15))
    assert (policy.max_attempts, policy.delay_threshold_min) == (4, 15)


def test_copied_env_example_loads_with_blank_secrets_as_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in AppSettings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    example = Path(__file__).resolve().parents[3] / ".env.example"
    s = ArrivalSettings(_env_file=example)
    assert s.mode is Mode.FAKE
    assert s.vapi_api_key is None
    assert s.vapi_webhook_secret is None
    assert s.telegram_bot_token is None
    assert s.nvidia_api_key is None
    assert s.telegram_coordinator_chat_ids == {}


def test_numeric_coordinator_chat_ids_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_COORDINATOR_CHAT_IDS", '{"Coordinator One": 111, "Two": -1002}')
    assert make().telegram_coordinator_chat_ids == {"Coordinator One": "111", "Two": "-1002"}
