"""Convert between Sheet rows (``column -> text``) and :class:`TeamLeader`.

Pure functions; shared by the Google Sheet repository and the CSV loader.
Errors are raised as :class:`RowParseError` (a ``ValueError``); repositories
translate them into port-level ``RepositoryError``.
"""

from collections.abc import Mapping
from datetime import datetime
from zoneinfo import ZoneInfo

from hackpilot.arrival.adapters.sheet_schema import (
    DATETIME_FORMAT,
    NO,
    SHEET_COLUMNS,
    SHEET_TIMEZONE,
    YES,
)
from hackpilot.arrival.domain import DomainError, TeamLeader, TravelMode, TravelStatus

SHEET_TZ = ZoneInfo(SHEET_TIMEZONE)

# Accepted on read. The first one is what we write. The others cover a Sheet
# that was imported with "convert text to dates" switched on.
_READ_DATETIME_FORMATS = (
    DATETIME_FORMAT,
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
)
_TRUE = {YES, "y", "true", "1"}
_FALSE = {NO, "n", "false", "0", ""}


class RowParseError(ValueError):
    """A Sheet row could not be converted into a TeamLeader."""


def parse_datetime(text: str) -> datetime:
    """Parse a Sheet datetime; naive values are taken as IST."""
    value = text.strip()
    for fmt in _READ_DATETIME_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=SHEET_TZ)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise RowParseError(
            f"expected_arrival {text!r} is not in {DATETIME_FORMAT} format"
        ) from None
    return parsed.replace(tzinfo=SHEET_TZ) if parsed.tzinfo is None else parsed


def format_datetime(value: datetime) -> str:
    return value.astimezone(SHEET_TZ).strftime(DATETIME_FORMAT)


def _parse_bool(text: str) -> bool:
    value = text.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RowParseError(f"reached {text!r} is not yes/no")


def _parse_int(text: str, column: str) -> int | None:
    value = text.strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise RowParseError(f"{column} {text!r} is not a whole number") from None


def row_to_leader(row: Mapping[str, str]) -> TeamLeader:
    """Build a TeamLeader from a row keyed by Sheet column name."""

    def cell(column: str) -> str:
        return (row.get(column) or "").strip()

    try:
        status_text = cell("status").upper()
        return TeamLeader(
            row_id=cell("row_id"),
            name=cell("leader_name"),
            phone=cell("phone"),
            group_name=cell("group_name"),
            mode=TravelMode(cell("mode").lower()),
            station=cell("station"),
            expected_arrival=parse_datetime(cell("expected_arrival")),
            coordinator=cell("coordinator"),
            status=TravelStatus(status_text) if status_text else TravelStatus.PENDING,
            reached=_parse_bool(cell("reached")),
            attempts=_parse_int(cell("attempts"), "attempts") or 0,
            eta=cell("eta") or None,
            delay_minutes=_parse_int(cell("delay_minutes"), "delay_minutes"),
            notes=cell("notes"),
            chat_id=cell("leader_chat_id") or None,
        )
    except RowParseError:
        raise
    except (DomainError, ValueError) as exc:
        raise RowParseError(str(exc)) from exc


def leader_to_row(leader: TeamLeader, updated_at: datetime) -> dict[str, str]:
    """Render a TeamLeader as Sheet cells, in ``SHEET_COLUMNS`` order."""
    row = {
        "row_id": leader.row_id,
        "leader_name": leader.name,
        "phone": leader.phone,
        "group_name": leader.group_name,
        "mode": leader.mode.value,
        "station": leader.station,
        "expected_arrival": format_datetime(leader.expected_arrival),
        "coordinator": leader.coordinator,
        "status": leader.status.value,
        "reached": YES if leader.reached else NO,
        "attempts": str(leader.attempts),
        "eta": leader.eta or "",
        "delay_minutes": "" if leader.delay_minutes is None else str(leader.delay_minutes),
        "notes": leader.notes,
        "last_updated": format_datetime(updated_at),
        "leader_chat_id": leader.chat_id or "",
    }
    return {column: row[column] for column in SHEET_COLUMNS}
