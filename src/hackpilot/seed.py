"""Write the whole synthetic event (Stage 1 demo data).

    uv run python -m hackpilot.seed            (re)write data/ inputs
    uv run python -m hackpilot.seed --reset    also delete artifacts/ (generated outputs)

Writes ``data/registrations_raw.csv`` (the fake Google Form) and ``data/synthetic/``:
event.json, rooms.csv, vehicles.csv, coordinators.csv, judges.csv, judge_styles.csv,
team_strengths.csv, arrivals.csv, feedback_responses.csv. Same bytes on every run.

The other files are derived from the *cleaned* registrations (what ingest produces), so
team ids, colleges and room demand match what the app sees. Fake mode loads them into
its in-memory tabs at startup; nothing here talks to a network.
"""

import argparse
import json
import shutil
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from hackpilot.core.paths import ARTIFACTS_DIR, DATA_DIR, SYNTHETIC_DIR
from hackpilot.core.safety import refuse_in_live
from hackpilot.registration.adapters.catalog_csv import load_catalogs, station_modes
from hackpilot.registration.config import RegistrationSettings
from hackpilot.registration.container import cleaning_rules
from hackpilot.registration.data_gen.fixtures import registrations
from hackpilot.registration.data_gen.generate import main as write_registrations
from hackpilot.registration.data_gen.generate import write_csv
from hackpilot.registration.domain import RawRegistration, clean
from hackpilot.registration.domain.entities import CleaningResult
from hackpilot.registration.domain.leaders import leader_rows
from hackpilot.registration.domain.upload import content_ids
from hackpilot.synthetic.domain import (
    Person,
    TeamInfo,
    arrival_scenarios,
    coordinators,
    event_details,
    feedback_responses,
    judge_styles,
    judges,
    rooms,
    team_strengths,
    users,
    vehicles,
)

FEEDBACK_DAY = date(2026, 12, 22)


def cleaned_registrations() -> tuple[CleaningResult, list[str]]:
    """Clean the fake form rows exactly as ingest does; also the callable team ids."""
    settings = RegistrationSettings(_env_file=None)
    rows = registrations()
    raws = [
        RawRegistration(raw_id, "form", "", row)
        for raw_id, row in zip(content_ids("F", rows), rows, strict=True)
    ]
    catalogs = load_catalogs(settings.catalog_dir)
    result = clean(raws, catalogs, cleaning_rules(settings))
    callable_rows, _ = leader_rows(result.participants, result.teams, station_modes(catalogs))
    return result, [r.row_id for r in callable_rows]


def _write(path: Path, rows: Sequence[dict[str, str]]) -> None:
    write_csv(path, list(rows[0]), rows)


def seed(data_dir: Path = DATA_DIR, synthetic_dir: Path = SYNTHETIC_DIR) -> dict[str, int]:
    write_registrations(data_dir)
    result, callable_teams = cleaned_registrations()
    people = [
        Person(p.id, p.email, p.gender.value, p.needs_accommodation, p.team_id)
        for p in result.participants
    ]
    teams = [TeamInfo(t.team_id, t.college, t.track, t.size) for t in result.teams]
    stations = sorted({p.arrival_station for p in result.participants if p.arrival_station})
    synthetic_dir.mkdir(parents=True, exist_ok=True)
    (synthetic_dir / "event.json").write_text(
        json.dumps(event_details(), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    coordinator_rows = coordinators(stations)
    judge_rows = judges(teams)
    files = {
        "rooms.csv": rooms(people),
        "vehicles.csv": vehicles(),
        "coordinators.csv": coordinator_rows,
        "judges.csv": judge_rows,
        "users.csv": users(coordinator_rows, judge_rows),
        "judge_styles.csv": judge_styles(),
        "team_strengths.csv": team_strengths(teams),
        "arrivals.csv": arrival_scenarios(callable_teams),
        "feedback_responses.csv": feedback_responses(
            [p for p in people if "@" in p.email], FEEDBACK_DAY
        ),
    }
    for name, rows in files.items():
        _write(synthetic_dir / name, rows)
    counts = {name.removesuffix(".csv"): len(rows) for name, rows in files.items()}
    counts["participants"] = len(result.participants)
    counts["teams"] = len(result.teams)
    return counts


def reset(artifacts_dir: Path = ARTIFACTS_DIR) -> bool:
    """Delete generated outputs (posters, certificates, reports, demo runs)."""
    if not artifacts_dir.exists():
        return False
    shutil.rmtree(artifacts_dir)
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m hackpilot.seed", description=__doc__)
    parser.add_argument("--reset", action="store_true", help="also delete artifacts/")
    args = parser.parse_args(argv)
    refuse_in_live("python -m hackpilot.seed")
    if args.reset and reset():
        print(f"Deleted {ARTIFACTS_DIR}")
    counts = seed()
    print("Synthetic event written to data/ and data/synthetic/:")
    for name, count in counts.items():
        print(f"  {name:<20} {count}")
    print("Start the app in fake mode to load it (nothing is saved between runs).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
