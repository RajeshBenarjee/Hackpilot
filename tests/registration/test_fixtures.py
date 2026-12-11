"""The committed fake data is reproducible and contains exactly the planted dirt."""

from datetime import date
from pathlib import Path

import phonenumbers

from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.registration.adapters.catalog_csv import load_catalogs, station_modes
from hackpilot.registration.data_gen import fixtures
from hackpilot.registration.data_gen.generate import main as generate
from hackpilot.registration.domain import CleaningRules, clean, parse_upload
from hackpilot.registration.domain.leaders import leader_rows
from hackpilot.registration.services.analytics import report_to_dict

DATA = PROJECT_ROOT / "data"


def test_generator_reproduces_the_committed_files(tmp_path: Path) -> None:
    assert generate(tmp_path) == 0
    for name in ("registrations_raw.csv", "rooms.csv", "judges.csv"):
        assert (tmp_path / name).read_bytes() == (DATA / name).read_bytes(), name


def test_clean_people_have_valid_phones() -> None:
    rows = fixtures.registrations()
    bad = set(fixtures.BAD_PHONES.values())
    for r in rows:
        if r["Phone Number"] and r["Phone Number"] not in bad:
            parsed = phonenumbers.parse(r["Phone Number"], "IN")
            assert phonenumbers.is_valid_number(parsed), r["Phone Number"]


def test_planted_dirt_is_found_exactly() -> None:
    raws = parse_upload((DATA / "registrations_raw.csv").read_text(encoding="utf-8"), "seed")
    catalogs = load_catalogs(DATA / "catalogs")
    result = clean(raws, catalogs, CleaningRules(event_date=date(2026, 12, 20)))
    report = report_to_dict(result.report)
    assert (report["raw_rows"], report["participants"], report["teams"]) == (111, 100, 25)
    assert report["rejected_by_reason"] == {
        "MISSING_CONTACT": 1,
        "MISSING_NAME": 1,
        "NO_CONSENT": 3,
    }
    assert report["duplicates_merged"] == 6
    assert {m["matched_on"] for m in report["merges"]} == {"email", "phone"}
    assert report["issue_counts"] == {
        "DUPLICATE_MERGED": 6,
        "INVALID_ARRIVAL_TIME": 2,
        "INVALID_PHONE": 6,
        "MISSING_COLLEGE": 3,
        "TEAM_MULTIPLE_LEADERS": 4,
        "TEAM_NO_LEADER": 4,
        "TEAM_TOO_LARGE": 5,
        "UNMATCHED_COLLEGE": 2,
    }
    assert report["team_issue_counts"] == {
        "TEAM_MULTIPLE_LEADERS": 1,
        "TEAM_NO_LEADER": 1,
        "TEAM_TOO_LARGE": 1,
    }
    assert report["standardized"]["college"] == 8 and report["standardized"]["email"] == 2
    rows, skipped = leader_rows(result.participants, result.teams, station_modes(catalogs))
    assert len(rows) == 23 and {s.team_id for s in skipped} == {"T007", "T013"}
    # the same two teams are action items in the cleaning report, with the reason
    assert {(a.team_id, a.reason) for a in result.report.action_items} == {
        ("T007", "team has no leader: mark one member as leader"),
        ("T013", "team has 2 leaders: mark exactly one as leader"),
    }


def test_rooms_and_judges_for_later_milestones() -> None:
    rooms = fixtures.rooms()
    assert len(rooms) == 36 and {r["gender"] for r in rooms} == {"male", "female", "any"}
    judges = fixtures.judges()
    assert len(judges) == 12 and all(j["email"].endswith("@example.org") for j in judges)
