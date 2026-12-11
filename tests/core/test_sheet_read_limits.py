"""Staying under Google's read quota: a shared short cache and bounded retries."""

from typing import Any

import gspread
import pytest
from gspread.exceptions import APIError

from hackpilot.core.sheets import retry_http
from hackpilot.core.sheets.gspread_worksheet import GspreadWorksheet
from hackpilot.core.sheets.read_cache import ReadCache
from hackpilot.core.sheets.retry_http import RetryingHTTPClient, retryable
from hackpilot.core.sheets.spreadsheet import GspreadSpreadsheet


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_rows_are_reused_within_the_ttl_and_copies_are_independent() -> None:
    clock, fetches = Clock(), []
    cache = ReadCache(5, clock)

    def fetch() -> list[list[str]]:
        fetches.append(1)
        return [["a", "b"]]

    first = cache.read("Teams", fetch)
    first[0][0] = "changed by a caller"
    assert cache.read("Teams", fetch) == [["a", "b"]] and len(fetches) == 1
    clock.now = 5.0
    cache.read("Teams", fetch)
    assert len(fetches) == 2
    cache.invalidate("Teams")
    cache.read("Teams", fetch)
    assert len(fetches) == 3


def test_a_write_during_a_read_keeps_the_old_rows_out_of_the_cache() -> None:
    cache = ReadCache(5, Clock())
    rows = [["old"]]

    def slow_fetch() -> list[list[str]]:
        cache.invalidate("Leaders")  # another request writes while this read is in flight
        return [list(r) for r in rows]

    assert cache.read("Leaders", slow_fetch) == [["old"]]
    rows[0][0] = "new"
    assert cache.read("Leaders", lambda: [list(r) for r in rows]) == [["new"]]


def test_zero_ttl_always_reads() -> None:
    cache, fetches = ReadCache(0), []
    for _ in range(3):
        cache.read("X", lambda: fetches.append(1) or [])
    assert len(fetches) == 3


class Tab:
    def __init__(self, title: str) -> None:
        self.title, self.row_count, self.col_count = title, 10, 5
        self.rows: list[list[str]] = [["h"], ["1"]]
        self.reads = 0

    def get_all_values(self) -> list[list[str]]:
        self.reads += 1
        return [list(r) for r in self.rows]

    def update(self, **kwargs: Any) -> None:
        self.rows.append(["2"])


class Book:
    def __init__(self) -> None:
        self.tab = Tab("Participants")

    def worksheet(self, title: str) -> Tab:
        return self.tab


def test_wrappers_of_one_tab_share_reads_and_any_write_refreshes_all() -> None:
    book = Book()
    sheet = GspreadSpreadsheet(book, read_cache_seconds=30)
    registration, logistics = sheet.worksheet("Participants"), sheet.worksheet("Participants")
    registration.get_all_values()
    logistics.get_all_values()
    assert book.tab.reads == 1
    registration.update(range_name="A3:A3", values=[["2"]], value_input_option="RAW")
    assert logistics.get_all_values() == [["h"], ["1"], ["2"]] and book.tab.reads == 2


def test_without_a_cache_every_read_goes_to_google() -> None:
    tab = Tab("T")
    ws = GspreadWorksheet(tab)  # type: ignore[arg-type]
    ws.get_all_values()
    ws.get_all_values()
    assert tab.reads == 2


class Response:
    def __init__(self, code: int) -> None:
        self.code, self.text = code, ""

    def json(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": "m", "status": "s"}}


@pytest.mark.parametrize(
    ("code", "expected"), [(429, True), (408, True), (503, True), (403, False), (404, False)]
)
def test_which_errors_are_retried(code: int, expected: bool) -> None:
    assert retryable(code) is expected


def test_busy_google_is_retried_then_succeeds_or_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    answers: list[Any] = []

    def base_request(self: Any, *args: Any, **kwargs: Any) -> Any:
        answer = answers.pop(0)
        if isinstance(answer, int):
            raise APIError(Response(answer))  # type: ignore[arg-type]
        return answer

    monkeypatch.setattr(gspread.HTTPClient, "request", base_request)
    sleeps: list[float] = []
    monkeypatch.setattr(retry_http.time, "sleep", sleeps.append)
    client = RetryingHTTPClient.__new__(RetryingHTTPClient)

    answers[:] = [429, 503, "ok"]
    assert client.request("get", "url") == "ok" and sleeps == [1.0, 2.0]

    answers[:] = [429, 429, 429, 429]
    with pytest.raises(APIError):
        client.request("get", "url")

    answers[:] = [404]
    sleeps.clear()
    with pytest.raises(APIError):
        client.request("get", "url")
    assert sleeps == []
