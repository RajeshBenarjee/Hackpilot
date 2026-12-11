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


def _read_entries(path: Path | None) -> list[CatalogEntry]:
    if path is None or not path.exists():
        return []
    entries = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            name = (row.get("name") or "").strip()
            if not name or name.startswith("#"):  # "#" rows are examples/comments
                continue
            aliases = tuple(a.strip() for a in (row.get("aliases") or "").split("|") if a.strip())
            attrs = {
                k: (v or "").strip()
                for k, v in row.items()
                if k not in ("name", "aliases") and k and (v or "").strip()
            }
            entries.append(CatalogEntry(name, aliases, attrs))
    return entries


def load_entries(path: Path, extra: Path | None = None) -> tuple[CatalogEntry, ...]:
    """Entries of ``path``, then those of ``extra`` (an event's own list). An extra entry
    with an existing name adds its aliases and attributes to that entry."""
    merged: dict[str, CatalogEntry] = {}
    for entry in [*_read_entries(path), *_read_entries(extra)]:
        key = entry.name.casefold()
        old = merged.get(key)
        if old is None:
            merged[key] = entry
            continue
        aliases = old.aliases + tuple(a for a in entry.aliases if a not in old.aliases)
        merged[key] = CatalogEntry(old.name, aliases, {**old.attrs, **entry.attrs})
    return tuple(merged.values())


def load_abbreviations(path: Path, extra: Path | None = None) -> dict[str, str]:
    found: dict[str, str] = {}
    for source in (path, extra):
        if source is None or not source.exists():
            continue
        with source.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                short = (row.get("abbreviation") or "").strip()
                full = (row.get("expansion") or "").strip()
                if short and full and not short.startswith("#"):
                    found[short] = full
    return found
