"""Spreadsheet port: named tabs (worksheets), with gspread and in-memory adapters."""

import threading
from abc import ABC, abstractmethod
from typing import Any

from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.gspread_worksheet import GspreadWorksheet
from hackpilot.core.sheets.read_cache import ReadCache
from hackpilot.core.sheets.worksheet import InMemoryWorksheet, Worksheet

NEW_TAB_ROWS = 1000
NEW_TAB_COLS = 26


class Spreadsheet(ABC):
    @abstractmethod
    def worksheet(self, title: str) -> Worksheet:
        """The tab called ``title``, created empty if it does not exist."""

    @abstractmethod
    def titles(self) -> list[str]:
        """Names of the tabs that exist now (asked fresh each call; creates nothing)."""


class InMemorySpreadsheet(Spreadsheet):
    """Fake-mode spreadsheet. Every adapter given the same instance shares its tabs."""

    def __init__(self, tabs: dict[str, list[list[str]]] | None = None) -> None:
        self._lock = threading.Lock()
        self._tabs = {title: InMemoryWorksheet(values) for title, values in (tabs or {}).items()}

    def worksheet(self, title: str) -> InMemoryWorksheet:
        with self._lock:
            if title not in self._tabs:
                self._tabs[title] = InMemoryWorksheet()
            return self._tabs[title]

    def titles(self) -> list[str]:
        with self._lock:
            return list(self._tabs)


class GspreadSpreadsheet(Spreadsheet):
    """Live adapter over an opened ``gspread.Spreadsheet``."""

    def __init__(self, spreadsheet: Any, read_cache_seconds: float = 0) -> None:
        self._spreadsheet = spreadsheet
        self._lock = threading.Lock()
        self._cache = ReadCache(read_cache_seconds)

    def worksheet(self, title: str) -> GspreadWorksheet:
        import gspread

        with self._lock:
            try:
                try:
                    tab = self._spreadsheet.worksheet(title)
                except gspread.WorksheetNotFound:
                    tab = self._spreadsheet.add_worksheet(
                        title=title, rows=NEW_TAB_ROWS, cols=NEW_TAB_COLS
                    )
            except gspread.exceptions.GSpreadException as exc:
                raise RepositoryError(f"Cannot open Sheet tab {title!r}: {exc}") from exc
        return GspreadWorksheet(tab, self._cache)

    def titles(self) -> list[str]:
        import gspread

        try:
            return [tab.title for tab in self._spreadsheet.worksheets()]
        except gspread.exceptions.GSpreadException as exc:
            raise RepositoryError(f"Cannot list Sheet tabs: {exc}") from exc
