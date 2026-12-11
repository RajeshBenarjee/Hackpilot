from pathlib import Path

import pytest

from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.data_gen.exceptions import ExportError
from hackpilot.arrival.data_gen.export import build_sheet_rows, phone_cell, write_sheet_csv
from hackpilot.arrival.data_gen.verify import read_csv


def record(phone: object = 9000000001, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "phone": phone,
        "group_name": "Group A",
        "leader_name": "Test Leader",
        "mode": "train",
        "station": "Test Junction",
        "expected_arrival": "2026-12-20 09:30",
        "coordinator": "Coordinator One",
        "status": "PENDING",
        "reached": "no",
        "attempts": 0,
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (9000000001, "9000000001"),
        ("09000000001", "09000000001"),
        (" +919000000001 ", "+919000000001"),
    ],
)
def test_phone_cell_accepts_ints_and_strings(value: object, expected: str) -> None:
    assert phone_cell(value) == expected


@pytest.mark.parametrize("value", [9000000001.0, float("nan"), None, "", "  ", True])
def test_phone_cell_rejects_floats_nan_and_blanks(value: object) -> None:
    with pytest.raises(ExportError):
        phone_cell(value)


def test_build_rows_in_sheet_order_with_ids_and_blank_updates() -> None:
    rows = build_sheet_rows([record(), record(phone=9000000002)])
    assert [list(r) for r in rows] == [list(SHEET_COLUMNS)] * 2
    assert [r["row_id"] for r in rows] == ["L001", "L002"]
    assert rows[1]["phone"] == "9000000002"
    assert rows[0]["attempts"] == "0"
    assert all(rows[0][c] == "" for c in ("eta", "delay_minutes", "notes", "last_updated"))


def test_missing_generated_column_raises() -> None:
    bad = record()
    del bad["station"]
    with pytest.raises(ExportError, match="station"):
        build_sheet_rows([bad])


def test_write_then_read_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "out" / "leaders.csv"
    write_sheet_csv(build_sheet_rows([record(phone="09000000001")]), path)
    header, rows = read_csv(path)
    assert tuple(header) == SHEET_COLUMNS
    assert rows[0]["phone"] == "09000000001"
