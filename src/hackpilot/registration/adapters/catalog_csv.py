"""Load canonical lists (colleges, cities, states, stations, tracks, skills) from CSV.

Each file has a ``name`` column, an optional ``aliases`` column ("|"-separated)
and any extra attribute columns (``state`` for cities, ``mode`` for stations).
A missing file gives an empty list.
"""

import csv
from pathlib import Path

from hackpilot.registration.domain import CatalogEntry, Catalogs

FILES = {
    "colleges": "colleges.csv",
    "cities": "cities.csv",
    "states": "states.csv",
    "stations": "stations.csv",
    "tracks": "tracks.csv",
    "skills": "skills.csv",
}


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


def load_catalogs(directory: Path) -> Catalogs:
    return Catalogs(**{field: load_entries(directory / file) for field, file in FILES.items()})


def station_modes(catalogs: Catalogs) -> dict[str, str]:
    return {e.name: e.attrs.get("mode", "") for e in catalogs.stations}
