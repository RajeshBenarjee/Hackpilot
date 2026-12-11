"""The worksheet protocol every Sheet-backed adapter uses, plus an in-memory version.

A range is A1 notation for a rectangle, e.g. ``A2:P2`` or ``B5:G5``.
"""

import re
import threading
from typing import Any, Protocol

_CELL_RANGE = re.compile(r"^([A-Z]+)(\d+):([A-Z]+)(\d+)$")


class Worksheet(Protocol):
    """The subset of ``gspread.Worksheet`` our adapters use."""

    def get_all_values(self) -> list[list[str]]: ...

    def update(
        self, *, range_name: str, values: list[list[str]], value_input_option: str
    ) -> Any: ...


def column_letter(index: int) -> str:
    """0-based column index -> A1 letters (0 -> A, 26 -> AA)."""
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def column_index(letters: str) -> int:
    """A1 letters -> 0-based column index (A -> 0, AA -> 26)."""
    index = 0
    for char in letters:
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1


def parse_range(range_name: str) -> tuple[int, int, int, int]:
    """``"B2:D5"`` -> (first_row, first_col, last_row, last_col); rows 1-based, cols 0-based."""
    match = _CELL_RANGE.match(range_name)
    if match is None:
        raise ValueError(f"Unsupported range {range_name!r}")
    first_col, first_row, last_col, last_row = match.groups()
    return int(first_row), column_index(first_col), int(last_row), column_index(last_col)


class InMemoryWorksheet:
    """A worksheet held in memory: the fake-mode stand-in for a Google Sheet tab."""

    def __init__(self, values: list[list[str]] | None = None) -> None:
        self._values = [list(row) for row in values or []]
        self._lock = threading.Lock()
        self.update_count = 0

    def get_all_values(self) -> list[list[str]]:
        with self._lock:
            width = max((len(row) for row in self._values), default=0)
            rows = [row + [""] * (width - len(row)) for row in self._values]
        while rows and not any(rows[-1]):
            rows.pop()  # like gspread: trailing empty rows are not returned
        return rows

    def update(self, *, range_name: str, values: list[list[str]], value_input_option: str) -> Any:
        first_row, first_col, last_row, last_col = parse_range(range_name)
        if len(values) > last_row - first_row + 1 or any(
            len(row) > last_col - first_col + 1 for row in values
        ):
            raise ValueError(f"Values do not fit in {range_name}")
        with self._lock:
            self.update_count += 1
            for offset, row in enumerate(values):
                index = first_row - 1 + offset
                while len(self._values) <= index:
                    self._values.append([])
                target = self._values[index]
                needed = first_col + len(row)
                target.extend([""] * (needed - len(target)))
                target[first_col:needed] = [str(cell) for cell in row]
        return {}
