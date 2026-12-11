from pathlib import Path

import pytest

from travel_agent.adapters.console_notifier import ConsoleNotifier
from travel_agent.adapters.in_memory_repository import InMemoryRepository
from travel_agent.adapters.telegram_notifier import TelegramNotifier
from travel_agent.config import Mode, Settings
from travel_agent.container import (
    build_notifier,
    build_repository,
    build_sheet_repository,
    build_telegram_notifier,
)
from travel_agent.data_gen.export import build_sheet_rows, write_sheet_csv
from travel_agent.ports import NotifierError, RepositoryError


def settings(**kwargs: object) -> Settings:
    return Settings(_env_file=None, **kwargs)  # type: ignore[arg-type]


def test_fake_mode_uses_in_memory_and_console(tmp_path: Path) -> None:
    csv_path = tmp_path / "leaders.csv"
    record: dict[str, object] = {
        "phone": "9000000001",
        "group_name": "G",
        "leader_name": "A B",
        "mode": "train",
        "station": "S",
        "expected_arrival": "2026-12-20 09:30",
        "coordinator": "C",
        "status": "PENDING",
        "reached": "no",
        "attempts": 0,
    }
    write_sheet_csv(build_sheet_rows([record]), csv_path)
    repo = build_repository(settings(mode=Mode.FAKE), fake_data=csv_path)
    assert isinstance(repo, InMemoryRepository) and len(repo.get_pending()) == 1
    assert isinstance(build_notifier(settings(mode=Mode.FAKE)), ConsoleNotifier)


def test_live_telegram_requires_token() -> None:
    with pytest.raises(NotifierError):
        build_notifier(settings(mode=Mode.LIVE))


def test_live_telegram_built_when_configured() -> None:
    n = build_telegram_notifier(
        settings(telegram_bot_token="123456:abc", telegram_organizer_chat_id="1")
    )
    assert isinstance(n, TelegramNotifier)


def test_live_sheet_requires_id() -> None:
    with pytest.raises(RepositoryError, match="GOOGLE_SHEET_ID"):
        build_sheet_repository(settings(mode=Mode.LIVE))


def test_live_sheet_bad_creds_path(tmp_path: Path) -> None:
    with pytest.raises(RepositoryError, match="Cannot open"):
        build_repository(
            settings(mode=Mode.LIVE, google_sheet_id="x", google_creds_path=tmp_path / "none.json")
        )
