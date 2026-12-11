"""Sign-ups per source from the shared Participants tab (written by registration)."""

from collections import Counter
from collections.abc import Mapping

from hackpilot.core.sheets.participants_tab import (
    PARTICIPANTS_SHARED_COLUMNS,
    PARTICIPANTS_SOURCE_COLUMN,
)
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.promotion.ports import SignupSource


class SheetSignupSource(SignupSource):
    """Reads only the shared columns (never names or contact details)."""

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, PARTICIPANTS_SHARED_COLUMNS)

    def signups_by_source(self) -> Mapping[str, int]:
        return dict(
            Counter(
                (r.get(PARTICIPANTS_SOURCE_COLUMN) or "direct").strip() or "direct"
                for r in self._table.records()
            )
        )
