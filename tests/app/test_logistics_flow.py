"""Milestone 3 e2e (fake mode, synthetic event): rooms and pickups are planned with
CP-SAT, approved as proposals, emailed/messaged; a reported delay triggers a re-plan."""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.auth.setup import DEMO_PASSWORD
from hackpilot.core.config import Mode
from hackpilot.core.mail import OutboxMailer
from tests.fakes import ManualScheduler, RecordingNotifier


class World:
    def __init__(self, tmp_path: Path) -> None:
        settings = AppSettings(
            _env_file=None,
            mode=Mode.FAKE,
            call_channel=CallChannel.PHONE,
            event_date=date(2026, 12, 20),
            fake_call_delay_seconds=2,
        )
        self.scheduler = ManualScheduler()
        self.notifier = RecordingNotifier()
        self.mailer = OutboxMailer(tmp_path / "outbox")
        self.tmp = tmp_path
        self.hp: HackPilot = build_hackpilot(
            settings,
            notifier=self.notifier,
            scheduler=self.scheduler,
            mailer=self.mailer,
            artifacts_dir=tmp_path,
            promotion_scheduler=ManualScheduler(),
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    with TestClient(create_app(world.hp)) as c:
        yield c


def approve(client: TestClient, proposal_id: str) -> dict[str, str]:
    result: dict[str, str] = client.post(
        f"/proposals/{proposal_id}/approve", json={"by": "organizer"}
    ).json()
    return result


def test_rooms_pickups_and_delay_replan(world: World, client: TestClient) -> None:
    client.post("/registration/ingest-form")
    assert len(client.get("/status").json()) == 23  # leaders synced automatically

    # Rooms: proposal first, nothing written or sent until approved.
    proposal = client.post("/logistics/rooms/plan").json()
    assert proposal["status"] == "PENDING" and "70 of 73 guests" in proposal["summary"]
    assert client.get("/logistics/rooms").json()["approved"] is False
    assert world.mailer.sent == []
    done = approve(client, proposal["proposal_id"])
    assert done["status"] == "EXECUTED", done
    rooms = client.get("/logistics/rooms").json()
    assert (rooms["guests"], rooms["beds"], len(rooms["unassigned"])) == (73, 74, 3)
    assert all("no female bed left" in u["reason"] for u in rooms["unassigned"])
    for room in rooms["rooms"]:
        assert len(room["occupants"]) <= room["capacity"]
    assert sum(1 for e in world.mailer.sent if e.tag == "room") == 70
    assert sum(1 for e in world.mailer.sent if e.tag == "room-pending") == 3
    assert "3 guest(s) without a bed" in world.notifier.organizer[-1]
    assert (world.tmp / "logistics" / "room_plan.csv").exists()
    assert "@" not in str(rooms)  # API never returns contact details

    # Pickups.
    proposal = client.post("/logistics/pickups/plan").json()
    assert approve(client, proposal["proposal_id"])["status"] == "EXECUTED"
    pickups = client.get("/logistics/pickups").json()
    scheduled = {t["team_id"] for trip in pickups["trips"] for t in trip["teams"]}
    unserved = {u["team_id"] for u in pickups["unserved"]}
    assert len(scheduled) + len(unserved) == 25
    for trip in pickups["trips"]:
        assert trip["seats_used"] <= trip["capacity"] and trip["coordinator"]
    briefed = {name for name, _ in world.notifier.coordinator}
    assert len(briefed) == len({t["station"] for t in pickups["trips"]})
    assert any(e.tag == "pickup" for e in world.mailer.sent)
    assert all(
        row["coordinator"] for row in client.get("/status").json() if row["row_id"] in scheduled
    )

    # Arrival calls: delays move teams to a later pickup -> re-plan proposal.
    before = {t["team_id"]: trip["pickup_at"] for trip in pickups["trips"] for t in trip["teams"]}
    world.notifier.coordinator.clear()
    client.post("/start-calls")
    world.scheduler.advance(2)  # first results (BUSY for the long delays)
    world.scheduler.advance(300)  # retries
    world.scheduler.advance(2)
    delays = {a["team_id"]: a["delay_minutes"] for a in client.get("/logistics/arrivals").json()}
    assert sorted(set(delays.values())) == [0, 10, 15, 20, 25, 45]
    pending = [
        p
        for p in client.get("/proposals", params={"status": "PENDING"}).json()
        if p["kind"] == "logistics.pickup_replan"
    ]
    assert len(pending) == 1  # newer re-plans supersede older pending ones
    rejected = [
        p
        for p in client.get("/proposals", params={"status": "REJECTED"}).json()
        if p["kind"] == "logistics.pickup_replan"
    ]
    assert all(p["decided_by"] == "system" for p in rejected)
    result = approve(client, pending[0]["id"])
    assert result["status"] == "EXECUTED" and "Re-planned" in result["result"]
    after = client.get("/logistics/pickups").json()
    moved = {
        t["team_id"]
        for trip in after["trips"]
        for t in trip["teams"]
        if before.get(t["team_id"]) not in (None, trip["pickup_at"])
    }
    assert moved and all(delays[team] > 0 for team in moved)
    changed = [(n, m) for n, m in world.notifier.coordinator if "Pickup plan changed" in m]
    assert changed and all(name for name, _ in changed)
    # arrival's own alerts now reach the station coordinator logistics filled in
    reached = [n for n, m in world.notifier.coordinator if "has reached" in m]
    assert reached and all(reached)
    assert any(e.tag == "pickup-change" for e in world.mailer.sent)

    # Re-plan history: newest first, with readable team names.
    history = client.get("/logistics/replans").json()
    assert history[0]["status"] == "EXECUTED" and history[0]["changes"]
    assert all(c["team_name"] and c["before"] != c["after"] for c in history[0]["changes"])
    assert {h["status"] for h in history[1:]} <= {"REJECTED"}

    # A signed-in coordinator sees only their station; rooms and history stay admin-only.
    everyone = client.get("/logistics/pickups").json()["trips"]
    login = {"email": "coord1@example.org", "password": DEMO_PASSWORD}
    assert client.post("/auth/login", json=login).status_code == 200
    station = client.get("/auth/me").json()["station"]
    mine = client.get("/logistics/pickups").json()["trips"]
    assert mine == [t for t in everyone if t["station"] == station]
    assert {a["station"] for a in client.get("/logistics/arrivals").json()} <= {station}
    assert client.get("/logistics/rooms").status_code == 403
    assert client.get("/logistics/replans").status_code == 403
    judge = {"email": "judge01@example.org", "password": DEMO_PASSWORD}
    assert client.post("/auth/login", json=judge).status_code == 200
    assert client.get("/logistics/pickups").status_code == 403


def test_auto_approve_executes_plans_immediately(tmp_path: Path) -> None:
    world = World(tmp_path)
    object.__setattr__(world.hp.proposals, "_auto_approve", True)
    with TestClient(create_app(world.hp)) as client:
        client.post("/registration/ingest-form")
        assert client.post("/logistics/rooms/plan").json()["status"] == "EXECUTED"
        assert client.get("/logistics/rooms").json()["approved"] is True
