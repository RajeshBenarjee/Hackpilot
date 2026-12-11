from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from hackpilot.arrival.adapters.google_sheet_repository import GoogleSheetRepository
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.leaders_tab import LEADERS_COLUMNS, OWNER_COLUMN
from hackpilot.core.sheets.worksheet import InMemoryWorksheet
from hackpilot.registration.adapters.catalog_csv import load_catalogs, station_modes
from hackpilot.registration.adapters.records import record_to_participant, record_to_team
from hackpilot.registration.adapters.sheet_stores import (
    SheetFormSource,
    SheetLeaderBoard,
    SheetParticipantStore,
    SheetRawRegistrationStore,
)
from hackpilot.registration.domain import RawRegistration, UploadError, clean, parse_upload
from hackpilot.registration.domain.leaders import LeaderRow
from tests.registration.helpers import CATALOGS, RULES, raw, row

IST = ZoneInfo("Asia/Kolkata")


def test_raw_store_appends_new_ids_only_and_keeps_every_column() -> None:
    ws = InMemoryWorksheet()
    store = SheetRawRegistrationStore(ws)
    a = RawRegistration("F00002", "form", "t1", {"Full Name": "Asha", "Email Address": "a@x.io"})
    b = RawRegistration("U-1", "upload", "t2", {"name": "Ravi", "city": "Pune"})
    assert store.append_raw([a, b, a]) == 2
    assert store.append_raw([a]) == 0
    assert ws.get_all_values()[0] == [
        "raw_id",
        "origin",
        "received_at",
        "Full Name",
        "Email Address",
        "name",
        "city",
    ]
    assert store.list_raw() == [a, b]  # blanks from other sources' columns are dropped


def test_form_source_gives_stable_row_ids() -> None:
    ws = InMemoryWorksheet(
        [
            ["Timestamp", "Full Name"],
            ["2026-11-01 10:00:00", "Asha"],
            ["", ""],
            ["2026-11-02 10:00:00", "Ravi"],
        ]
    )
    rows = SheetFormSource(ws).fetch()
    assert [(r.received_at, r.data["Full Name"]) for r in rows] == [
        ("2026-11-01 10:00:00", "Asha"),
        ("2026-11-02 10:00:00", "Ravi"),
    ]
    assert all(r.raw_id.startswith("F-") and len(r.raw_id) == 14 for r in rows)
    # Sorting the tab (here: newest first) keeps every id.
    resorted = InMemoryWorksheet(
        [
            ["Timestamp", "Full Name"],
            ["2026-11-02 10:00:00", "Ravi"],
            ["2026-11-01 10:00:00", "Asha"],
        ]
    )
    assert {r.raw_id for r in SheetFormSource(resorted).fetch()} == {r.raw_id for r in rows}


def test_participant_store_round_trips() -> None:
    result = clean(
        [
            raw(row()),
            raw(
                row(
                    name="ravi",
                    email="r@example.com",
                    phone="",
                    role="member",
                    arrival_time="",
                    arrival_station="",
                )
            ),
        ],
        CATALOGS,
        RULES,
    )
    store = SheetParticipantStore(InMemoryWorksheet(), InMemoryWorksheet())
    store.save(result.participants, result.teams)
    assert tuple(store.participants()) == result.participants
    assert tuple(store.teams()) == result.teams
    store.save(result.participants[:1], ())
    assert len(store.participants()) == 1 and store.teams() == []


def test_malformed_records_raise_repository_errors() -> None:
    with pytest.raises(RepositoryError, match="participant"):
        record_to_participant({"id": "P1", "gender": "robot"})
    with pytest.raises(RepositoryError, match="team"):
        record_to_team({"team_id": "T1", "size": "four"})
    with pytest.raises(RepositoryError):
        record_to_participant({"name": "no id"})


def leader(row_id: str = "T001", **kw: object) -> LeaderRow:
    fields: dict[str, object] = {
        "row_id": row_id,
        "leader_name": "Asha Rao",
        "phone": "+919876543210",
        "group_name": "Byte Me",
        "mode": "train",
        "station": "Secunderabad Junction",
        "expected_arrival": datetime(2026, 12, 20, 9, 30, tzinfo=IST),
    }
    return LeaderRow(**(fields | kw))  # type: ignore[arg-type]


def test_leader_board_inserts_then_reruns_without_writes() -> None:
    ws = InMemoryWorksheet()
    board = SheetLeaderBoard(ws)
    first = board.upsert([leader("T001"), leader("T002", leader_name="Ravi")])
    assert (first.inserted, first.updated, first.unchanged, first.writes) == (2, 0, 0, 1)
    values = ws.get_all_values()
    assert tuple(values[0]) == (*LEADERS_COLUMNS, OWNER_COLUMN)
    record = dict(zip(values[0], values[1], strict=True))
    assert record[OWNER_COLUMN] == "registration"
    assert record["status"] == "PENDING" and record["attempts"] == "0" and record["reached"] == "no"
    assert record["expected_arrival"] == "2026-12-20 09:30"
    writes_before = ws.update_count
    again = board.upsert([leader("T001"), leader("T002", leader_name="Ravi")])
    assert (again.inserted, again.updated, again.unchanged, again.writes) == (0, 0, 2, 0)
    assert ws.update_count == writes_before
    leaders = GoogleSheetRepository(ws).list_all()  # arrival can read every synced row
    assert [(x.row_id, x.name, x.mode.value) for x in leaders] == [
        ("T001", "Asha Rao", "train"),
        ("T002", "Ravi", "train"),
    ]


def test_leader_board_updates_only_registration_columns() -> None:
    ws = InMemoryWorksheet()
    board = SheetLeaderBoard(ws)
    board.upsert([leader()])
    repo = GoogleSheetRepository(ws)
    called = repo.get("T001").start_call()
    repo.update(called)  # arrival: status CALLING, attempts 1
    header = ws.get_all_values()[0]
    coordinator_col = header.index("coordinator")
    ws.update(
        range_name=f"{chr(65 + coordinator_col)}2:{chr(65 + coordinator_col)}2",
        values=[["Priya Sharma"]],
        value_input_option="RAW",
    )  # a human assigns a coordinator

    result = board.upsert([leader(station="Kacheguda", phone="+919123456780")])
    assert (result.updated, result.writes) == (1, 2)  # phone and station: two separate runs
    after = repo.get("T001")
    assert (after.station, after.phone) == ("Kacheguda", "+919123456780")
    assert (after.status.value, after.attempts, after.coordinator) == ("CALLING", 1, "Priya Sharma")


def test_leader_board_never_touches_rows_it_did_not_create() -> None:
    """Live safety: an organizer typed rows into an existing 16-column Leaders tab."""
    manual = {
        "row_id": "T001",  # same id as a team
        "leader_name": "Manual Entry",
        "phone": "9000000099",
        "group_name": "VIP guests",
        "mode": "bus",
        "station": "MGBS",
        "expected_arrival": "2026-12-20 08:00",
        "coordinator": "Priya",
        "status": "CONFIRMED",
        "reached": "yes",
        "attempts": "2",
    }
    same_leader = manual | {
        "row_id": "L900",
        "leader_name": "Asha (typed)",
        "phone": "098765 43210",
    }  # T003's leader, other format
    unrelated = manual | {"row_id": "L901", "phone": "9000000098"}
    ws = InMemoryWorksheet(
        [list(LEADERS_COLUMNS)]
        + [[r.get(c, "") for c in LEADERS_COLUMNS] for r in (manual, same_leader, unrelated)]
    )
    manual_rows = [row[: len(LEADERS_COLUMNS)] for row in ws.get_all_values()[1:4]]
    board = SheetLeaderBoard(ws)
    teams = [
        leader("T001", phone="+919111111111"),
        leader("T002", phone="+919222222222", leader_name="Ravi"),
        leader("T003"),  # phone +919876543210, already typed in as L900
    ]
    for _ in range(2):
        result = board.upsert(teams)
        assert dict(result.conflicts) == {
            "T001": "row T001 exists and was not created by registration",
            "T003": "leader is already on the tab as L900 (not ours)",
        }
    values = ws.get_all_values()
    assert values[0] == [*LEADERS_COLUMNS, OWNER_COLUMN]  # column appended, nothing moved
    assert [row[: len(LEADERS_COLUMNS)] for row in values[1:4]] == manual_rows
    assert [row[-1] for row in values[1:4]] == ["", "", ""]
    assert [row[0] for row in values] == ["row_id", "T001", "L900", "L901", "T002"]
    assert values[4][-1] == "registration"


def test_upload_parsing() -> None:
    text = "﻿Full Name,Email\nAsha,a@x.io\n,\nAsha,a@x.io\nRavi,r@x.io\n"
    rows = parse_upload(text, "2026-11-01T00:00:00")
    assert [r.data for r in rows] == [
        {"Full Name": "Asha", "Email": "a@x.io"},
        {"Full Name": "Asha", "Email": "a@x.io"},
        {"Full Name": "Ravi", "Email": "r@x.io"},
    ]
    assert len({r.raw_id for r in rows}) == 3  # identical rows still get distinct ids
    assert [r.raw_id for r in parse_upload(text, "later")] == [r.raw_id for r in rows]
    assert {r.origin for r in rows} == {"upload"}
    with pytest.raises(UploadError):
        parse_upload("", "now")
    with pytest.raises(UploadError):
        parse_upload(" , \n1,2\n", "now")


def test_upload_ignores_cells_beyond_the_header() -> None:
    rows = parse_upload("name,email\nAsha,a@x.io,extra\n", "now")
    assert rows[0].data == {"name": "Asha", "email": "a@x.io"}


def test_catalog_loader(tmp_path: Path) -> None:
    (tmp_path / "stations.csv").write_text(
        "name,mode,aliases\nSecunderabad Junction,train,SC| Secunderabad \n,bus,\n",
        encoding="utf-8",
    )
    catalogs = load_catalogs(tmp_path)
    (sc,) = catalogs.stations
    assert (sc.name, sc.aliases, dict(sc.attrs)) == (
        "Secunderabad Junction",
        ("SC", "Secunderabad"),
        {"mode": "train"},
    )
    assert catalogs.colleges == ()  # missing file
    assert station_modes(catalogs) == {"Secunderabad Junction": "train"}


def test_event_catalog_adds_entries_and_aliases_and_skips_examples(tmp_path: Path) -> None:
    base, event = tmp_path / "base", tmp_path / "event"
    base.mkdir()
    event.mkdir()
    (base / "colleges.csv").write_text("name,aliases\nOsmania University,OU\n", encoding="utf-8")
    (base / "abbreviations.csv").write_text("abbreviation,expansion\nuniv,university\n", "utf-8")
    (event / "colleges.csv").write_text(
        "name,aliases\n# Example: Some College,SC\nosmania university,Osmania Univ|OU\n"
        "CVR College of Engineering,CVR\n",
        encoding="utf-8",
    )
    (event / "abbreviations.csv").write_text(
        "abbreviation,expansion\n# engg,example\nengg,engineering\n", encoding="utf-8"
    )
    catalogs = load_catalogs(base, event)
    assert [(c.name, c.aliases) for c in catalogs.colleges] == [
        ("Osmania University", ("OU", "Osmania Univ")),
        ("CVR College of Engineering", ("CVR",)),
    ]
    assert catalogs.abbreviations == {"univ": "university", "engg": "engineering"}
    assert load_catalogs(base, tmp_path / "missing").colleges == load_catalogs(base).colleges


def test_shipped_event_catalog_templates_hold_only_examples() -> None:
    from hackpilot.core.catalog import CATALOG_DIR

    catalogs = load_catalogs(CATALOG_DIR, CATALOG_DIR / "event")
    assert catalogs.colleges == load_catalogs(CATALOG_DIR).colleges
    assert catalogs.cities == load_catalogs(CATALOG_DIR).cities


def test_event_catalog_dir_is_relative_to_the_project() -> None:
    from hackpilot.core.config import CoreSettings
    from hackpilot.core.paths import PROJECT_ROOT

    settings = CoreSettings(_env_file=None, event_catalog_dir="data/catalogs/event")  # type: ignore[call-arg, arg-type]
    assert settings.event_catalog_dir == PROJECT_ROOT / "data" / "catalogs" / "event"


def test_project_catalogs_load() -> None:
    from hackpilot.core.paths import PROJECT_ROOT

    catalogs = load_catalogs(PROJECT_ROOT / "data" / "catalogs")
    assert len(catalogs.colleges) >= 15 and len(catalogs.stations) >= 5
    assert set(station_modes(catalogs).values()) == {"train", "bus"}


def test_abbreviation_table_loads(tmp_path: Path) -> None:
    (tmp_path / "abbreviations.csv").write_text(
        "abbreviation,expansion\nUniv , university\n,missing\nengg,\n", encoding="utf-8"
    )
    assert load_catalogs(tmp_path).abbreviations == {"Univ": "university"}
    assert load_catalogs(tmp_path / "nowhere").abbreviations == {}
    project = load_catalogs(PROJECT_ROOT / "data" / "catalogs").abbreviations
    assert project["univ"] == "university" and project["jn"] == "junction"
