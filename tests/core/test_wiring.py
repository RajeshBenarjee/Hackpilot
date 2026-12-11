from typing import Any

import gspread
import pytest

from hackpilot.core import wiring
from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.llm import FakeLLM, NimLLM, UnconfiguredLLM
from hackpilot.core.ports import LLMError, RepositoryError
from hackpilot.core.sheets.gspread_worksheet import GspreadWorksheet
from hackpilot.core.sheets.retry_http import RetryingHTTPClient
from hackpilot.core.sheets.spreadsheet import GspreadSpreadsheet, InMemorySpreadsheet


def live(**kwargs: Any) -> CoreSettings:
    return CoreSettings(_env_file=None, mode=Mode.LIVE, **kwargs)


class Book:
    def worksheet(self, title: str) -> object:
        if title != "Leaders":
            raise gspread.WorksheetNotFound(title)
        return object()


class Client:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail

    def open_by_key(self, key: str) -> Book:
        if self.fail:
            raise self.fail
        return Book()


def patch_client(monkeypatch: pytest.MonkeyPatch, client: Client) -> None:
    def service_account(filename: str, http_client: object) -> Client:
        assert http_client is RetryingHTTPClient  # busy-Google retries are always on
        return client

    monkeypatch.setattr(gspread, "service_account", service_account)


def test_fake_mode_spreadsheet_and_llm_need_no_credentials() -> None:
    fake = CoreSettings(_env_file=None, mode=Mode.FAKE)
    assert isinstance(wiring.open_spreadsheet(fake), InMemorySpreadsheet)
    assert isinstance(wiring.build_llm(fake), FakeLLM)


def test_live_spreadsheet_opens_the_configured_sheet(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_client(monkeypatch, Client())
    assert isinstance(wiring.open_spreadsheet(live(google_sheet_id="abc")), GspreadSpreadsheet)
    assert isinstance(wiring.open_worksheet(live(google_sheet_id="abc")), GspreadWorksheet)


def test_live_spreadsheet_errors_are_repository_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(RepositoryError, match="GOOGLE_SHEET_ID"):
        wiring.open_spreadsheet(live())
    with pytest.raises(RepositoryError, match="GOOGLE_SHEET_ID"):
        wiring.open_worksheet(live())
    patch_client(monkeypatch, Client(fail=OSError("no creds file")))
    with pytest.raises(RepositoryError, match="no creds file"):
        wiring.open_spreadsheet(live(google_sheet_id="abc"))
    with pytest.raises(RepositoryError, match="no creds file"):
        wiring.open_worksheet(live(google_sheet_id="abc"))


def test_live_worksheet_not_found_names_the_tab(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_client(monkeypatch, Client())
    with pytest.raises(RepositoryError, match="'Sheet1' not found"):
        wiring.open_worksheet(live(google_sheet_id="abc", google_worksheet_name="Sheet1"))


def test_live_llm_without_a_key_fails_each_call_so_callers_use_rules() -> None:
    llm = wiring.build_llm(live())
    assert isinstance(llm, UnconfiguredLLM)
    with pytest.raises(LLMError, match="NVIDIA_API_KEY"):
        llm.complete("write a post")
    assert isinstance(wiring.build_llm(live(nvidia_api_key="nvapi-x")), NimLLM)
