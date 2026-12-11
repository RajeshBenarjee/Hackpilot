from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from hackpilot.core.events import InMemoryEventBus, RegistrationsUpdated
from hackpilot.core.sheets.worksheet import InMemoryWorksheet
from hackpilot.registration.adapters.sheet_stores import (
    SheetFormSource,
    SheetLeaderBoard,
    SheetParticipantStore,
    SheetRawRegistrationStore,
)
from hackpilot.registration.domain import (
    CleaningResult,
    Gender,
    IssueCode,
    Participant,
    Role,
    UploadError,
)
from hackpilot.registration.domain.leaders import leader_rows
from hackpilot.registration.services import (
    AnalyticsService,
    LeaderSyncService,
    RegistrationService,
)
from hackpilot.registration.services.analytics import (
    accommodation_by_gender,
    arrival_histogram,
    counts,
    gender_ratio,
    registrations_over_time,
    window_start,
)
from tests.registration.helpers import CATALOGS, RULES, row

IST = ZoneInfo("Asia/Kolkata")
MODES = {"Secunderabad Junction": "train", "MGBS Bus Station": "bus"}
HEADER = list(row())


def form(*rows: dict[str, str]) -> InMemoryWorksheet:
    return InMemoryWorksheet([HEADER] + [[r[h] for h in HEADER] for r in rows])


class Rig:
    def __init__(self, *rows: dict[str, str]) -> None:
        self.form = form(*rows)
        self.leaders = InMemoryWorksheet()
        self.store = SheetParticipantStore(InMemoryWorksheet(), InMemoryWorksheet())
        self.bus = InMemoryEventBus()
        self.events: list[RegistrationsUpdated] = []
        self.bus.subscribe(RegistrationsUpdated, self.events.append)
        self.sync = LeaderSyncService(self.store, SheetLeaderBoard(self.leaders), MODES)
        self.cleaned: list[CleaningResult] = []
        self.service = RegistrationService(
            SheetRawRegistrationStore(InMemoryWorksheet()),
            SheetFormSource(self.form),
            self.store,
            CATALOGS,
            RULES,
            events=self.bus,
            after_clean=self.cleaned.append,
            clock=lambda: datetime(2026, 11, 20, tzinfo=UTC),
        )


TEAM = (
    row(),
    row(name="ravi kumar", email="ravi@example.com", phone="9123456780", role="member"),
)


def test_ingest_form_cleans_and_reports() -> None:
    rig = Rig(*TEAM)
    result = rig.service.ingest_form()
    assert (result.received, result.new, result.report.participants) == (2, 2, 2)
    assert [p.name for p in rig.service.participants()] == ["Asha Rao", "Ravi Kumar"]
    assert [t.team_id for t in rig.service.teams()] == ["T001"]
    again = rig.service.ingest_form()
    assert (again.received, again.new) == (2, 0)
    assert [e.new_raw_rows for e in rig.events] == [2, 0]
    assert rig.events[0].participants == 2 and len(rig.cleaned) == 2


def test_ingest_upload_is_idempotent_and_merges_with_form_rows() -> None:
    rig = Rig(*TEAM)
    rig.service.ingest_form()
    csv_text = (
        "name,email,phone,team,role,consent,college\n"
        "Asha Rao,ASHA@example.com,9876543210,Byte Me,leader,yes,Osmania University\n"
        "Neha,neha@example.com,9988776655,Byte Me,member,yes,OU\n"
    )
    first = rig.service.ingest_upload(csv_text)
    assert (first.received, first.new) == (2, 2)
    assert first.report.participants == 3 and len(first.report.merges) == 1
    assert rig.service.ingest_upload(csv_text).new == 0
    with pytest.raises(UploadError):
        rig.service.ingest_upload("")


def test_report_cleans_stored_rows_when_none_yet() -> None:
    rig = Rig(*TEAM)
    report = rig.service.report()
    assert report.raw_rows == 0 and report.participants == 0
    rig.service.ingest_form()
    assert rig.service.report().participants == 2
    assert rig.service.rebuild().report.participants == 2


def test_leader_sync_plans_and_is_idempotent() -> None:
    rig = Rig(
        *TEAM,
        row(
            name="solo",
            email="s@example.com",
            phone="9000000001",
            team_name="Lonely",
            arrival_station="Platform 9",
            timestamp="2026-11-02 10:00:00",
        ),
        row(
            name="nolead",
            email="n@example.com",
            phone="9000000002",
            team_name="Headless",
            role="member",
            timestamp="2026-11-03 10:00:00",
        ),
    )
    rig.service.ingest_form()
    plan = rig.sync.plan()
    assert [r.row_id for r in plan.rows] == ["T001"]
    assert {s.team_id: s.reason for s in plan.skipped} == {
        "T002": "arrival station is not a known train/bus station",
        "T003": "team has no leader: mark one member as leader",
    }
    first = rig.sync.sync()
    assert (first.result.inserted, first.result.writes) == (1, 1)
    second = rig.sync.sync()
    assert (second.result.unchanged, second.result.writes) == (1, 0)


def person(pid: str, **kw: object) -> Participant:
    fields: dict[str, object] = {
        "id": pid,
        "name": "X",
        "email": "",
        "phone": "+919876543210",
        "college": "OU",
        "city": "Hyderabad",
        "state": "Telangana",
        "gender": Gender.FEMALE,
        "team_id": "T001",
        "role": Role.LEADER,
        "skills": ("Python",),
        "track": "AI/ML",
        "needs_accommodation": True,
        "arrival_station": "Secunderabad Junction",
        "arrival_time": datetime(2026, 12, 20, 9, 40, tzinfo=IST),
        "consent": True,
        "source": "instagram",
        "created_at": datetime(2026, 11, 1, 10, tzinfo=IST),
    }
    return Participant(**(fields | kw))  # type: ignore[arg-type]


def test_leader_rows_reasons() -> None:
    from hackpilot.registration.domain import Team

    teams = [
        Team("T001", "A", "P1", "", "", 1),
        Team("T002", "B", "P2", "", "", 1),
        Team("T003", "C", "P3", "", "", 1),
        Team("T004", "D", "P4", "", "", 1),
    ]
    people = [
        person("P1", phone=""),
        person("P2", arrival_station=""),
        person("P3", arrival_time=None),
        person("P4", arrival_station="MGBS Bus Station"),
    ]
    rows, skipped = leader_rows(people, teams, MODES)
    assert [(r.row_id, r.mode) for r in rows] == [("T004", "bus")]
    assert [s.reason for s in skipped] == [
        "leader has no valid phone",
        "leader has no arrival station",
        "leader has no valid arrival time",
    ]


def test_analytics_functions() -> None:
    people = [
        person("P1"),
        person(
            "P2",
            gender=Gender.MALE,
            needs_accommodation=False,
            college="",
            created_at=datetime(2026, 11, 3, tzinfo=IST),
            skills=("Python", "Go"),
            arrival_time=datetime(2026, 12, 20, 10, 5, tzinfo=IST),
        ),
        person("P3", gender=Gender.MALE, created_at=None, arrival_time=None, arrival_station=""),
        person("P4", arrival_station="", arrival_time=datetime(2026, 12, 20, 9, 59, tzinfo=IST)),
    ]
    assert counts(p.college for p in people) == [
        {"value": "OU", "count": 3},
        {"value": "(unknown)", "count": 1},
    ]
    assert counts(["b", "a", "a", "c"], top=2) == [
        {"value": "a", "count": 2},
        {"value": "b", "count": 1},
    ]
    assert registrations_over_time(people) == [
        {"date": "2026-11-01", "count": 2, "cumulative": 2},
        {"date": "2026-11-03", "count": 1, "cumulative": 3},
    ]
    ratio = {g["gender"]: g for g in gender_ratio(people)}
    assert ratio["male"]["count"] == 2 and ratio["male"]["share"] == 0.5
    assert gender_ratio([])[0]["share"] == 0
    acc = {a["gender"]: a for a in accommodation_by_gender(people)}
    assert acc["male"] == {"gender": "male", "needs_accommodation": 1, "participants": 2}
    assert window_start(datetime(2026, 12, 20, 9, 59, 30)) == datetime(2026, 12, 20, 9, 30)
    assert arrival_histogram(people) == [
        {
            "station": "(unknown)",
            "total": 1,
            "windows": [{"start": "2026-12-20T09:30:00+05:30", "count": 1}],
        },
        {
            "station": "Secunderabad Junction",
            "total": 2,
            "windows": [
                {"start": "2026-12-20T09:30:00+05:30", "count": 1},
                {"start": "2026-12-20T10:00:00+05:30", "count": 1},
            ],
        },
    ]


def test_analytics_service_over_stored_data() -> None:
    rig = Rig(*TEAM, row(name="x", email="", phone="12", team_name="Other"))
    rig.service.ingest_form()
    analytics = AnalyticsService(rig.store, rig.service.report)
    summary = analytics.summary()
    assert summary["participants"] == 2 and summary["teams"] == 1
    assert summary["sources"] == [{"value": "instagram", "count": 2}]
    assert analytics.breakdown("college", top=1) == [{"value": "Osmania University", "count": 2}]
    assert analytics.skills() == [
        {"value": "Machine Learning", "count": 2},
        {"value": "Python", "count": 2},
    ]
    assert len(analytics.gender()) == 4 and len(analytics.accommodation()) == 4
    assert analytics.registrations_over_time()[0]["count"] == 2
    assert analytics.arrivals()[0]["total"] == 2
    quality = analytics.data_quality()
    assert quality["rejected_by_reason"] == {"MISSING_CONTACT": 1}
    assert quality["participants_with_issues"] == 0 and quality["clean_share"] == 1.0
    empty = Rig()
    assert AnalyticsService(empty.store, empty.service.report).data_quality()["clean_share"] == 1.0


def test_issue_codes_reach_the_quality_report() -> None:
    rig = Rig(
        *TEAM, row(name="z", email="z@example.com", phone="bad", team_name="Byte Me", role="member")
    )
    rig.service.ingest_form()
    quality = AnalyticsService(rig.store, rig.service.report).data_quality()
    assert quality["issue_counts"][IssueCode.INVALID_PHONE.value] == 1
    assert quality["participants_with_issues"] == 1


def test_resorted_form_tab_keeps_every_id_and_writes_nothing() -> None:
    """Organizers sort/filter the form tab; that must not create rows or renumber ids."""
    people = [
        row(
            name=f"p{i}",
            email=f"p{i}@example.com",
            phone=f"90000000{i:02d}",
            team_name=f"Team {i % 3}",
            role="leader" if i < 3 else "member",
            timestamp=f"2026-11-{1 + i:02d} 10:00:00",
        )
        for i in range(9)
    ]
    rig = Rig(*people)
    rig.service.ingest_form()
    rig.sync.sync()
    before = sorted((p.id, p.email, p.team_id) for p in rig.service.participants())
    leaders_before = rig.leaders.get_all_values()

    rig.form = form(*reversed(people))  # newest first
    rig.service._form = SheetFormSource(rig.form)
    again = rig.service.ingest_form()
    assert (again.received, again.new) == (9, 0)
    assert sorted((p.id, p.email, p.team_id) for p in rig.service.participants()) == before
    assert rig.sync.sync().result.writes == 0
    assert rig.leaders.get_all_values() == leaders_before


def test_purge_raw_keeps_participants_and_closes_registration() -> None:
    from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
    from hackpilot.registration.adapters.sheet_stores import (
        SheetParticipantStore,
        SheetRawRegistrationStore,
    )
    from hackpilot.registration.domain import RegistrationClosedError
    from hackpilot.registration.services import RegistrationService
    from tests.registration.helpers import raw, row

    sheet = InMemorySpreadsheet()
    raw_store = SheetRawRegistrationStore(sheet.worksheet("Raw"))
    store = SheetParticipantStore(sheet.worksheet("P"), sheet.worksheet("T"))

    from hackpilot.registration.domain import RawRegistration
    from hackpilot.registration.ports import FormResponseSource

    class Form(FormResponseSource):
        def fetch(self) -> list[RawRegistration]:
            second = row(name="Ravi", email="ravi@example.com", phone="9876500001", role="member")
            return [raw(row(), "F-1"), raw(second, "F-2")]

    from hackpilot.registration.adapters.catalog_csv import load_catalogs
    from hackpilot.registration.config import RegistrationSettings
    from hackpilot.registration.container import cleaning_rules

    settings = RegistrationSettings(_env_file=None)
    service = RegistrationService(
        raw_store,
        Form(),
        store,
        load_catalogs(settings.catalog_dir),
        cleaning_rules(settings),
    )
    service.ingest_form()
    before = len(service.participants())
    fresh = RegistrationService(
        raw_store,
        Form(),
        store,
        load_catalogs(settings.catalog_dir),
        cleaning_rules(settings),
    )
    message = fresh.purge_raw({})
    assert message.startswith("Deleted 2 raw registration rows")
    assert raw_store.list_raw() == [] and raw_store.purged_at()
    assert fresh.purge_raw({}).startswith("Already purged at")
    assert len(fresh.rebuild().participants) == before == len(fresh.participants())
    with pytest.raises(RegistrationClosedError):
        fresh.ingest_form()
    restarted = RegistrationService(
        raw_store,
        Form(),
        store,
        load_catalogs(settings.catalog_dir),
        cleaning_rules(settings),
    )
    assert restarted.report().participants == before and restarted.report().raw_rows == 0
