from datetime import datetime

import pytest

from hackpilot.arrival.adapters.sheet_mapper import (
    RowParseError,
    leader_to_row,
    parse_datetime,
    row_to_leader,
)
from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.domain import TravelMode, TravelStatus
from tests.fakes import FIXED_NOW, IST, make_leader


def test_round_trip_is_lossless() -> None:
    leader = make_leader(
        status=TravelStatus.DELAYED,
        reached=True,
        attempts=2,
        eta="10:15",
        delay_minutes=20,
        notes="stuck",
    )
    assert row_to_leader(leader_to_row(leader, FIXED_NOW)) == leader


def test_row_is_in_sheet_order_and_formats_values() -> None:
    row = leader_to_row(make_leader(), FIXED_NOW)
    assert tuple(row) == SHEET_COLUMNS
    assert row["reached"] == "no"
    assert row["expected_arrival"] == "2026-12-20 09:30"
    assert row["delay_minutes"] == "" and row["eta"] == ""
    assert row["last_updated"] == "2026-12-20 08:00"


def test_aware_non_ist_datetime_is_written_in_ist() -> None:
    utc_arrival = datetime.fromisoformat("2026-12-20T04:00:00+00:00")
    row = leader_to_row(make_leader(expected_arrival=utc_arrival), FIXED_NOW)
    assert row["expected_arrival"] == "2026-12-20 09:30"


def base_row(**overrides: str) -> dict[str, str]:
    row = leader_to_row(make_leader(), FIXED_NOW)
    row.update(overrides)
    return row


def test_lenient_cell_values() -> None:
    leader = row_to_leader(
        base_row(status=" confirmed ", reached="YES", mode="Bus", attempts="", delay_minutes="")
    )
    assert leader.status is TravelStatus.CONFIRMED
    assert leader.reached is True
    assert leader.mode is TravelMode.BUS
    assert leader.attempts == 0 and leader.delay_minutes is None


def test_blank_status_and_reached_default() -> None:
    leader = row_to_leader(base_row(status="", reached=""))
    assert leader.status is TravelStatus.PENDING and leader.reached is False


@pytest.mark.parametrize(
    "text",
    [
        "2026-12-20 09:30",
        "2026-12-20 09:30:00",
        "20/12/2026 09:30:00",
        "20/12/2026 9:30",
        "2026-12-20T09:30:00",
    ],
)
def test_datetime_formats_are_read_as_ist(text: str) -> None:
    assert parse_datetime(text) == datetime(2026, 12, 20, 9, 30, tzinfo=IST)


def test_aware_iso_datetime_kept() -> None:
    assert parse_datetime("2026-12-20T04:00:00+00:00").astimezone(IST).hour == 9


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("expected_arrival", "tomorrow"),
        ("reached", "maybe"),
        ("attempts", "two"),
        ("delay_minutes", "1.5"),
        ("status", "LOST"),
        ("mode", "plane"),
        ("leader_name", ""),
        ("attempts", "-1"),
    ],
)
def test_bad_cells_raise_row_parse_error(column: str, value: str) -> None:
    with pytest.raises(RowParseError):
        row_to_leader(base_row(**{column: value}))
