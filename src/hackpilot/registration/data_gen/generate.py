"""Write the deterministic fake registrations to ``data/registrations_raw.csv``.

    uv run python -m hackpilot.registration.data_gen.generate

(``uv run python -m hackpilot.seed`` writes this file and the rest of the synthetic
event.) Running it twice gives a byte-identical file.
"""

import csv
import sys
from collections.abc import Sequence
from pathlib import Path

from hackpilot.core.paths import DATA_DIR
from hackpilot.registration.data_gen.fixtures import FORM_HEADER, registrations


def write_csv(path: Path, header: Sequence[str], rows: Sequence[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(header), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(data_dir: Path = DATA_DIR) -> int:
    data_dir.mkdir(parents=True, exist_ok=True)
    regs = registrations()
    write_csv(data_dir / "registrations_raw.csv", FORM_HEADER, regs)
    print(f"Wrote {len(regs)} registrations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
