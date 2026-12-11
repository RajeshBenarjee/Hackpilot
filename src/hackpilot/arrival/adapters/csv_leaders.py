"""Load leaders from a CSV in the Sheet's layout (e.g. data/leaders.csv)."""

import csv
from pathlib import Path

from hackpilot.arrival.adapters.sheet_mapper import RowParseError, row_to_leader
from hackpilot.arrival.domain import TeamLeader
from hackpilot.arrival.ports import RepositoryError


def load_leaders_csv(path: Path) -> list[TeamLeader]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
    except OSError as exc:
        raise RepositoryError(f"Cannot read {path.name}: {exc.strerror}") from exc
    leaders: list[TeamLeader] = []
    for line, row in enumerate(rows, start=2):
        try:
            leaders.append(row_to_leader(row))
        except RowParseError as exc:
            raise RepositoryError(f"{path.name} line {line}: {exc}") from exc
    return leaders
