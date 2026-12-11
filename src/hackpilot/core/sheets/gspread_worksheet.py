"""Thin wrapper that makes a ``gspread.Worksheet`` satisfy our ``Worksheet`` protocol."""

from typing import Any

import gspread
from gspread.utils import ValueInputOption

from hackpilot.core.sheets.worksheet import parse_range

_INPUT_OPTIONS = {option.value: option for option in ValueInputOption}


class GspreadWorksheet:
    def __init__(self, worksheet: gspread.Worksheet) -> None:
        self._worksheet = worksheet

    def get_all_values(self) -> list[list[str]]:
        return [[str(cell) for cell in row] for row in self._worksheet.get_all_values()]

    def update(self, *, range_name: str, values: list[list[str]], value_input_option: str) -> Any:
        self._grow_to_fit(range_name)
        return self._worksheet.update(
            values=values,
            range_name=range_name,
            value_input_option=_INPUT_OPTIONS[value_input_option],
        )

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
