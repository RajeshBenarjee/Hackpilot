"""Thin wrapper that makes a ``gspread.Worksheet`` satisfy our ``Worksheet`` protocol."""

from typing import Any

import gspread
from gspread.utils import ValueInputOption

_INPUT_OPTIONS = {option.value: option for option in ValueInputOption}


class GspreadWorksheet:
    def __init__(self, worksheet: gspread.Worksheet) -> None:
        self._worksheet = worksheet

    def get_all_values(self) -> list[list[str]]:
        return [[str(cell) for cell in row] for row in self._worksheet.get_all_values()]

    def update(self, *, range_name: str, values: list[list[str]], value_input_option: str) -> Any:
        return self._worksheet.update(
            values=values,
            range_name=range_name,
            value_input_option=_INPUT_OPTIONS[value_input_option],
        )
