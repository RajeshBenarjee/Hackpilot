"""Milestone 1 "done when": in MODE=fake, ingest -> clean -> sync leaders -> analytics
through the API, and arrival's /start-calls works on the synced leaders."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.config import Mode
from hackpilot.core.events import LeaderStatusChanged, RegistrationsUpdated
from hackpilot.registration.domain import FormNotLinkedError
from tests.fakes import ManualScheduler, RecordingNotifier

NEW_TEAM_CSV = (
    "Full Name,Email Address,Phone Number,Team Name,Role,Consent,College,Arrival Station,"
    "Arrival Time,Gender,Need accommodation?,Source\n"
    "Late Leader,late@example.com,9811122233,Late Comers,Team Leader,Yes,IITH,SC,"
    "2026-12-20 12:00,F,Yes,utm_source=linkedin\n"
    "Late Member,late2@example.com,9811122234,Late Comers,Member,Yes,IITH,SC,"
    "2026-12-20 12:00,M,No,utm_source=linkedin\n"
)


def settings(**kw: object) -> AppSettings:
    base: dict[str, object] = {
        "mode": Mode.FAKE,
        "call_channel": CallChannel.PHONE,  # scripted fake calls (link calls need chat ids)
        "event_date": date(2026, 12, 20),
        "fake_call_delay_seconds": 2,
    }
    return AppSettings(_env_file=None, **(base | kw))  # type: ignore[arg-type]


class World:
    def __init__(self, **kw: object) -> None:
        self.scheduler = ManualScheduler()
        self.notifier = RecordingNotifier()
        self.hp: HackPilot = build_hackpilot(
            settings(**kw), notifier=self.notifier, scheduler=self.scheduler
        )
        self.changes: list[LeaderStatusChanged] = []
        self.updates: list[RegistrationsUpdated] = []
        self.hp.events.subscribe(LeaderStatusChanged, self.changes.append)
        self.hp.events.subscribe(RegistrationsUpdated, self.updates.append)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    with TestClient(create_app(world.hp)) as c:
        yield c


def statuses(client: TestClient) -> dict[str, str]:
    return {row["row_id"]: row["status"] for row in client.get("/status").json()}


def test_fake_mode_end_to_end(world: World, client: TestClient) -> None:
    assert client.get("/status").json() == []  # Leaders tab exists, header only

    ingest = client.post("/registration/ingest-form").json()
    assert (ingest["received"], ingest["new"]) == (111, 111)
    report = ingest["report"]
    assert (report["participants"], report["teams"], report["duplicates_merged"]) == (100, 25, 6)
    assert len(report["rejected"]) == 5
    no_consent = [r for r in report["rejected"] if r["reasons"] == ["NO_CONSENT"]]
    assert len(no_consent) == 3 and all("***" in r["email"] for r in no_consent)
    items = client.get("/analytics/summary").json()["action_items"]
    assert [(i["kind"], i["id"]) for i in items if i["kind"] == "team"] == [
        ("team", "T007"),
        ("team", "T013"),
    ]
    assert sum(1 for i in items if i["reason"].startswith("no consent")) == 3
    assert world.updates[-1].participants == 100

    synced = statuses(client)
    assert len(synced) == 23 and set(synced.values()) == {"PENDING"}
    assert all(row_id.startswith("T") for row_id in synced)

    resync = client.post("/registration/leaders/sync").json()
    assert (resync["inserted"], resync["updated"], resync["unchanged"], resync["writes"]) == (
        0,
        0,
        23,
        0,
    )
    assert {s["team_id"] for s in resync["skipped"]} == {"T007", "T013"}

    upload = client.post(
        "/registration/upload", content=NEW_TEAM_CSV, headers={"Content-Type": "text/csv"}
    ).json()
    assert (upload["new"], upload["report"]["participants"], upload["report"]["teams"]) == (
        2,
        102,
        26,
    )
    assert len(statuses(client)) == 24  # auto-synced after the upload

    started = client.post("/start-calls").json()
    assert len(started["started"]) + len(started["failed"]) == 24
    world.scheduler.advance(2)
    after = statuses(client)
    assert "PENDING" not in after.values()
    assert any(c.old_status == "PENDING" and c.new_status == "CALLING" for c in world.changes)

    again = client.post("/registration/ingest-form").json()  # re-ingest keeps arrival's work
    assert again["new"] == 0
    assert statuses(client) == after


def test_analytics_endpoints(world: World, client: TestClient) -> None:
    client.post("/registration/ingest-form")
    summary = client.get("/analytics/summary").json()
    assert summary["participants"] == 100 and summary["teams"] == 25
    assert set(summary) >= {
        "registrations_over_time",
        "colleges",
        "cities",
        "states",
        "tracks",
        "skills",
        "gender",
        "accommodation",
        "arrivals",
        "sources",
        "data_quality",
    }
    assert summary["registrations_over_time"][-1]["cumulative"] == 100
    for path in ("colleges", "cities", "states", "tracks", "sources", "skills"):
        body = client.get(f"/analytics/{path}", params={"top": 3}).json()
        assert 0 < len(body) <= 3 and {"value", "count"} == set(body[0])
    assert client.get("/analytics/colleges", params={"top": 0}).status_code == 422
    assert sum(g["count"] for g in client.get("/analytics/gender").json()) == 100
    assert len(client.get("/analytics/accommodation").json()) == 4
    arrivals = client.get("/analytics/arrivals").json()
    assert sum(s["total"] for s in arrivals) == 98  # 2 unparseable arrival times
    assert client.get("/analytics/registrations-over-time").json()[0]["count"] >= 1
    quality = client.get("/analytics/data-quality").json()
    assert quality["participants_with_issues"] > 0
    assert client.get("/registration/report").json()["participants"] == 100


def test_personal_data_is_masked_in_responses(world: World, client: TestClient) -> None:
    client.post("/registration/ingest-form")
    people = client.get("/registration/participants").json()
    assert len(people) == 100
    for p in people:
        assert p["email"] == "" or "***@" in p["email"]
        assert p["phone"] == "" or "*" in p["phone"]
    teams = client.get("/registration/teams").json()
    assert len(teams) == 25 and teams[0]["team_id"] == "T001"
    preview = client.get("/registration/leaders/preview").json()
    assert len(preview["rows"]) == 23 and all("*" in r["phone"] for r in preview["rows"])


def test_upload_errors(client: TestClient) -> None:
    bad = client.post(
        "/registration/upload", content=b"\xff\xfe", headers={"Content-Type": "text/csv"}
    )
    assert bad.status_code == 400
    empty = client.post("/registration/upload", content=b"", headers={"Content-Type": "text/csv"})
    assert empty.status_code == 400
    big = client.post("/registration/upload", content=b"a" * 5_000_001)
    assert big.status_code == 413


def test_proposals_are_served_by_the_app(client: TestClient) -> None:
    assert client.get("/proposals").json() == []
    assert client.get("/audit-log").json() == []


def test_organizer_key_protects_feature_endpoints() -> None:
    world = World(organizer_api_key="organizer-secret-1")
    with TestClient(create_app(world.hp)) as client:
        assert client.get("/analytics/summary").status_code == 401
        assert client.post("/registration/ingest-form").status_code == 401
        assert client.get("/proposals").status_code == 401
        ok = client.get("/analytics/summary", headers={"X-Organizer-Key": "organizer-secret-1"})
        assert ok.status_code == 200


def test_fake_telegram_link_channel_reaches_synced_leaders() -> None:
    """MODE=fake with the default Telegram link channel: synced leaders get console
    chat ids, so /start-calls sends talk links (printed) instead of failing."""
    world = World(call_channel=CallChannel.TELEGRAM_LINK)
    with TestClient(create_app(world.hp)) as client:
        client.post("/registration/ingest-form")
        rows = client.get("/status").json()
        assert len(rows) == 23 and all(r["registered_with_bot"] for r in rows)
        started = client.post("/start-calls").json()
        assert (len(started["started"]), started["failed"], started["skipped"]) == (23, [], [])
        assert client.get("/bot-invites").json() == []
        assert client.post("/bot-invites").json() is None


def test_bot_invite_proposal_round_trip(world: World, client: TestClient) -> None:
    """Phone channel: nobody gets console chats, so all 23 are unregistered."""
    client.post("/registration/ingest-form")
    assert len(client.get("/bot-invites").json()) == 23
    proposal = client.post("/bot-invites").json()
    assert proposal["kind"] == "arrival.bot_invite" and proposal["status"] == "PENDING"
    assert len(proposal["payload"]["row_ids"]) == 23
    done = client.post(f"/proposals/{proposal['id']}/approve", json={"by": "asha"}).json()
    assert done["status"] == "EXECUTED" and done["result"].startswith("23 invite(s) sent")
    assert len(world.notifier.organizer) == 23  # no coordinators assigned yet
    audit = client.get("/audit-log").json()
    assert audit[-1]["proposal_id"] == proposal["id"]


def test_form_sync_status_follows_the_pull_button(
    client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = client.get("/registration/sync-status").json()
    assert before == {
        "interval_seconds": 0.0,
        "at": "",
        "ok": True,
        "new": 0,
        "participants": 0,
        "error": "",
    }
    pulled = client.post("/registration/ingest-form").json()
    after = client.get("/registration/sync-status").json()
    assert after["ok"] and after["at"] and after["participants"] == pulled["report"]["participants"]

    def not_linked() -> object:
        raise FormNotLinkedError("No tab 'Form Responses 1' in the Sheet yet.")

    monkeypatch.setattr(world.hp.registration.form_sync, "_ingest", not_linked)
    refused = client.post("/registration/ingest-form")
    assert refused.status_code == 409 and "Form Responses 1" in refused.json()["detail"]
    status = client.get("/registration/sync-status").json()
    assert not status["ok"] and "Form Responses 1" in status["error"]
