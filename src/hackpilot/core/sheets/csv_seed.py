"""Fake mode: fill an empty tab from a CSV file (``data/synthetic/*.csv``)."""

import csv
from pathlib import Path

from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet


def seed_tab_from_csv(worksheet: Worksheet, csv_path: Path) -> int:
    """Copy ``csv_path`` into ``worksheet`` if the tab is empty. Returns rows added
    (0 when the tab already has a header or the file does not exist)."""
    table = SheetTable(worksheet, ())
    if table.header() or not csv_path.exists():
        return 0
    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = [dict(r) for r in reader]
        header = list(reader.fieldnames or [])
    SheetTable(worksheet, header).append(rows)
    return len(rows)
