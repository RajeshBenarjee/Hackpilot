import logging

import pytest

from hackpilot.arrival.adapters.google_sheet_repository import GoogleSheetRepository, _column_letter
from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.ports import RepositoryError
from tests.fakes import FIXED_NOW, FakeWorksheet, make_leader


def repo_for(ws: FakeWorksheet) -> GoogleSheetRepository:
    return GoogleSheetRepository(ws, clock=lambda: FIXED_NOW)


def test_update_writes_one_row_raw() -> None:
    ws = FakeWorksheet.from_leaders([make_leader("L001"), make_leader("L002")])
    repo_for(ws).update(make_leader("L002").start_call())
    (write,) = ws.updates
    assert write["range_name"] == "A3:P3"
    assert write["value_input_option"] == "RAW"


def test_reordered_and_extra_columns_are_supported_and_preserved() -> None:
    standard = FakeWorksheet.from_leaders([make_leader("L001")]).values
    order = ["notes", "row_id", "Comments"] + [
        c for c in SHEET_COLUMNS if c not in ("notes", "row_id")
    ]
    rows = [order]
    for values in standard[1:]:
        cells = dict(zip(SHEET_COLUMNS, values, strict=True)) | {"Comments": "keep me"}
        rows.append([cells[c] for c in order])
    ws = FakeWorksheet(rows)
    repo = repo_for(ws)

    assert repo.get("L001") == make_leader("L001")
    repo.update(make_leader("L001", notes="new"))
    assert ws.values[1][order.index("Comments")] == "keep me"
    assert ws.values[1][order.index("notes")] == "new"


def test_short_rows_are_padded() -> None:
    ws = FakeWorksheet.from_leaders([make_leader("L001")])
    ws.values[1] = ws.values[1][:-4]  # Sheets drops trailing empty cells
    assert repo_for(ws).get("L001") == make_leader("L001")


def test_blank_rows_are_ignored() -> None:
    ws = FakeWorksheet.from_leaders([make_leader("L001")])
    ws.values.append([""] * len(SHEET_COLUMNS))
    repo = repo_for(ws)
    assert len(repo.list_all()) == 1
    assert repo.last_skipped_rows == ()


def test_malformed_row_is_skipped_logged_and_reported(caplog: pytest.LogCaptureFixture) -> None:
    ws = FakeWorksheet.from_leaders([make_leader("L001"), make_leader("L002")])
    ws.values[2][SHEET_COLUMNS.index("expected_arrival")] = "soon"
    repo = repo_for(ws)
    with caplog.at_level(logging.ERROR):
        assert [x.row_id for x in repo.list_all()] == ["L001"]
    assert repo.last_skipped_rows == (3,)
    assert any(getattr(r, "sheet_row", None) == 3 for r in caplog.records)
    with pytest.raises(RepositoryError, match="row 3"):
        repo.get("L002")


def test_missing_header_column_raises() -> None:
    ws = FakeWorksheet([[c for c in SHEET_COLUMNS if c != "phone"]])
    with pytest.raises(RepositoryError, match="phone"):
        repo_for(ws).list_all()


def test_empty_sheet_raises() -> None:
    with pytest.raises(RepositoryError, match="empty"):
        repo_for(FakeWorksheet([])).list_all()


def test_duplicate_row_id_raises() -> None:
    ws = FakeWorksheet.from_leaders([make_leader("L001"), make_leader("L001")])
    with pytest.raises(RepositoryError, match="more than one"):
        repo_for(ws).get("L001")


def test_read_and_write_failures_become_repository_errors() -> None:
    ws = FakeWorksheet.from_leaders([make_leader("L001")])
    repo = repo_for(ws)
    ws.fail_writes = True
    with pytest.raises(RepositoryError, match="write"):
        repo.update(make_leader("L001"))
    ws.fail_reads = True
    with pytest.raises(RepositoryError, match="read"):
        repo.list_all()


@pytest.mark.parametrize(
    ("index", "letters"), [(0, "A"), (14, "O"), (25, "Z"), (26, "AA"), (27, "AB")]
)
def test_column_letter(index: int, letters: str) -> None:
    assert _column_letter(index) == letters
