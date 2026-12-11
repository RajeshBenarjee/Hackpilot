"""Turn Data Designer records into Sheet rows. Pure: no pandas, no data_designer."""

import csv
import math
import numbers
from collections.abc import Iterable, Mapping
from pathlib import Path

from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.data_gen.exceptions import ExportError

GENERATED_COLUMNS = (
    "phone",
    "group_name",
    "leader_name",
    "mode",
    "station",
    "expected_arrival",
    "coordinator",
    "status",
    "reached",
    "attempts",
)


def phone_cell(value: object) -> str:
    """Render a phone value read back from the dataset as text.

    Seed CSVs are read with numeric inference, so a 10-digit phone comes back
    as ``int``. Floats mean a NaN or lost precision somewhere: refuse them
    rather than writing ``9989609980.0``.
    """
    if isinstance(value, bool):
        raise ExportError(f"Phone is a boolean: {value!r}")
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        detail = "missing" if math.isnan(float(value)) else "a float"
        raise ExportError(f"Phone is {detail} ({value!r}); fix data/group_numbers.csv")
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise ExportError(f"Phone is missing or invalid: {value!r}")


def _text(value: object) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value)


def build_sheet_rows(records: Iterable[Mapping[str, object]]) -> list[dict[str, str]]:
    """Map generated records to Sheet rows, in ``SHEET_COLUMNS`` order.

    Adds a sequential ``row_id`` (L001, L002, ...) and blank update columns.
    """
    rows: list[dict[str, str]] = []
    for index, record in enumerate(records, start=1):
        missing = [c for c in GENERATED_COLUMNS if c not in record]
        if missing:
            raise ExportError(f"Record {index} is missing columns: {missing}")
        values = {c: _text(record[c]) for c in GENERATED_COLUMNS}
        values["phone"] = phone_cell(record["phone"])
        values["row_id"] = f"L{index:03d}"
        rows.append({column: values.get(column, "") for column in SHEET_COLUMNS})
    return rows


def write_sheet_csv(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SHEET_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
