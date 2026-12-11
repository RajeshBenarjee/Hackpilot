"""Google Sheet-backed StatusRepository (via gspread)."""

import logging
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol

from hackpilot.arrival.adapters.sheet_mapper import (
    SHEET_TZ,
    RowParseError,
    leader_to_row,
    row_to_leader,
)
from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.domain import TeamLeader, TravelStatus
from hackpilot.arrival.ports import LeaderNotFoundError, RepositoryError, StatusRepository

logger = logging.getLogger(__name__)


class Worksheet(Protocol):
    """The subset of ``gspread.Worksheet`` this repository uses."""

    def get_all_values(self) -> list[list[str]]: ...

    def update(
        self, *, range_name: str, values: list[list[str]], value_input_option: str
    ) -> Any: ...


def _now_ist() -> datetime:
    return datetime.now(SHEET_TZ)


def _column_letter(index: int) -> str:
    """0-based column index -> A1 letters (0 -> A, 26 -> AA)."""
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


class GoogleSheetRepository(StatusRepository):
    """Reads and writes leaders in one worksheet.

    Columns are located by header name, so the Sheet may reorder them or add
    extra columns (extra cells are preserved on write). Values are written RAW,
    so phone numbers stay text and notes starting with ``=`` are never formulas.
    Every call re-reads the Sheet: humans may edit it at any time.
    """

    def __init__(self, worksheet: Worksheet, clock: Callable[[], datetime] = _now_ist) -> None:
        self._worksheet = worksheet
        self._clock = clock
        self._lock = threading.Lock()
        self._last_skipped_rows: tuple[int, ...] = ()

    @property
    def last_skipped_rows(self) -> tuple[int, ...]:
        """Sheet row numbers that the last ``list_all`` could not parse."""
        return self._last_skipped_rows

    # --- StatusRepository -------------------------------------------------------

    def list_all(self) -> list[TeamLeader]:
        header, rows = self._read()
        leaders: list[TeamLeader] = []
        skipped: list[int] = []
        for sheet_row, cells in rows:
            record = self._record(header, cells)
            if not any(record.values()):
                continue
            try:
                leaders.append(row_to_leader(record))
            except RowParseError as exc:
                skipped.append(sheet_row)
                logger.error(
                    "Skipping malformed Sheet row",
                    extra={"sheet_row": sheet_row, "error": str(exc)},
                )
        self._last_skipped_rows = tuple(skipped)
        return leaders

    def get_pending(self) -> list[TeamLeader]:
        return [leader for leader in self.list_all() if leader.status is TravelStatus.PENDING]

    def get(self, row_id: str) -> TeamLeader:
        header, rows = self._read()
        sheet_row, cells = self._find(header, rows, row_id)
        try:
            return row_to_leader(self._record(header, cells))
        except RowParseError as exc:
            raise RepositoryError(f"Sheet row {sheet_row} is malformed: {exc}") from exc

    def update(self, leader: TeamLeader) -> None:
        with self._lock:
            header, rows = self._read()
            sheet_row, cells = self._find(header, rows, leader.row_id)
            new_values = leader_to_row(leader, self._clock())
            merged = [new_values.get(column, cells[i]) for i, column in enumerate(header)]
            last = _column_letter(len(header) - 1)
            try:
                self._worksheet.update(
                    range_name=f"A{sheet_row}:{last}{sheet_row}",
                    values=[merged],
                    value_input_option="RAW",
                )
            except Exception as exc:  # gspread/google-auth/network errors
                raise RepositoryError(
                    f"Could not write Sheet row {sheet_row}: {type(exc).__name__}"
                ) from exc

    # --- helpers ----------------------------------------------------------------

    def _read(self) -> tuple[list[str], list[tuple[int, list[str]]]]:
        try:
            values = self._worksheet.get_all_values()
        except Exception as exc:
            raise RepositoryError(f"Could not read the Sheet: {type(exc).__name__}") from exc
        if not values:
            raise RepositoryError("The Sheet is empty (no header row)")
        header = [h.strip() for h in values[0]]
        missing = [c for c in SHEET_COLUMNS if c not in header]
        if missing:
            raise RepositoryError(
                f"Sheet header is missing columns: {missing} "
                "(run: uv run python scripts/add_sheet_columns.py --apply)"
            )
        width = len(header)
        rows = [
            (number, (row + [""] * width)[:width]) for number, row in enumerate(values[1:], start=2)
        ]
        return header, rows

    @staticmethod
    def _record(header: list[str], cells: list[str]) -> dict[str, str]:
        return {column: cells[i] for i, column in enumerate(header) if column in SHEET_COLUMNS}

    @staticmethod
    def _find(
        header: list[str], rows: list[tuple[int, list[str]]], row_id: str
    ) -> tuple[int, list[str]]:
        id_index = header.index("row_id")
        matches = [(n, cells) for n, cells in rows if cells[id_index].strip() == row_id]
        if not matches:
            raise LeaderNotFoundError(f"No leader with row_id {row_id!r}")
        if len(matches) > 1:
            raise RepositoryError(f"row_id {row_id!r} appears in more than one Sheet row")
        return matches[0]
