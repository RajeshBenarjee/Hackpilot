"""Room and pickup services over the Sheet adapters (in-memory spreadsheet)."""

from datetime import datetime
from pathlib import Path

from hackpilot.core.events import LeaderStatusChanged
from hackpilot.core.mail import OutboxMailer, UnconfiguredMailer
from hackpilot.core.proposals import ProposalStatus
from hackpilot.core.sheets.table import SheetTable
from hackpilot.logistics.adapters.sheet_data import SheetLogisticsData, SheetPlanStore
from hackpilot.logistics.domain import TIMEZONE
from hackpilot.logistics.services import REPLAN_KIND, PickupService, RoomService
from tests.fakes import RecordingNotifier
from tests.logistics.helpers import proposals, spreadsheet


class Setup:
    def __init__(self, tmp_path: Path, *, leaders: bool = True, auto: bool = False) -> None:
        self.sheet = spreadsheet(leaders=leaders)
        tab = self.sheet.worksheet
        self.data = SheetLogisticsData(
            tab("Participants"),
            tab("Teams"),
            tab("Leaders"),
            tab("Rooms"),
            tab("Vehicles"),
            tab("Coordinators"),
        )
        self.store = SheetPlanStore(
            tab("RoomAssignments"),
            tab("Pickups"),
            tab("LogisticsPlans"),
            tab("Leaders"),
            clock=lambda: datetime(2026, 12, 19, tzinfo=TIMEZONE),
        )
        self.proposals = proposals(auto)
        self.mailer = OutboxMailer(tmp_path / "outbox")
        self.notifier = RecordingNotifier()
        out = tmp_path / "out"
        self.rooms = RoomService(
            self.data,
            self.store,
            self.proposals,
            self.mailer,
            self.notifier,
            event_name="HP",
            export_dir=out,
            time_limit_seconds=5.0,
        )
        self.pickups = PickupService(
            self.data,
            self.store,
            self.proposals,
            self.mailer,
            self.notifier,
            event_name="HP",
            export_dir=out,
            time_limit_seconds=5.0,
        )
        self.proposals.register("logistics.room_plan", self.rooms.execute)
        self.proposals.register("logistics.pickup_plan", self.pickups.execute)
        self.proposals.register(REPLAN_KIND, self.pickups.execute_replan)
        self.tmp = tmp_path


def test_data_adapter_reads_the_shared_tabs(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    assert [g.participant_id for g in s.data.guests()] == ["P1", "P2", "P3", "P4", "P5"]
    arrivals = {a.team_id: a for a in s.data.arrivals()}
    assert arrivals["T1"].expected == datetime(2026, 12, 20, 9, 10, tzinfo=TIMEZONE)
    assert arrivals["T1"].people == 3 and arrivals["T1"].team_name == "Byte Ninjas"
    assert arrivals["T3"].station == "" and arrivals["T3"].expected is None
    assert {r.room_id: r.gender.value for r in s.data.rooms()}["C101"] == "any"
    assert s.data.coordinators() == {"Kacheguda": "Kavya (coord)"}
    assert s.data.team_leaders() == {"T1": "P1", "T2": "P4", "T3": "P6"}
    assert s.data.contacts()["P5"].email == ""
    # no Leaders row: the team's arrival comes from its members
    bare = Setup(tmp_path, leaders=False)
    t1 = {a.team_id: a for a in bare.data.arrivals()}["T1"]
    assert (t1.station, t1.expected) == (
        "Kacheguda",
        datetime(2026, 12, 20, 9, 10, tzinfo=TIMEZONE),
    )


def test_room_plan_is_proposed_then_saved_exported_and_emailed(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    proposal = s.rooms.propose()
    assert proposal.status is ProposalStatus.PENDING and s.rooms.current() is None
    assert "4 of 5 guests housed in 3 rooms (4 beds); 1 without a bed" in proposal.summary
    assert "@" not in str(proposal.payload)
    done = s.proposals.approve(proposal.id, "organizer")
    assert done.status is ProposalStatus.EXECUTED, done.error
    assert done.result.startswith("Saved 4 room assignments; emailed 4 guests; 1 without a bed")
    assert "1 emails failed" in done.result  # P5 has no email
    plan = s.rooms.current()
    assert plan is not None and plan.room_of("P5") == "C101"
    left = plan.unassigned[0]
    assert left.id in ("P1", "P3") and "no female bed left" in left.reason
    rows = SheetTable(s.sheet.worksheet("RoomAssignments"), ()).records()
    assert len(rows) == 5 and any(r["note"] for r in rows)
    assert (tmp_path / "out" / "room_plan.csv").read_text(encoding="utf-8").count("\n") == 6
    tags = sorted(e.tag for e in s.mailer.sent)
    assert tags == ["room", "room", "room", "room-pending"]
    assert "1 guest(s) without a bed" in s.notifier.organizer[0]


def test_pickups_plan_fills_blank_coordinators_and_briefs_them(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    proposal = s.pickups.propose()
    assert "1 trips carry 5 people; 1 teams need another arrangement" in proposal.summary
    done = s.proposals.approve(proposal.id, "organizer")
    assert done.result.endswith("1 teams unscheduled; 1 Leaders rows got their coordinator")
    leaders = {
        r["row_id"]: r["coordinator"]
        for r in SheetTable(s.sheet.worksheet("Leaders"), ()).records()
    }
    assert leaders == {"T1": "Kavya (coord)", "T2": "Human Pick"}  # people's entries kept
    assert s.notifier.coordinator[0][0] == "Kavya (coord)"
    assert "Byte Ninjas (T1), Code Crew (T2)" in s.notifier.coordinator[0][1]
    assert "Solo (T3): no arrival station on file" in s.notifier.organizer[0]
    assert sorted(e.to for e in s.mailer.sent) == ["arjun@example.org", "asha@example.org"]
    plan = s.pickups.current()
    assert plan is not None and len(plan.trips) == 1
    assert len(SheetTable(s.sheet.worksheet("Pickups"), ()).records()) == 2
    assert (tmp_path / "out" / "pickup_plan.csv").exists()


def test_delay_triggers_a_replan_that_supersedes_older_ones(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    event = LeaderStatusChanged(
        row_id="T1", old_status="CALLING", new_status="DELAYED", eta=None, delay_minutes=60
    )
    assert s.pickups.on_status_changed(event) is None  # no approved plan yet
    s.proposals.approve(s.pickups.propose().id, "organizer")
    on_time = LeaderStatusChanged(
        row_id="T1", old_status="CALLING", new_status="CONFIRMED", eta=None, delay_minutes=0
    )
    assert s.pickups.on_status_changed(on_time) is None
    assert s.pickups.on_status_changed(event) is None  # the Sheet has no delay yet: no change
    leaders = SheetTable(s.sheet.worksheet("Leaders"), ())
    leaders.update_cells(2, leaders.header(), {"delay_minutes": "60", "status": "DELAYED"})
    first = s.pickups.on_status_changed(event)
    assert first is not None and first.kind == REPLAN_KIND
    assert "Byte Ninjas: V1 at 09:30, Kacheguda -> " in first.summary
    second = s.pickups.on_status_changed(event)
    assert second is not None and s.proposals.get(first.id).status is ProposalStatus.REJECTED
    s.notifier.coordinator.clear()
    done = s.proposals.approve(second.id, "organizer")
    assert done.result.startswith("Re-planned 1 team(s); told 1 coordinators; emailed 1 leaders")
    assert s.notifier.coordinator[0][1].startswith("Pickup plan changed at Kacheguda:")
    assert {e.tag for e in s.mailer.sent} >= {"pickup-change"}


def test_failed_emails_are_reported_not_raised(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    s.pickups._mailer = UnconfiguredMailer("SMTP down")
    done = s.proposals.approve(s.pickups.propose().id, "organizer")
    assert done.status is ProposalStatus.EXECUTED and done.result.endswith("2 emails failed")


def test_store_without_leaders_tab(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    tab = s.sheet.worksheet
    bare = SheetPlanStore(tab("R2"), tab("P2"), tab("L2"))
    assert bare.fill_coordinators({"T1": "x"}) == 0
    assert bare.load_rooms() is None and bare.load_pickups() is None
    no_column = SheetPlanStore(tab("R3"), tab("P3"), tab("L3"), tab("Empty"))
    assert no_column.fill_coordinators({"T1": "x"}) == 0
