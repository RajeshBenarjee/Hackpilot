"""Canonical lists (colleges, cities, stations ...) and their CSV files.

Each file has a ``name`` column, an optional ``aliases`` column ("|"-separated) and any
extra attribute columns (``state`` for cities, ``mode`` for stations). A missing file
gives an empty list. ``abbreviations.csv`` (``abbreviation,expansion``) lists word-level
expansions applied before matching (``univ`` -> ``university``).

Shared by registration (cleaning) and judging (conflict of interest).
"""

import csv
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from hackpilot.core.paths import PROJECT_ROOT

CATALOG_DIR = PROJECT_ROOT / "data" / "catalogs"


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """A canonical value with its accepted spellings and extra attributes."""

    name: str
    aliases: tuple[str, ...] = ()
    attrs: Mapping[str, str] = field(default_factory=dict)


def load_entries(path: Path) -> tuple[CatalogEntry, ...]:
    if not path.exists():
        return ()
    entries = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            name = (row.get("name") or "").strip()
            if not name:
                continue
            aliases = tuple(a.strip() for a in (row.get("aliases") or "").split("|") if a.strip())
            attrs = {
                k: (v or "").strip()
                for k, v in row.items()
                if k not in ("name", "aliases") and k and (v or "").strip()
            }
            entries.append(CatalogEntry(name, aliases, attrs))
    return tuple(entries)


def load_abbreviations(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {
            short: full
            for row in csv.DictReader(fh)
            if (short := (row.get("abbreviation") or "").strip())
            and (full := (row.get("expansion") or "").strip())
        }
