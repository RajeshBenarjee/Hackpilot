"""scripts/load_tab.py: event files are checked, then copied into their Sheet tab."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
from hackpilot.core.sheets.table import SheetTable

STATIONS = {"Secunderabad Junction", "Kacheguda"}
TRACKS = {"AI/ML", "FinTech"}
HASH = "$2b$12$abcdefghijklmnopqrstuuJ1yWv1k6xQe0o3Zp3eYk7m5y8Zb6c1e"


def script() -> ModuleType:
    path = PROJECT_ROOT / "scripts" / "load_tab.py"
    spec = importlib.util.spec_from_file_location("load_tab", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "event.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_every_template_has_its_tab_columns_and_only_an_example(tmp_path: Path) -> None:
    load_tab = script()
    for kind, spec in load_tab.KINDS.items():
        header, rows = load_tab.read_rows(PROJECT_ROOT / "data" / "templates" / f"{kind}.csv")
        assert tuple(header) == spec.columns, kind
        assert rows == [], kind


def test_rooms_load_into_an_empty_tab_and_refuse_to_overwrite(tmp_path: Path) -> None:
    load_tab = script()
    sheet = InMemorySpreadsheet()
    path = write(
        tmp_path,
        "room_id,building,floor,capacity,gender\n# A0,x,1,1,any\nA101,Block A,1,4,Male\n\n"
        "A102,Block A,1,2,female\n",
    )
    report = load_tab.load("rooms", path, sheet, "Rooms", stations=STATIONS, tracks=TRACKS)
    assert report.problems == [] and report.notes == ["wrote 2 rows to tab 'Rooms'"]
    rows = SheetTable(sheet.worksheet("Rooms"), ()).records()
    assert [r["room_id"] for r in rows] == ["A101", "A102"]

    again = load_tab.load("rooms", path, sheet, "Rooms", stations=STATIONS, tracks=TRACKS)
    assert again.problems == ["tab 'Rooms' already has 2 rows; add --replace to overwrite them"]
    one = write(tmp_path, "room_id,building,floor,capacity,gender\nB1,Block B,0,3,any\n")
    replaced = load_tab.load(
        "rooms", one, sheet, "Rooms", stations=STATIONS, tracks=TRACKS, replace=True
    )
    assert replaced.problems == []
    assert [r["room_id"] for r in SheetTable(sheet.worksheet("Rooms"), ()).records()] == ["B1"]


def test_problems_name_the_row_and_column_and_nothing_is_written(tmp_path: Path) -> None:
    load_tab = script()
    sheet = InMemorySpreadsheet()
    path = write(
        tmp_path,
        "room_id,building,floor,capacity,gender\nA1,A,1,0,men\nA1,A,1,2,any\n",
    )
    report = load_tab.load("rooms", path, sheet, "Rooms", stations=STATIONS, tracks=TRACKS)
    assert report.problems == [
        "row 2, capacity: must be a whole number above 0",
        "row 2, gender: must be male, female or any",
        "row 3, room_id: used twice",
    ]
    assert "Rooms" not in sheet.titles()


@pytest.mark.parametrize(
    ("kind", "text", "problems", "notes"),
    [
        (
            "vehicles",
            "vehicle_id,type,capacity\nV1,van,x\n",
            ["row 2, capacity: must be a whole number above 0"],
            [],
        ),
        (
            "coordinators",
            "name,station,chat_id\nRavi,Nowhere,abc\nSita,,\nAsha,Kacheguda,\n",
            [
                "row 2, station: not a station name from the stations catalog",
                "row 2, chat_id: must be the numeric Telegram chat id",
                "row 3, station: empty",
            ],
            [
                "row 3: no chat_id, so no Telegram pickup messages",
                "row 4: no chat_id, so no Telegram pickup messages",
            ],
        ),
        (
            "judges",
            "judge_id,name,email,college,expertise_tracks,max_teams\n"
            "J1,A,not-an-email,X,AI/ML; Space,0\nJ2,B,b@example.org,Y,,\n",
            [
                "row 2, email: not an email address",
                "row 2, max_teams: must be a whole number above 0",
            ],
            ["row 2: track 'Space' is not in tracks.csv"],
        ),
        (
            "users",
            "email,name,role,password_hash,station,judge_id\n"
            f"a@example.org,A,boss,{HASH},,\nc@example.org,C,coordinator,plain,,\n"
            f"j@example.org,J,judge,{HASH},,\nk@example.org,K,coordinator,{HASH},Kacheguda,\n",
            [
                "row 2, role: must be admin, coordinator or judge",
                "row 3, password_hash: paste the output of hash_password.py",
                "row 3, station: a coordinator needs their station",
                "row 4, judge_id: a judge needs their judge_id from the Judges tab",
            ],
            [],
        ),
    ],
)
def test_checks_per_kind(
    tmp_path: Path, kind: str, text: str, problems: list[str], notes: list[str]
) -> None:
    load_tab = script()
    header, rows = load_tab.read_rows(write(tmp_path, text))
    report = load_tab.check(kind, header, rows, STATIONS, TRACKS)
    assert report.problems == problems
    assert report.notes == notes


def test_missing_columns_and_empty_files_are_reported(tmp_path: Path) -> None:
    load_tab = script()
    header, rows = load_tab.read_rows(write(tmp_path, "room_id,building\nA1,A\n"))
    assert load_tab.check("rooms", header, rows, STATIONS, TRACKS).problems == [
        "missing columns: floor, capacity, gender"
    ]
    header, rows = load_tab.read_rows(write(tmp_path, "vehicle_id,type,capacity\n# V1,van,4\n"))
    assert load_tab.check("vehicles", header, rows, STATIONS, TRACKS).problems == [
        "no rows to load (only examples or empty)"
    ]


def test_main_needs_the_filled_file(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    load_tab = script()
    assert load_tab.main(["rooms", "--file", str(tmp_path / "none.csv")]) == 1
    assert "Copy data/templates/rooms.csv" in capsys.readouterr().out
    good = write(tmp_path, "room_id,building,floor,capacity,gender\nA1,A,1,2,any\n")
    assert load_tab.main(["rooms", "--file", str(good), "--check"]) == 0
    assert capsys.readouterr().out.strip() == "ok"
