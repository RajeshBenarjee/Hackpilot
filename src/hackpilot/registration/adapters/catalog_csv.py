"""Load canonical lists (colleges, cities, states, stations, tracks, skills) from CSV.

Each file has a ``name`` column, an optional ``aliases`` column ("|"-separated)
and any extra attribute columns (``state`` for cities, ``mode`` for stations).
A missing file gives an empty list.

``abbreviations.csv`` (``abbreviation,expansion``) lists word-level expansions
applied to input and catalog spellings before matching (``univ`` -> ``university``).
"""

from pathlib import Path

from hackpilot.core.catalog import load_abbreviations, load_entries
from hackpilot.registration.domain import Catalogs

__all__ = ["FILES", "load_abbreviations", "load_catalogs", "load_entries", "station_modes"]

FILES = {
    "colleges": "colleges.csv",
    "cities": "cities.csv",
    "states": "states.csv",
    "stations": "stations.csv",
    "tracks": "tracks.csv",
    "skills": "skills.csv",
}


def load_catalogs(directory: Path) -> Catalogs:
    entries = {field: load_entries(directory / file) for field, file in FILES.items()}
    return Catalogs(**entries, abbreviations=load_abbreviations(directory / "abbreviations.csv"))


def station_modes(catalogs: Catalogs) -> dict[str, str]:
    return catalogs.station_modes()
