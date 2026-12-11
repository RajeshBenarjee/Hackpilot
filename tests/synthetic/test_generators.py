"""The synthetic event contains every planted edge case, from the cleaned registrations."""

import csv
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from hackpilot.core.catalog import CATALOG_DIR, load_abbreviations, load_entries
from hackpilot.core.matching import CanonicalMatcher
from hackpilot.core.paths import SYNTHETIC_DIR
from hackpilot.judging.domain import CollegeNames
from hackpilot.seed import cleaned_registrations, main, reset, seed
from hackpilot.synthetic.domain import (
    Person,
    TeamInfo,
    arrival_scenarios,
    event_details,
    feedback_responses,
    judge_styles,
    judges,
    rooms,
    team_strengths,
)
from hackpilot.synthetic.domain.generators import SCENARIO_MIX, mix_counts

Cleaned = tuple[list[Person], list[TeamInfo], list[str]]


@pytest.fixture(scope="module")
def cleaned() -> Cleaned:
    result, callable_teams = cleaned_registrations()
    people = [
        Person(p.id, p.email, p.gender.value, p.needs_accommodation, p.team_id)
        for p in result.participants
    ]
    teams = [TeamInfo(t.team_id, t.college, t.track, t.size) for t in result.teams]
    return people, teams, callable_teams


def test_seed_is_byte_identical_and_matches_the_committed_files(tmp_path: Path) -> None:
    counts = seed(tmp_path, tmp_path / "synthetic")
    assert counts["participants"] == 100 and counts["teams"] == 25
    for path in sorted(SYNTHETIC_DIR.iterdir()):
        assert (tmp_path / "synthetic" / path.name).read_bytes() == path.read_bytes(), path.name


def test_rooms_fall_exactly_three_beds_short_for_women(cleaned: Cleaned) -> None:
    people, _, _ = cleaned
    found = rooms(people)
    beds = Counter[str]()
    for room in found:
        beds[room["gender"]] += int(room["capacity"])
    demand = Counter(p.gender for p in people if p.needs_accommodation)
    assert {int(r["capacity"]) for r in found} <= {1, 2, 3, 4}
    assert len({r["building"] for r in found}) == 3
    assert beds["male"] == demand["male"] + 4
    assert beds["female"] == demand["female"] - 3
    assert beds["any"] == 2 == demand["other"] + demand["undisclosed"]


def test_arrival_mix_is_realistic_and_covers_callable_teams(cleaned: Cleaned) -> None:
    _, _, callable_teams = cleaned
    rows = arrival_scenarios(callable_teams)
    assert {r["team_id"] for r in rows} == set(callable_teams)
    assert "T007" not in callable_teams and "T013" not in callable_teams
    found = Counter(r["scenario"] for r in rows)
    on_time = found["reached"] + found["on_time"] + found["provider_error_then_reached"]
    escalated = found["delayed_long"] + found["no_answer"] + found["problem"]
    assert (on_time, found["delayed_short"], escalated) == (16, 5, 2)  # 70/20/10 of 23
    assert found["provider_error_then_reached"] == 1
    assert all(0 < int(r["delay_minutes"]) < 30 for r in rows if r["scenario"] == "delayed_short")
    assert arrival_scenarios(callable_teams) == rows  # seeded


def test_mix_counts_use_largest_remainders() -> None:
    assert mix_counts(23) == {"on_time": 16, "delayed": 5, "escalated": 2}
    assert mix_counts(10) == {"on_time": 7, "delayed": 2, "escalated": 1}
    assert mix_counts(0) == {"on_time": 0, "delayed": 0, "escalated": 0}
    assert sum(mix_counts(7, SCENARIO_MIX).values()) == 7
    many = arrival_scenarios([f"T{i:03d}" for i in range(40)])
    assert {r["scenario"] for r in many} >= {"delayed_long", "no_answer", "problem"}


def test_conflicted_judges_share_a_college_with_teams_and_capacity_is_feasible(
    cleaned: Cleaned,
) -> None:
    _, teams, _ = cleaned
    found = judges(teams)
    colleges = Counter(t.college for t in teams)
    names = CollegeNames(
        CanonicalMatcher(
            load_entries(CATALOG_DIR / "colleges.csv"),
            abbreviations=load_abbreviations(CATALOG_DIR / "abbreviations.csv"),
        )
    )
    canonical = [names.canonical(j["college"]) for j in found]
    assert all(colleges[c] >= 3 for c in canonical[:3])
    assert all(colleges[c] == 0 for c in canonical[3:])
    # Written informally (as judges type them), so judging must match like registration.
    assert [j["college"] for j in found[:3]] != canonical[:3]
    per_track = Counter(t for j in found for t in j["expertise_tracks"].split("; "))
    assert set(per_track.values()) == {4}
    assert sum(int(j["max_teams"]) for j in found) >= 3 * len(teams)


def test_styles_plant_harsh_and_lenient_judges_and_strengths_cover_teams(
    cleaned: Cleaned,
) -> None:
    _, teams, _ = cleaned
    styles = Counter(s["style"] for s in judge_styles())
    assert styles == {"neutral": 8, "harsh": 2, "lenient": 2}
    assert {s["noise"] for s in judge_styles()} == {"1.0"}
    strengths = {r["team_id"]: float(r["strength"]) for r in team_strengths(teams)}
    assert set(strengths) == {t.team_id for t in teams}
    assert all(4.0 <= v <= 9.0 for v in strengths.values())
    assert team_strengths([]) == []


def test_feedback_covers_every_tone_and_uses_known_emails(cleaned: Cleaned) -> None:
    people, _, _ = cleaned
    rows = feedback_responses(people, date(2026, 12, 22))
    emails = {p.email for p in people}
    assert 0.6 * len(people) < len(rows) < len(people)
    assert all(r["Email Address"] in emails for r in rows)
    assert any(r["What did you like?"] and r["What could be better?"] for r in rows)  # mixed
    assert any(not r["What did you like?"] and not r["What could be better?"] for r in rows)
    assert {r["Overall rating (1-5)"] for r in rows} == {"2", "3", "4", "5"}


def test_event_details_are_consistent() -> None:
    event = event_details()
    assert str(event["registration_deadline"]) < str(event["start_date"])
    tracks = event["tracks"]
    assert isinstance(tracks, list) and len(tracks) == 6


def test_reset_and_main(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert reset(tmp_path / "missing") is False
    (tmp_path / "artifacts" / "x").mkdir(parents=True)
    assert reset(tmp_path / "artifacts") is True and not (tmp_path / "artifacts").exists()
    calls: list[str] = []

    def fake_seed() -> dict[str, int]:
        calls.append("seed")
        return {"teams": 25}

    def fake_reset() -> bool:
        calls.append("reset")
        return True

    monkeypatch.setattr("hackpilot.seed.seed", fake_seed)
    monkeypatch.setattr("hackpilot.seed.reset", fake_reset)
    assert main(["--reset"]) == 0
    assert calls == ["reset", "seed"] and "teams" in capsys.readouterr().out


def test_committed_csvs_use_unix_newlines() -> None:
    for path in SYNTHETIC_DIR.glob("*.csv"):
        assert b"\r\n" not in path.read_bytes(), path.name
        assert list(csv.DictReader(path.open(encoding="utf-8")))
