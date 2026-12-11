from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from hackpilot.registration.domain import (
    Gender,
    IssueCode,
    Merge,
    RawRegistration,
    RejectedRow,
    Role,
    clean,
)
from tests.registration.helpers import CATALOGS, RULES, raw, row

IST = ZoneInfo("Asia/Kolkata")


def team(*rows: dict[str, str], name: str = "Byte Me") -> list[RawRegistration]:
    return [raw({**r, "Team Name": name}) for r in rows]


def two_person_team() -> list[RawRegistration]:
    return team(
        row(),
        row(
            name="ravi kumar",
            email="ravi@example.com",
            phone="9123456780",
            role="member",
            gender="M",
            needs_accommodation="no",
        ),
    )


def test_clean_rows_become_participants_and_a_team() -> None:
    result = clean(two_person_team(), CATALOGS, RULES)
    asha, ravi = result.participants
    assert (asha.id, asha.name, asha.email, asha.phone) == (
        "P0001",
        "Asha Rao",
        "asha@example.com",
        "+919876543210",
    )
    assert (asha.college, asha.city, asha.state, asha.gender) == (
        "Osmania University",
        "Hyderabad",
        "Telangana",
        Gender.FEMALE,
    )
    assert asha.skills == ("Python", "Machine Learning")
    assert asha.arrival_time == datetime(2026, 12, 20, 9, 30, tzinfo=IST)
    assert (asha.source, asha.role, asha.needs_accommodation, asha.consent) == (
        "instagram",
        Role.LEADER,
        True,
        True,
    )
    assert asha.created_at == datetime(2026, 11, 1, 10, 0, tzinfo=IST)
    assert asha.issues == ()
    assert (ravi.id, ravi.role, ravi.team_id) == ("P0002", Role.MEMBER, "T001")
    (t,) = result.teams
    assert (t.team_id, t.name, t.leader_participant_id, t.size, t.track, t.college) == (
        "T001",
        "Byte Me",
        "P0001",
        2,
        "AI/ML",
        "Osmania University",
    )
    assert result.report.raw_rows == 2 and result.report.issue_counts == {}
    assert result.report.standardized == {"phone": 2}


def test_fuzzy_and_alias_values_are_standardised_and_counted() -> None:
    raws = team(
        row(
            college="Osmaniya Univercity",
            city="hyderbad",
            state="",
            arrival_station="SC",
            track="ai ml",
            email="asha@gmial.com",
        ),
        row(name="ravi", email="ravi@example.com", phone="", role="member", college="IITH"),
    )
    result = clean(raws, CATALOGS, RULES)
    asha = result.participants[0]
    assert (asha.college, asha.city, asha.state, asha.arrival_station, asha.track) == (
        "Osmania University",
        "Hyderabad",
        "Telangana",
        "Secunderabad Junction",
        "AI/ML",
    )
    assert asha.email == "asha@gmail.com"
    assert result.report.standardized == {
        "arrival_station": 1,
        "city": 1,
        "college": 2,
        "email": 1,
        "phone": 1,
        "state": 1,
        "track": 1,
    }
    assert result.participants[1].issues == (IssueCode.MISSING_PHONE,)


def test_unmatched_values_are_kept_and_flagged() -> None:
    raws = team(
        row(
            college="Hogwarts",
            city="Gotham",
            state="Narnia",
            arrival_station="Platform 9",
            track="Quidditch",
            gender="robot",
            needs_accommodation="maybe",
            skills="Rust",
        ),
        row(name="ravi", email="ravi@example.com", phone="9123456780", role="member"),
    )
    asha = clean(raws, CATALOGS, RULES).participants[0]
    assert (asha.college, asha.city, asha.state, asha.arrival_station) == (
        "Hogwarts",
        "Gotham",
        "Narnia",
        "Platform 9",
    )
    assert asha.skills == ("Rust",)
    assert set(asha.issues) == {
        IssueCode.UNMATCHED_COLLEGE,
        IssueCode.UNMATCHED_CITY,
        IssueCode.UNMATCHED_STATE,
        IssueCode.UNMATCHED_STATION,
        IssueCode.UNMATCHED_TRACK,
        IssueCode.UNKNOWN_GENDER,
        IssueCode.UNKNOWN_ACCOMMODATION,
    }
    assert asha.gender is Gender.UNDISCLOSED and asha.needs_accommodation is False


def test_bad_contact_time_and_missing_fields_are_flagged() -> None:
    raws = team(
        row(email="not-an-email", phone="12345", college="", arrival_time="soon"),
        row(name="ravi", email="", phone="9123456780", role="member", arrival_station=""),
        row(
            name="mira",
            email="mira@example.com",
            phone="9988776655",
            role="member",
            arrival_time="",
        ),
    )
    result = clean(raws, CATALOGS, RULES)
    assert [r.reasons for r in result.report.rejected] == [(IssueCode.MISSING_CONTACT,)]
    ravi, mira = result.participants
    assert set(ravi.issues) == {
        IssueCode.MISSING_EMAIL,
        IssueCode.MISSING_ARRIVAL,
        IssueCode.TEAM_NO_LEADER,
    }
    assert IssueCode.MISSING_ARRIVAL in mira.issues
    first = clean(team(row(email="bad", college="", arrival_time="soon")), CATALOGS, RULES)
    assert set(first.participants[0].issues) >= {
        IssueCode.INVALID_EMAIL,
        IssueCode.MISSING_COLLEGE,
        IssueCode.INVALID_ARRIVAL_TIME,
    }


def test_rows_without_consent_name_or_contact_are_rejected() -> None:
    raws = [
        raw(row(consent="no"), "A"),
        raw(row(name="  ", email="b@example.com", phone="9123456780"), "B"),
        raw(row(email="", phone="", name="c"), "C"),
        raw(
            {
                k: v
                for k, v in row(email="d@example.com", phone="9988776655").items()
                if k != "Consent"
            },
            "D",
        ),
    ]
    report = clean(raws, CATALOGS, RULES).report
    assert report.participants == 0
    assert report.rejected == (
        RejectedRow("A", (IssueCode.NO_CONSENT,)),
        RejectedRow("B", (IssueCode.MISSING_NAME,)),
        RejectedRow("C", (IssueCode.MISSING_CONTACT,)),
        RejectedRow("D", (IssueCode.NO_CONSENT,)),
    )


def test_duplicates_by_email_or_phone_keep_the_most_complete_row() -> None:
    raws = [
        raw(row(college="", city="", timestamp="2026-11-01 10:00:00"), "R1"),
        raw(row(name="Ravi", email="ravi@example.com", phone="9123456780", role="member"), "R2"),
        raw(
            row(phone="+91 98765 43210", email="ASHA@example.com", timestamp="2026-11-02 10:00:00"),
            "R3",
        ),
        raw(
            row(
                name="asha r",
                email="asha.alt@example.com",
                phone="9876543210",
                city="",
                timestamp="2026-11-03 10:00:00",
            ),
            "R4",
        ),
    ]
    result = clean(raws, CATALOGS, RULES)
    asha, ravi = result.participants
    assert asha.id == "P0001"  # earliest raw row of the group, not the kept one
    assert asha.raw_ids == ("R1", "R3", "R4")
    assert asha.city == "Hyderabad" and IssueCode.DUPLICATE_MERGED in asha.issues
    assert result.report.merges == (Merge("R3", "R1", "email"), Merge("R3", "R4", "phone"))
    assert ravi.id == "P0002"


def test_tie_on_completeness_prefers_the_latest_submission() -> None:
    raws = [
        raw(row(name="old", timestamp="2026-11-05 10:00:00"), "OLD"),
        raw(row(name="new", timestamp="2026-11-06 10:00:00"), "NEW"),
        raw(row(name="undated", timestamp=""), "UNDATED"),
    ]
    result = clean(raws, CATALOGS, RULES)
    assert result.participants[0].name == "New"
    assert {m.merged_raw_id for m in result.report.merges} == {"OLD", "UNDATED"}


def test_transitive_duplicates_are_linked() -> None:
    raws = [
        raw(row(email="a@example.com", phone="9000000001"), "A"),
        raw(row(email="b@example.com", phone="9000000001"), "B"),
        raw(row(email="b@example.com", phone="9111111111", college="", city=""), "C"),
    ]
    merges = clean(raws, CATALOGS, RULES).report.merges
    assert Merge("A", "C", "linked") in merges or Merge("B", "C", "email") in merges
    assert len(merges) == 2


def test_ids_are_stable_when_rows_are_appended() -> None:
    raws = [
        raw(row(), "R1"),
        raw(
            row(
                name="Ravi",
                email="ravi@example.com",
                phone="9123456780",
                role="member",
                team_name="Second",
            ),
            "R2",
        ),
    ]
    before = clean(raws, CATALOGS, RULES)
    raws += [
        raw(row(consent="no", name="Zed", email="z@example.com", team_name="Third"), "R3"),
        raw(
            row(
                phone="9876543210",
                email="asha@example.com",
                source="linkedin",
                college="Osmania University",
                timestamp="2026-12-01 10:00:00",
            ),
            "R4",
        ),
        raw(
            row(
                name="Neha",
                email="neha@example.com",
                phone="9988776655",
                role="member",
                team_name="  byte   ME ",
            ),
            "R5",
        ),
    ]
    after = clean(raws, CATALOGS, RULES)
    ids_before = {p.email: (p.id, p.team_id) for p in before.participants}
    ids_after = {p.email: (p.id, p.team_id) for p in after.participants}
    assert {k: ids_after[k] for k in ids_before} == ids_before
    assert ids_after["neha@example.com"] == ("P0005", "T001")
    assert [t.team_id for t in after.teams] == ["T001", "T002"]  # T003 had no accepted member


def test_team_rules() -> None:
    small = team(row(), name="Solo")
    big = team(
        *[
            row(name=f"m{i}", email=f"m{i}@example.com", phone=f"91234567{i:02d}", role="member")
            for i in range(4)
        ],
        name="Crowd",
    )
    two_leads = team(
        row(email="l1@example.com", phone="9000000011"),
        row(email="l2@example.com", phone="9000000012"),
        name="Bosses",
    )
    loner = [raw(row(team_name="", email="x@example.com", phone="9000000013"))]
    result = clean(small + big + two_leads + loner, CATALOGS, RULES)
    by_name = {t.name: t for t in result.teams}
    assert by_name["Solo"].issues == (IssueCode.TEAM_TOO_SMALL,)
    assert by_name["Crowd"].issues == (IssueCode.TEAM_TOO_LARGE, IssueCode.TEAM_NO_LEADER)
    assert by_name["Bosses"].issues == (IssueCode.TEAM_MULTIPLE_LEADERS,)
    assert by_name["Bosses"].leader_participant_id == ""
    assert result.report.team_issue_counts == {
        "TEAM_MULTIPLE_LEADERS": 1,
        "TEAM_NO_LEADER": 1,
        "TEAM_TOO_LARGE": 1,
        "TEAM_TOO_SMALL": 1,
    }
    unassigned = [p for p in result.participants if not p.team_id]
    assert len(unassigned) == 1 and IssueCode.MISSING_TEAM in unassigned[0].issues
    assert result.report.issue_counts["TEAM_TOO_LARGE"] == 4


def test_created_at_falls_back_to_received_time() -> None:
    r = raw(row(timestamp="garbage"))
    p = clean([replace(r, received_at="2026-11-09T08:00:00")], CATALOGS, RULES).participants[0]
    assert p.created_at == datetime(2026, 11, 9, 8, 0, tzinfo=IST)
