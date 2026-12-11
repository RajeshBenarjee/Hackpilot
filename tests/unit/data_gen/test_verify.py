from pathlib import Path

import pytest

from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.data_gen import verify
from hackpilot.arrival.data_gen.export import build_sheet_rows, write_sheet_csv

SEED = [
    {"phone": "09000000001", "group_name": "Group A"},
    {"phone": "9000000002", "group_name": "Group B"},
    {"phone": "+919000000003", "group_name": "Group C"},
]
HEADER = list(SHEET_COLUMNS)


def good_rows() -> list[dict[str, str]]:
    records: list[dict[str, object]] = [
        {
            **seed,
            "leader_name": "Test Leader",
            "mode": "bus",
            "station": "Test Stand",
            "expected_arrival": "2026-12-20 09:30",
            "coordinator": "Coordinator One",
            "status": "PENDING",
            "reached": "no",
            "attempts": 0,
        }
        for seed in SEED
    ]
    return build_sheet_rows(records)


def test_valid_export_has_no_errors() -> None:
    assert verify.verify_export(SEED, HEADER, good_rows()) == []


def test_extra_row_fails() -> None:
    rows = good_rows()
    rows.append({**rows[0], "row_id": "L004"})
    errors = verify.verify_export(SEED, HEADER, rows)
    assert any("Row count" in e for e in errors)
    assert any("appears 2 times" in e for e in errors)


def test_missing_phone_fails() -> None:
    errors = verify.verify_export(SEED, HEADER, good_rows()[:2])
    assert any("missing from output" in e for e in errors)


def test_reordered_rows_fail() -> None:
    rows = good_rows()
    rows[0], rows[1] = rows[1], rows[0]
    assert any("Row 1: phone" in e for e in verify.verify_export(SEED, HEADER, rows))


@pytest.mark.parametrize("mangled", ["9000000001", "9000000001.0"])
def test_mangled_phone_fails(mangled: str) -> None:
    rows = good_rows()
    rows[0]["phone"] = mangled
    errors = verify.verify_export(SEED, HEADER, rows)
    assert any("not in seed" in e for e in errors)


def test_wrong_header_fails() -> None:
    errors = verify.verify_export(SEED, HEADER[::-1], good_rows())
    assert any("Header" in e for e in errors)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("status", "CONFIRMED"),
        ("reached", "yes"),
        ("attempts", "1"),
        ("mode", "plane"),
        ("expected_arrival", "20/12/2026"),
        ("leader_name", ""),
        ("station", ""),
        ("coordinator", ""),
        ("group_name", "Other"),
    ],
)
def test_bad_field_values_fail(column: str, value: str) -> None:
    rows = good_rows()
    rows[0][column] = value
    assert verify.verify_export(SEED, HEADER, rows)


def test_duplicate_row_ids_fail() -> None:
    rows = good_rows()
    rows[1]["row_id"] = rows[0]["row_id"]
    assert any("row_id" in e for e in verify.verify_export(SEED, HEADER, rows))


def test_cli_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    seed_path = tmp_path / "seed.csv"
    seed_path.write_text(
        "phone,group_name\n" + "".join(f"{s['phone']},{s['group_name']}\n" for s in SEED),
        encoding="utf-8",
    )
    out_path = tmp_path / "leaders.csv"
    write_sheet_csv(good_rows(), out_path)
    assert verify.main([str(seed_path), str(out_path)]) == 0
    assert "OK: 3 rows" in capsys.readouterr().out

    write_sheet_csv(good_rows()[:1], out_path)
    assert verify.main([str(seed_path), str(out_path)]) == 1
    assert "FAIL" in capsys.readouterr().out
