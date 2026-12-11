"""Registration writes the Participants/Teams columns logistics, judging and post-event read."""

from pathlib import Path

from hackpilot.core.sheets.csv_seed import seed_tab_from_csv
from hackpilot.core.sheets.participants_tab import (
    PARTICIPANT_GENDERS,
    PARTICIPANT_LEADER_ROLE,
    PARTICIPANT_TRUE,
    PARTICIPANTS_OPERATIONS_COLUMNS,
)
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
from hackpilot.core.sheets.teams_tab import TEAMS_COLUMNS
from hackpilot.registration.adapters.records import (
    PARTICIPANT_COLUMNS,
    TEAM_COLUMNS,
    participant_to_record,
)
from hackpilot.registration.domain.entities import Gender, Participant, Role


def test_tabs_have_the_shared_columns() -> None:
    assert set(PARTICIPANTS_OPERATIONS_COLUMNS) <= set(PARTICIPANT_COLUMNS)
    assert set(TEAMS_COLUMNS) <= set(TEAM_COLUMNS)


def test_values_are_written_as_the_contract_says() -> None:
    assert set(PARTICIPANT_GENDERS) == {g.value for g in Gender}
    assert Role.LEADER.value == PARTICIPANT_LEADER_ROLE
    participant = Participant(
        id="P1",
        name="Asha Rao",
        email="asha@example.org",
        phone="",
        college="",
        city="",
        state="",
        gender=Gender.FEMALE,
        team_id="T001",
        role=Role.LEADER,
        skills=(),
        track="AI/ML",
        needs_accommodation=True,
        arrival_station="",
        arrival_time=None,
        consent=True,
        source="",
        created_at=None,
    )
    record = participant_to_record(participant)
    assert record["needs_accommodation"] == PARTICIPANT_TRUE
    assert record["gender"] in PARTICIPANT_GENDERS


def test_seed_tab_from_csv(tmp_path: Path) -> None:
    path = tmp_path / "rooms.csv"
    path.write_text("room_id,capacity\nA101,2\n", encoding="utf-8")
    tab = InMemorySpreadsheet().worksheet("Rooms")
    assert seed_tab_from_csv(tab, tmp_path / "missing.csv") == 0
    assert seed_tab_from_csv(tab, path) == 1
    assert seed_tab_from_csv(tab, path) == 0  # already has a header
