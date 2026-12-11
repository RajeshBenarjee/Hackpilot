from pathlib import Path

import pytest

from hackpilot.arrival.adapters.csv_leaders import load_leaders_csv
from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.data_gen.export import build_sheet_rows, write_sheet_csv
from hackpilot.arrival.ports import RepositoryError
from tests.fakes import make_leader


def test_duplicate_row_ids_rejected() -> None:
    with pytest.raises(RepositoryError):
        InMemoryRepository([make_leader("L001"), make_leader("L001")])


def test_loads_exported_csv(tmp_path: Path) -> None:
    path = tmp_path / "leaders.csv"
    record: dict[str, object] = {
        "phone": "09000000001",
        "group_name": "G",
        "leader_name": "A B",
        "mode": "bus",
        "station": "S",
        "expected_arrival": "2026-12-20 09:30",
        "coordinator": "C",
        "status": "PENDING",
        "reached": "no",
        "attempts": 0,
    }
    write_sheet_csv(build_sheet_rows([record]), path)
    (leader,) = load_leaders_csv(path)
    assert leader.row_id == "L001" and leader.phone == "09000000001"


def test_bad_csv_reports_line(tmp_path: Path) -> None:
    path = tmp_path / "leaders.csv"
    path.write_text("row_id,leader_name\nL001,\n", encoding="utf-8")
    with pytest.raises(RepositoryError, match="line 2"):
        load_leaders_csv(path)


def test_missing_csv_raises(tmp_path: Path) -> None:
    with pytest.raises(RepositoryError):
        load_leaders_csv(tmp_path / "nope.csv")
