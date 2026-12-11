from dataclasses import fields

from hackpilot.arrival.adapters.sheet_schema import COLUMN_TO_FIELD, SHEET_COLUMNS
from hackpilot.arrival.domain import TeamLeader


def test_every_team_leader_field_maps_to_exactly_one_column() -> None:
    mapped = [f for f in COLUMN_TO_FIELD.values() if f is not None]
    assert sorted(mapped) == sorted(f.name for f in fields(TeamLeader))


def test_columns_are_unique_and_start_with_row_id() -> None:
    assert len(set(SHEET_COLUMNS)) == len(SHEET_COLUMNS)
    assert SHEET_COLUMNS[0] == "row_id"
