"""Write the deterministic fake data files under ``data/``.

    uv run python -m hackpilot.registration.data_gen.generate

Writes ``registrations_raw.csv`` (fake-mode Google Form tab), ``rooms.csv`` and
``judges.csv``. Running it twice gives byte-identical files.
"""

import csv
import sys
from collections.abc import Sequence
from pathlib import Path

from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.registration.data_gen.fixtures import FORM_HEADER, judges, registrations, rooms

DATA_DIR = PROJECT_ROOT / "data"


def write_csv(path: Path, header: Sequence[str], rows: Sequence[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(header), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(data_dir: Path = DATA_DIR) -> int:
    data_dir.mkdir(parents=True, exist_ok=True)
    regs = registrations()
    write_csv(data_dir / "registrations_raw.csv", FORM_HEADER, regs)
    room_rows = rooms()
    write_csv(data_dir / "rooms.csv", list(room_rows[0]), room_rows)
    judge_rows = judges()
    write_csv(data_dir / "judges.csv", list(judge_rows[0]), judge_rows)
    print(f"Wrote {len(regs)} registrations, {len(room_rows)} rooms, {len(judge_rows)} judges")
    return 0


if __name__ == "__main__":
    sys.exit(main())
