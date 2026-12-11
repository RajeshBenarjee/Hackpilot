"""Thin wrapper that makes a ``gspread.Worksheet`` satisfy our ``Worksheet`` protocol."""

from typing import Any

import gspread
from gspread.utils import ValueInputOption

from hackpilot.core.sheets.read_cache import ReadCache
from hackpilot.core.sheets.worksheet import parse_range

_INPUT_OPTIONS = {option.value: option for option in ValueInputOption}


class GspreadWorksheet:
    """``cache`` is shared by every wrapper of the same Sheet (key: the tab's title)."""

    def __init__(self, worksheet: gspread.Worksheet, cache: ReadCache | None = None) -> None:
        self._worksheet = worksheet
        self._cache = cache
        self._key = str(getattr(worksheet, "title", ""))

    def get_all_values(self) -> list[list[str]]:
        if self._cache is None:
            return self._fetch()
        return self._cache.read(self._key, self._fetch)

    def _fetch(self) -> list[list[str]]:
        return [[str(cell) for cell in row] for row in self._worksheet.get_all_values()]

    def update(self, *, range_name: str, values: list[list[str]], value_input_option: str) -> Any:
        if self._cache is not None:
            self._cache.invalidate(self._key)
        try:
            self._grow_to_fit(range_name)
            return self._worksheet.update(
                values=values,
                range_name=range_name,
                value_input_option=_INPUT_OPTIONS[value_input_option],
            )
        finally:
            if self._cache is not None:
                self._cache.invalidate(self._key)

    def _grow_to_fit(self, range_name: str) -> None:
        """Google rejects writes past the grid, so add rows/columns first."""
        try:
            _, _, last_row, last_col = parse_range(range_name)
        except ValueError:
            return  # not a simple rectangle: let gspread handle it
        extra_rows = last_row - self._worksheet.row_count
        if extra_rows > 0:
            self._worksheet.add_rows(extra_rows)
        extra_cols = last_col + 1 - self._worksheet.col_count
        if extra_cols > 0:
            self._worksheet.add_cols(extra_cols)
