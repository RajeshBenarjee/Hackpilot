"""Check a filled event file and copy it into its Google Sheet tab.

    uv run python scripts/load_tab.py rooms --check      check only, writes nothing
    uv run python scripts/load_tab.py rooms              load into an empty tab
    uv run python scripts/load_tab.py rooms --replace    overwrite the tab's rows

Kinds: rooms, vehicles, coordinators, judges, users. Reads data/event/<kind>.csv (copy
it from data/templates/ first; --file to use another path). Rows whose first cell starts
with "#" are examples and are skipped. Problems are reported by row number and column,
never with the row's contents. Nothing is written while any row has a problem.
"""

import argparse
import csv
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hackpilot.app import AppSettings
from hackpilot.core.auth.users import USERS_COLUMNS, Role
from hackpilot.core.config import Mode
from hackpilot.core.paths import DATA_DIR
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.core.sheets.table import SheetTable
from hackpilot.judging.adapters.sheet_store import JUDGE_COLUMNS
from hackpilot.logistics.adapters.sheet_data import (
    COORDINATOR_COLUMNS,
    ROOM_COLUMNS,
    VEHICLE_COLUMNS,
)
from hackpilot.logistics.domain.entities import RoomGender
from hackpilot.registration.adapters.catalog_csv import load_catalogs

EVENT_DIR = DATA_DIR / "event"
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class Kind:
    columns: tuple[str, ...]
    tab: str  # AppSettings attribute naming the Sheet tab
    key: str  # column that must be filled and unique


KINDS: dict[str, Kind] = {
    "rooms": Kind(ROOM_COLUMNS, "rooms_tab", "room_id"),
    "vehicles": Kind(VEHICLE_COLUMNS, "vehicles_tab", "vehicle_id"),
    "coordinators": Kind(COORDINATOR_COLUMNS, "coordinators_tab", "name"),
    "judges": Kind(JUDGE_COLUMNS, "judges_tab", "judge_id"),
    "users": Kind(USERS_COLUMNS, "users_tab", "email"),
}


@dataclass
class Report:
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def bad(self, line: int, column: str, why: str) -> None:
        self.problems.append(f"row {line}, {column}: {why}")


def read_rows(path: Path) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    """Header and (file line, row) pairs, without "#" example rows and blank rows."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = [h.strip() for h in next(reader, [])]
        rows = []
        for line, cells in enumerate(reader, start=2):
            if not any(c.strip() for c in cells) or cells[0].strip().startswith("#"):
                continue
            rows.append((line, {h: (c or "").strip() for h, c in zip(header, cells, strict=False)}))
    return header, rows


def _positive_int(value: str) -> bool:
    return value.isdigit() and int(value) > 0


def check(
    kind: str,
    header: Sequence[str],
    rows: Sequence[tuple[int, Mapping[str, str]]],
    stations: set[str],
    tracks: set[str],
) -> Report:
    spec = KINDS[kind]
    report = Report()
    missing = [c for c in spec.columns if c not in header]
    if missing:
        report.problems.append(f"missing columns: {', '.join(missing)}")
        return report
    if not rows:
        report.problems.append("no rows to load (only examples or empty)")
    seen: set[str] = set()
    for line, r in rows:
        key = r.get(spec.key, "").lower()
        if not key:
            report.bad(line, spec.key, "empty")
        elif key in seen:
            report.bad(line, spec.key, "used twice")
        seen.add(key)
        if kind in ("rooms", "vehicles") and not _positive_int(r["capacity"]):
            report.bad(line, "capacity", "must be a whole number above 0")
        if kind == "rooms" and r["gender"].lower() not in {g.value for g in RoomGender}:
            report.bad(line, "gender", "must be male, female or any")
        if kind in ("coordinators", "users") and r["station"] and r["station"] not in stations:
            report.bad(line, "station", "not a station name from the stations catalog")
        if kind == "coordinators":
            if not r["station"]:
                report.bad(line, "station", "empty")
            if r["chat_id"] and not r["chat_id"].lstrip("-").isdigit():
                report.bad(line, "chat_id", "must be the numeric Telegram chat id")
            elif not r["chat_id"]:
                report.notes.append(f"row {line}: no chat_id, so no Telegram pickup messages")
        if kind in ("judges", "users") and not EMAIL.match(r["email"]):
            report.bad(line, "email", "not an email address")
        if kind == "judges":
            if r["max_teams"] and not _positive_int(r["max_teams"]):
                report.bad(line, "max_teams", "must be a whole number above 0")
            for track in filter(None, (t.strip() for t in r["expertise_tracks"].split(";"))):
                if track not in tracks:
                    report.notes.append(f"row {line}: track {track!r} is not in tracks.csv")
        if kind == "users":
            role = r["role"].lower()
            if role not in {x.value for x in Role}:
                report.bad(line, "role", "must be admin, coordinator or judge")
            if not r["password_hash"].startswith("$2"):
                report.bad(line, "password_hash", "paste the output of hash_password.py")
            if role == Role.COORDINATOR and not r["station"]:
                report.bad(line, "station", "a coordinator needs their station")
            if role == Role.JUDGE and not r["judge_id"]:
                report.bad(line, "judge_id", "a judge needs their judge_id from the Judges tab")
    return report


def load(
    kind: str,
    path: Path,
    spreadsheet: Spreadsheet,
    tab: str,
    *,
    stations: set[str],
    tracks: set[str],
    replace: bool = False,
    check_only: bool = False,
) -> Report:
    header, rows = read_rows(path)
    report = check(kind, header, rows, stations, tracks)
    if report.problems or check_only:
        return report
    if tab in spreadsheet.titles():
        existing = SheetTable(spreadsheet.worksheet(tab), ()).records()
        if existing and not replace:
            report.problems.append(
                f"tab {tab!r} already has {len(existing)} rows; add --replace to overwrite them"
            )
            return report
    table = SheetTable(spreadsheet.worksheet(tab), KINDS[kind].columns)
    table.replace_all([{c: r.get(c, "") for c in KINDS[kind].columns} for _line, r in rows])
    report.notes.append(f"wrote {len(rows)} rows to tab {tab!r}")
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/load_tab.py", description=__doc__)
    parser.add_argument("kind", choices=sorted(KINDS))
    parser.add_argument("--file", type=Path, help="default: data/event/<kind>.csv")
    parser.add_argument("--check", action="store_true", help="check only, write nothing")
    parser.add_argument("--replace", action="store_true", help="overwrite existing rows")
    args = parser.parse_args(argv)
    path = args.file or EVENT_DIR / f"{args.kind}.csv"
    if not path.is_file():
        print(f"No file {path}. Copy data/templates/{args.kind}.csv there and fill it in.")
        return 1
    settings = AppSettings(mode=Mode.LIVE)
    catalogs = load_catalogs(settings.catalog_dir, settings.event_catalog_dir)
    stations = {s.name for s in catalogs.stations}
    tracks = {t.name for t in catalogs.tracks}
    if args.check:
        header, rows = read_rows(path)
        report = check(args.kind, header, rows, stations, tracks)
    else:
        from hackpilot.core.wiring import open_spreadsheet

        report = load(
            args.kind,
            path,
            open_spreadsheet(settings),
            getattr(settings, KINDS[args.kind].tab),
            stations=stations,
            tracks=tracks,
            replace=args.replace,
        )
    for note in report.notes:
        print(f"note  {note}")
    for problem in report.problems:
        print(f"FIX   {problem}")
    if not report.problems:
        print("ok" if args.check else "done")
    return 1 if report.problems else 0


if __name__ == "__main__":
    sys.exit(main())
