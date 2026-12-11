"""A small hand-made event in an in-memory spreadsheet."""

from hackpilot.core.proposals import ProposalService
from hackpilot.core.proposals.memory import InMemoryAuditLog, InMemoryProposalRepository
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
from hackpilot.core.sheets.table import SheetTable

PARTICIPANTS = [
    # id, name, email, gender, team, role, accommodation, station, arrival
    (
        "P1",
        "Asha Rao",
        "asha@example.org",
        "female",
        "T1",
        "leader",
        "yes",
        "Kacheguda",
        "2026-12-20T09:10:00+05:30",
    ),
    (
        "P2",
        "Ravi Kumar",
        "ravi@example.org",
        "male",
        "T1",
        "member",
        "yes",
        "Kacheguda",
        "2026-12-20T09:10:00+05:30",
    ),
    (
        "P3",
        "Meena Iyer",
        "meena@example.org",
        "female",
        "T1",
        "member",
        "yes",
        "Kacheguda",
        "2026-12-20T09:20:00+05:30",
    ),
    (
        "P4",
        "Arjun Das",
        "arjun@example.org",
        "male",
        "T2",
        "leader",
        "yes",
        "Kacheguda",
        "2026-12-20T09:15:00+05:30",
    ),
    (
        "P5",
        "Kiran Bose",
        "",
        "other",
        "T2",
        "member",
        "yes",
        "Kacheguda",
        "2026-12-20T09:15:00+05:30",
    ),
    ("P6", "Divya Nair", "divya@example.org", "female", "T3", "leader", "no", "", ""),
]


def spreadsheet(*, leaders: bool = True) -> InMemorySpreadsheet:
    sheet = InMemorySpreadsheet()
    columns = (
        "id",
        "name",
        "email",
        "gender",
        "team_id",
        "role",
        "needs_accommodation",
        "arrival_station",
        "arrival_time",
    )
    SheetTable(sheet.worksheet("Participants"), columns).append(
        [dict(zip(columns, row, strict=True)) for row in PARTICIPANTS]
    )
    SheetTable(sheet.worksheet("Teams"), ("team_id", "name")).append(
        [
            {"team_id": "T1", "name": "Byte Ninjas"},
            {"team_id": "T2", "name": "Code Crew"},
            {"team_id": "T3", "name": "Solo"},
        ]
    )
    leader_cols = (
        "row_id",
        "station",
        "expected_arrival",
        "status",
        "delay_minutes",
        "coordinator",
    )
    table = SheetTable(sheet.worksheet("Leaders"), leader_cols)
    table.ensure_header()
    if leaders:
        table.append(
            [
                {
                    "row_id": "T1",
                    "station": "Kacheguda",
                    "expected_arrival": "2026-12-20 09:10",
                    "status": "PENDING",
                    "delay_minutes": "",
                    "coordinator": "",
                },
                {
                    "row_id": "T2",
                    "station": "Kacheguda",
                    "expected_arrival": "2026-12-20 09:15",
                    "status": "PENDING",
                    "delay_minutes": "",
                    "coordinator": "Human Pick",
                },
            ]
        )
    SheetTable(
        sheet.worksheet("Rooms"), ("room_id", "building", "floor", "capacity", "gender")
    ).append(
        [
            {
                "room_id": "A101",
                "building": "Block A",
                "floor": "1",
                "capacity": "2",
                "gender": "male",
            },
            {
                "room_id": "B101",
                "building": "Block B",
                "floor": "1",
                "capacity": "1",
                "gender": "female",
            },
            {
                "room_id": "C101",
                "building": "Guest House",
                "floor": "1",
                "capacity": "1",
                "gender": "ANY",
            },
            {"room_id": "", "capacity": "3"},
        ]
    )
    SheetTable(sheet.worksheet("Vehicles"), ("vehicle_id", "type", "capacity")).append(
        [
            {"vehicle_id": "V1", "type": "SUV", "capacity": "6"},
            {"vehicle_id": "V2", "type": "car", "capacity": "4"},
        ]
    )
    SheetTable(sheet.worksheet("Coordinators"), ("name", "station", "chat_id")).append(
        [{"name": "Kavya (coord)", "station": "Kacheguda", "chat_id": "c1"}]
    )
    return sheet


def proposals(auto: bool = False) -> ProposalService:
    return ProposalService(InMemoryProposalRepository(), InMemoryAuditLog(), auto_approve=auto)
