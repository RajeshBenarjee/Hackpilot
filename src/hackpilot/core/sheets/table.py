"""Header-addressed records on top of a :class:`Worksheet`.

Columns are found by header name, so humans may reorder columns or add their
own; extra columns are kept. Every method re-reads the tab. Values are written
RAW, so phone numbers stay text and a leading ``=`` is never a formula.
"""

from collections.abc import Iterable, Mapping, Sequence

from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.worksheet import Worksheet, column_letter

RAW = "RAW"


class SheetTable:
    def __init__(self, worksheet: Worksheet, columns: Sequence[str]) -> None:
        self._worksheet = worksheet
        self._columns = tuple(columns)

    # --- reading ---------------------------------------------------------------

    def _values(self) -> list[list[str]]:
        try:
            return self._worksheet.get_all_values()
        except Exception as exc:  # gspread/network errors
            raise RepositoryError(f"Could not read the Sheet: {type(exc).__name__}") from exc

    def header(self) -> list[str]:
        values = self._values()
        return [h.strip() for h in values[0]] if values else []

    def rows(self) -> list[tuple[int, dict[str, str]]]:
        """``(sheet_row_number, record)`` for every non-blank data row."""
        values = self._values()
        if not values:
            return []
        header = [h.strip() for h in values[0]]
        found = []
        for number, cells in enumerate(values[1:], start=2):
            padded = (cells + [""] * len(header))[: len(header)]
            record = {column: padded[i] for i, column in enumerate(header) if column}
            if any(v.strip() for v in record.values()):
                found.append((number, record))
        return found

    def records(self) -> list[dict[str, str]]:
        return [record for _, record in self.rows()]

    # --- writing ---------------------------------------------------------------

    def ensure_header(self, extra: Iterable[str] = ()) -> list[str]:
        """Make sure every known (and ``extra``) column has a header cell; return the header."""
        header = self.header()
        wanted = list(self._columns) + [c for c in extra if c not in self._columns]
        missing = [c for c in wanted if c not in header]
        if missing:
            header = header + missing
            self._write(1, 0, [header])
        return header

    def append(self, records: Sequence[Mapping[str, str]], *, new_columns: bool = False) -> None:
        """Add rows after the last row. With ``new_columns``, unseen keys become columns."""
        if not records:
            return
        extra = [k for r in records for k in r] if new_columns else []
        header = self.ensure_header(dict.fromkeys(extra))
        start = len(self._values()) + 1
        self._write(start, 0, [self._cells(header, r) for r in records])

    def replace_all(self, records: Sequence[Mapping[str, str]]) -> None:
        """Rewrite every data row (old rows beyond the new end are blanked)."""
        header = self.ensure_header()
        old_rows = len(self._values()) - 1
        grid = [self._cells(header, r) for r in records]
        grid += [[""] * len(header)] * max(old_rows - len(grid), 0)
        if grid:
            self._write(2, 0, grid)

    def update_cells(self, sheet_row: int, header: Sequence[str], values: Mapping[str, str]) -> int:
        """Write only ``values``' columns of one row, one range per contiguous run.

        Returns the number of worksheet writes.
        """
        indexes = sorted(header.index(column) for column in values)
        runs: list[list[int]] = []
        for index in indexes:
            if runs and index == runs[-1][-1] + 1:
                runs[-1].append(index)
            else:
                runs.append([index])
        for run in runs:
            self._write(sheet_row, run[0], [[values[header[i]] for i in run]])
        return len(runs)

    # --- helpers ---------------------------------------------------------------

    @staticmethod
    def _cells(header: Sequence[str], record: Mapping[str, str]) -> list[str]:
        return [str(record.get(column, "")) for column in header]

    def _write(self, first_row: int, first_col: int, grid: list[list[str]]) -> None:
        width = max(len(row) for row in grid)
        last_row = first_row + len(grid) - 1
        range_name = (
            f"{column_letter(first_col)}{first_row}:"
            f"{column_letter(first_col + width - 1)}{last_row}"
        )
        try:
            self._worksheet.update(range_name=range_name, values=grid, value_input_option=RAW)
        except Exception as exc:
            raise RepositoryError(f"Could not write the Sheet: {type(exc).__name__}") from exc
