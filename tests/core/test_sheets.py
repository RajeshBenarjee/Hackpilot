from types import SimpleNamespace
from typing import Any

import gspread
import pytest

from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.gspread_worksheet import GspreadWorksheet
from hackpilot.core.sheets.spreadsheet import GspreadSpreadsheet, InMemorySpreadsheet
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import (
    InMemoryWorksheet,
    column_index,
    column_letter,
    parse_range,
)


@pytest.mark.parametrize(("index", "letters"), [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ")])
def test_column_letters_round_trip(index: int, letters: str) -> None:
    assert column_letter(index) == letters
    assert column_index(letters) == index


def test_parse_range() -> None:
    assert parse_range("B2:D5") == (2, 1, 5, 3)
    with pytest.raises(ValueError):
        parse_range("Sheet1!A1")


def test_in_memory_worksheet_writes_rectangles_and_pads() -> None:
    ws = InMemoryWorksheet([["a", "b"]])
    ws.update(range_name="C3:D4", values=[["x", "y"], ["z"]], value_input_option="RAW")
    assert ws.get_all_values() == [
        ["a", "b", "", ""],
        ["", "", "", ""],
        ["", "", "x", "y"],
        ["", "", "z", ""],
    ]
    ws.update(range_name="A5:A5", values=[[""]], value_input_option="RAW")
    assert len(ws.get_all_values()) == 4  # trailing blank rows are dropped, like gspread
    assert ws.update_count == 2
    with pytest.raises(ValueError):
        ws.update(range_name="A1:A1", values=[["1", "2"]], value_input_option="RAW")


def test_in_memory_spreadsheet_creates_and_shares_tabs() -> None:
    book = InMemorySpreadsheet({"Seed": [["h"], ["v"]]})
    assert book.worksheet("Seed").get_all_values() == [["h"], ["v"]]
    tab = book.worksheet("New")
    assert tab is book.worksheet("New")
    assert book.titles() == ["Seed", "New"]


def table(values: list[list[str]] | None = None) -> tuple[InMemoryWorksheet, SheetTable]:
    ws = InMemoryWorksheet(values)
    return ws, SheetTable(ws, ("id", "name"))


def test_empty_table_reads_nothing_and_header_is_created_on_write() -> None:
    ws, t = table()
    assert t.records() == [] and t.header() == []
    t.append([{"id": "1", "name": "Asha"}])
    assert ws.get_all_values() == [["id", "name"], ["1", "Asha"]]


def test_records_follow_the_header_and_keep_extra_columns() -> None:
    _, t = table([["name", "note", "id"], ["Asha", "vip", "1"], ["", "", ""], ["Ravi", "", "2"]])
    assert t.rows() == [
        (2, {"name": "Asha", "note": "vip", "id": "1"}),
        (4, {"name": "Ravi", "note": "", "id": "2"}),
    ]


def test_append_with_new_columns_extends_the_header() -> None:
    ws, t = table([["id", "name"], ["1", "A"]])
    t.append([{"id": "2", "city": "Pune"}], new_columns=True)
    assert ws.get_all_values() == [["id", "name", "city"], ["1", "A", ""], ["2", "", "Pune"]]
    t.append([])  # no-op
    assert ws.update_count == 2


def test_replace_all_blanks_leftover_rows() -> None:
    ws, t = table([["id", "name"], ["1", "A"], ["2", "B"], ["3", "C"]])
    t.replace_all([{"id": "9", "name": "Z"}])
    assert t.records() == [{"id": "9", "name": "Z"}]
    t.replace_all([])
    assert t.records() == []
    assert ws.get_all_values() == [["id", "name"]]


def test_replace_all_on_an_empty_tab_writes_only_the_header() -> None:
    ws, t = table()
    t.replace_all([])
    assert ws.get_all_values() == [["id", "name"]]


def test_update_cells_writes_one_range_per_contiguous_run() -> None:
    ws, t = table([["id", "a", "b", "c", "d"], ["1", "", "", "", ""]])
    header = t.header()
    writes = t.update_cells(2, header, {"a": "x", "b": "y", "d": "w"})
    assert writes == 2
    assert ws.get_all_values()[1] == ["1", "x", "y", "", "w"]


class Broken:
    def get_all_values(self) -> list[list[str]]:
        raise ConnectionError("down")

    def update(self, **_: Any) -> None:
        raise ConnectionError("down")


def test_table_translates_worksheet_errors() -> None:
    t = SheetTable(Broken(), ("id",))
    with pytest.raises(RepositoryError, match="read"):
        t.records()

    class WriteBroken(Broken):
        def get_all_values(self) -> list[list[str]]:
            return [["id"]]

    with pytest.raises(RepositoryError, match="write"):
        SheetTable(WriteBroken(), ("id",)).append([{"id": "1"}])


class FakeGspreadTab:
    def __init__(self, rows: int = 2, cols: int = 2) -> None:
        self.row_count, self.col_count = rows, cols
        self.calls: list[tuple[str, Any]] = []

    def get_all_values(self) -> list[list[Any]]:
        return [["a", 1]]

    def update(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("update", kwargs["range_name"]))
        return {}

    def add_rows(self, n: int) -> None:
        self.calls.append(("add_rows", n))
        self.row_count += n

    def add_cols(self, n: int) -> None:
        self.calls.append(("add_cols", n))
        self.col_count += n


def test_gspread_worksheet_grows_the_grid_before_writing() -> None:
    tab = FakeGspreadTab()
    ws = GspreadWorksheet(tab)  # type: ignore[arg-type]
    assert ws.get_all_values() == [["a", "1"]]
    ws.update(range_name="A1:B2", values=[["x"]], value_input_option="RAW")
    ws.update(range_name="A3:D5", values=[["x"]], value_input_option="RAW")
    ws.update(range_name="Sheet!A1", values=[["x"]], value_input_option="RAW")
    assert tab.calls == [
        ("update", "A1:B2"),
        ("add_rows", 3),
        ("add_cols", 2),
        ("update", "A3:D5"),
        ("update", "Sheet!A1"),
    ]


class FakeGspreadBook:
    def __init__(self, fail: bool = False) -> None:
        self.tabs: dict[str, FakeGspreadTab] = {"Leaders": FakeGspreadTab()}
        self.fail = fail

    def worksheet(self, title: str) -> FakeGspreadTab:
        if self.fail:
            raise gspread.exceptions.GSpreadException("quota exceeded")
        if title not in self.tabs:
            raise gspread.WorksheetNotFound(title)
        return self.tabs[title]

    def add_worksheet(self, title: str, rows: int, cols: int) -> FakeGspreadTab:
        self.tabs[title] = FakeGspreadTab(rows, cols)
        return self.tabs[title]

    def worksheets(self) -> list[SimpleNamespace]:
        if self.fail:
            raise gspread.exceptions.GSpreadException("quota exceeded")
        return [SimpleNamespace(title=t) for t in self.tabs]


def test_gspread_spreadsheet_opens_or_creates_tabs() -> None:
    book = FakeGspreadBook()
    sheet = GspreadSpreadsheet(book)
    sheet.worksheet("Leaders")
    sheet.worksheet("Participants")
    assert set(book.tabs) == {"Leaders", "Participants"}
    assert book.tabs["Participants"].row_count == 1000


def test_titles_list_tabs_fresh_without_creating_any() -> None:
    book = FakeGspreadBook()
    sheet = GspreadSpreadsheet(book)
    assert sheet.titles() == ["Leaders"]
    book.add_worksheet("Form Responses 1", 10, 5)  # a Form linked after startup
    assert sheet.titles() == ["Leaders", "Form Responses 1"]
    assert set(book.tabs) == {"Leaders", "Form Responses 1"}
    with pytest.raises(RepositoryError, match="Cannot list Sheet tabs"):
        GspreadSpreadsheet(FakeGspreadBook(fail=True)).titles()
    memory = InMemorySpreadsheet()
    memory.worksheet("A")
    assert memory.titles() == ["A"]


def test_gspread_spreadsheet_translates_api_errors() -> None:
    with pytest.raises(RepositoryError, match="Cannot open Sheet tab 'X'"):
        GspreadSpreadsheet(FakeGspreadBook(fail=True)).worksheet("X")
