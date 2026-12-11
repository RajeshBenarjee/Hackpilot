"""Check that an exported Sheet CSV matches its seed. Pure checks + a small CLI.

uv run python -m hackpilot.arrival.data_gen.verify [seed.csv] [leaders.csv]
"""

import csv
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from hackpilot.arrival.adapters.sheet_schema import DATETIME_FORMAT, NO, SHEET_COLUMNS
from hackpilot.core.paths import PROJECT_ROOT

DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_SEED = DATA_DIR / "group_numbers.csv"
DEFAULT_OUTPUT = DATA_DIR / "leaders.csv"
MODES = {"train", "bus"}


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read a CSV as raw strings (no numeric inference)."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = [{k: (v or "").strip() for k, v in row.items()} for row in reader]
        return list(reader.fieldnames or []), rows


def verify_export(
    seed_rows: list[dict[str, str]], header: list[str], rows: list[dict[str, str]]
) -> list[str]:
    """Return every problem found; an empty list means the export is valid."""
    errors: list[str] = []

    if tuple(header) != SHEET_COLUMNS:
        errors.append(f"Header {header} != Sheet columns {list(SHEET_COLUMNS)}")

    if len(rows) != len(seed_rows):
        errors.append(f"Row count {len(rows)} != seed row count {len(seed_rows)}")

    seed_phones = [r.get("phone", "") for r in seed_rows]
    out_phones = [r.get("phone", "") for r in rows]
    for phone, count in Counter(out_phones).items():
        if count > 1:
            errors.append(f"Phone {phone!r} appears {count} times")
    if missing := sorted(set(seed_phones) - set(out_phones)):
        errors.append(f"Seed phones missing from output: {missing}")
    if extra := sorted(set(out_phones) - set(seed_phones)):
        errors.append(f"Output phones not in seed: {extra}")
    for i, (seed, out) in enumerate(zip(seed_rows, rows, strict=False), start=1):
        if seed.get("phone") != out.get("phone"):
            errors.append(f"Row {i}: phone {out.get('phone')!r} != seed {seed.get('phone')!r}")
        if seed.get("group_name") != out.get("group_name"):
            errors.append(f"Row {i}: group_name differs from seed")

    row_ids = [r.get("row_id", "") for r in rows]
    if len(set(row_ids)) != len(row_ids) or "" in row_ids:
        errors.append("row_id values must be present and unique")

    for i, row in enumerate(rows, start=1):
        errors.extend(f"Row {i}: {problem}" for problem in _row_problems(row))
    return errors


def _row_problems(row: dict[str, str]) -> list[str]:
    problems: list[str] = []
    if not row.get("leader_name"):
        problems.append("leader_name is empty")
    if row.get("mode") not in MODES:
        problems.append(f"mode {row.get('mode')!r} not in {sorted(MODES)}")
    if not row.get("station"):
        problems.append("station is empty")
    if not row.get("coordinator"):
        problems.append("coordinator is empty")
    try:
        datetime.strptime(row.get("expected_arrival", ""), DATETIME_FORMAT)  # noqa: DTZ007
    except ValueError:
        problems.append(f"expected_arrival {row.get('expected_arrival')!r} not {DATETIME_FORMAT}")
    if row.get("status") != "PENDING":
        problems.append(f"status {row.get('status')!r} != 'PENDING'")
    if row.get("reached") != NO:
        problems.append(f"reached {row.get('reached')!r} != {NO!r}")
    if row.get("attempts") != "0":
        problems.append(f"attempts {row.get('attempts')!r} != '0'")
    return problems


def main(argv: list[str]) -> int:
    seed_path = Path(argv[0]) if argv else DEFAULT_SEED
    output_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUTPUT
    _, seed_rows = read_csv(seed_path)
    header, rows = read_csv(output_path)
    errors = verify_export(seed_rows, header, rows)
    if errors:
        print(f"FAIL: {len(errors)} problem(s) in {output_path.name}")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(
        f"OK: {len(rows)} rows == {len(seed_rows)} seed rows; phones match seed exactly "
        f"and in order; columns match the Sheet ({len(SHEET_COLUMNS)} columns)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
