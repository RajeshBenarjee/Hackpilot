"""Web portal backend: sign-in cookie, roles, CSRF origin check, coordinator scoping,
live events (SSE) and the read-only settings view."""

import asyncio
import threading
import time
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.auth import Principal, Role
from hackpilot.core.auth.setup import DEMO_PASSWORD
from hackpilot.core.config import Mode
from hackpilot.core.events import InMemoryEventBus, LeadersSynced, LeaderStatusChanged
from hackpilot.core.live import LiveFeed, LiveMessage, accepts_for, stream
from tests.fakes import ManualScheduler, RecordingNotifier

ORIGIN = "http://localhost:5173"


def build(**kw: object) -> HackPilot:
    base: dict[str, object] = {
        "mode": Mode.FAKE,
        "call_channel": CallChannel.PHONE,
        "event_date": date(2026, 12, 20),
        "fake_call_delay_seconds": 2,
    }
    settings = AppSettings(_env_file=None, **(base | kw))  # type: ignore[arg-type]
    return build_hackpilot(settings, notifier=RecordingNotifier(), scheduler=ManualScheduler())


@pytest.fixture
def hp() -> HackPilot:
    return build()


@pytest.fixture
def client(hp: HackPilot) -> Iterator[TestClient]:
    with TestClient(create_app(hp)) as c:
        yield c


def login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> None:
    r = client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


def test_login_me_logout(client: TestClient) -> None:
    assert client.get("/auth/me").status_code == 401
    r = client.post("/auth/login", json={"email": "admin@example.org", "password": "nope"})
    assert r.status_code == 401
    r = client.post("/auth/login", json={"email": "Admin@example.org", "password": DEMO_PASSWORD})
    assert r.status_code == 200 and r.json()["role"] == "admin"
    cookie = r.headers["set-cookie"]
    assert "hp_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert client.get("/auth/me").json()["email"] == "admin@example.org"
    assert client.post("/auth/logout").json() == {"ok": True}
    assert client.get("/auth/me").status_code == 401


def test_repeated_failures_are_throttled(client: TestClient) -> None:
    for _ in range(5):
        client.post("/auth/login", json={"email": "x@example.org", "password": "bad"})
    r = client.post("/auth/login", json={"email": "x@example.org", "password": "bad"})
    assert r.status_code == 429


def test_session_role_decides_even_in_fake_mode(client: TestClient) -> None:
    assert client.get("/proposals").status_code == 200  # no session, no key: fake mode
    login(client, "coord1@example.org")
    assert client.get("/proposals").status_code == 403
    assert client.post("/start-calls").status_code == 403
    login(client, "judge01@example.org")
    assert client.get("/status").status_code == 403
    login(client, "admin@example.org")
    assert client.get("/proposals").status_code == 200


def test_cookie_writes_need_an_allowed_origin(client: TestClient) -> None:
    login(client, "admin@example.org")
    evil = {"Origin": "https://evil.example"}
    assert client.post("/registration/ingest-form", headers=evil).status_code == 403
    ok = client.post("/registration/ingest-form", headers={"Origin": ORIGIN})
    assert ok.status_code == 200 and ok.json()["new"] == 111
    bad_login = client.post(
        "/auth/login",
        json={"email": "admin@example.org", "password": DEMO_PASSWORD},
        headers=evil,
    )
    assert bad_login.status_code == 403


def test_coordinators_see_only_their_station(client: TestClient) -> None:
    client.post("/registration/ingest-form")
    everyone = client.get("/status").json()
    login(client, "coord1@example.org")
    station = client.get("/auth/me").json()["station"]
    mine = client.get("/status").json()
    assert mine and {r["station"] for r in mine} == {station}
    assert len(mine) < len(everyone)


def test_webhook_ignores_sessions() -> None:
    hp = build(vapi_webhook_secret=SecretStr("hook-secret"))
    with TestClient(create_app(hp)) as client:
        login(client, "admin@example.org")
        assert client.post("/vapi/webhook", json={}).status_code == 401
        assert client.get("/status").status_code == 200  # admin session, no secret


def test_sign_in_is_refused_without_a_secret_in_live_mode(hp: HackPilot) -> None:
    object.__setattr__(hp.auth, "codec", None)
    with TestClient(create_app(hp)) as client:
        r = client.post("/auth/login", json={"email": "admin@example.org", "password": "x"})
        assert r.status_code == 503


def test_settings_need_a_session_or_the_key_in_live_mode() -> None:
    hp = build(organizer_api_key=SecretStr("k"))
    with TestClient(create_app(hp)) as client:
        assert client.get("/settings").status_code == 401
        assert client.get("/settings", headers={"X-Organizer-Key": "k"}).status_code == 200


def test_settings_view_has_no_secrets(client: TestClient) -> None:
    body = client.get("/settings").json()
    assert body["mode"] == "fake" and body["email"] == "outbox" and body["sign_in"] is True
    assert body["call_channel"] == "phone" and len(body["judging_rooms"]) == 3
    assert "secret" not in str(body).lower()
    login(client, "judge01@example.org")
    assert client.get("/settings").status_code == 200  # every role sees the event details


def test_live_feed_filters_by_role_and_station() -> None:
    admin = Principal("a", "A", Role.ADMIN)
    coord = Principal("c", "C", Role.COORDINATOR, "Kacheguda")
    other = Principal("o", "O", Role.COORDINATOR, "Lingampalli")
    proposal = LiveMessage("proposal", {"proposal_id": "P"})
    arrival = LiveMessage("arrival", {"row_id": "T001"}, "Kacheguda")
    assert accepts_for(admin)(proposal) and accepts_for(admin)(arrival)
    assert accepts_for(coord)(arrival) and not accepts_for(coord)(proposal)
    assert not accepts_for(other)(arrival)
    roster = LiveMessage("roster", {"inserted": 1, "updated": 0})
    assert accepts_for(coord)(roster) and accepts_for(other)(roster)
    assert arrival.sse().startswith("event: arrival\ndata: {")


def test_leader_sync_publishes_a_roster_message_only_on_change() -> None:
    feed = LiveFeed()
    seen: list[LiveMessage] = []
    feed.publish = seen.append  # type: ignore[method-assign,assignment]
    bus = InMemoryEventBus()
    feed.attach(bus)
    bus.publish(LeadersSynced(inserted=0, updated=0))
    assert seen == []
    bus.publish(LeadersSynced(inserted=2, updated=1))
    assert seen == [LiveMessage("roster", {"inserted": 2, "updated": 1})]


def test_stream_yields_hello_messages_and_heartbeats() -> None:
    feed = LiveFeed()

    async def scenario() -> list[str]:
        async def connected() -> bool:
            return False

        chunks: list[str] = []
        gen = stream(feed, Principal("a", "A", Role.ADMIN), connected, heartbeat=0.01, limit=1)
        chunks.append(await gen.__anext__())  # hello (subscribed now)
        chunks.append(await gen.__anext__())  # heartbeat: nothing published yet
        feed.publish(LiveMessage("proposal", {"proposal_id": "P1"}))
        chunks.extend([c async for c in gen])
        return chunks

    chunks = asyncio.run(scenario())
    assert chunks[0].startswith("event: hello") and chunks[1] == ": heartbeat\n\n"
    assert chunks[2].startswith("event: proposal") and '"P1"' in chunks[2]
    assert feed.subscriber_count() == 0

    async def gone() -> list[str]:
        async def disconnected() -> bool:
            return True

        return [c async for c in stream(feed, Principal("a", "A", Role.ADMIN), disconnected)]

    assert len(asyncio.run(gone())) == 1  # hello, then the client is gone


def test_events_endpoint_streams_proposals_and_arrivals(hp: HackPilot) -> None:
    with TestClient(create_app(hp)) as client:
        assert client.get("/events/stream").status_code == 401
        login(client, "judge01@example.org")
        assert client.get("/events/stream").status_code == 403
        login(client, "admin@example.org")

        def publish_when_subscribed() -> None:
            deadline = time.monotonic() + 5
            while hp.live.subscriber_count() == 0 and time.monotonic() < deadline:
                time.sleep(0.01)
            hp.events.publish(
                LeaderStatusChanged(
                    row_id="T001",
                    old_status="PENDING",
                    new_status="DELAYED",
                    eta=None,
                    delay_minutes=15,
                )
            )

        worker = threading.Thread(target=publish_when_subscribed)
        worker.start()
        with client.stream("GET", "/events/stream", params={"limit": 1}) as r:
            assert r.headers["content-type"].startswith("text/event-stream")
            text = "".join(r.iter_text())
        worker.join()
        assert "event: hello" in text and "event: arrival" in text and '"DELAYED"' in text


def test_proposals_publish_created_and_decided_events(client: TestClient, hp: HackPilot) -> None:
    seen: list[LiveMessage] = []
    hp.live.publish = seen.append  # type: ignore[method-assign,assignment]
    client.post("/registration/ingest-form")
    proposal = client.post("/logistics/rooms/plan").json()
    client.post(f"/proposals/{proposal['proposal_id']}/approve", json={"by": "t"})
    topics = [(m.topic, m.data["status"]) for m in seen if m.topic == "proposal"]
    assert ("proposal", "PENDING") in topics and ("proposal", "EXECUTED") in topics


def test_signed_in_decisions_are_recorded_under_the_users_email(client: TestClient) -> None:
    client.post("/registration/ingest-form")
    first = client.post("/logistics/rooms/plan").json()["proposal_id"]
    login(client, "admin@example.org")
    r = client.post(
        f"/proposals/{first}/approve", json={"by": "Someone Else"}, headers={"Origin": ORIGIN}
    )
    assert r.json()["decided_by"] == "admin@example.org"
    client.post("/auth/logout")
    second = client.post("/logistics/rooms/plan").json()["proposal_id"]
    r = client.post(f"/proposals/{second}/reject", json={"by": "script", "reason": "x"})
    assert r.json()["decided_by"] == "script"


def test_coordinators_call_only_their_own_leaders(client: TestClient) -> None:
    client.post("/registration/ingest-form")
    everyone = client.get("/status").json()
    login(client, "coord1@example.org")
    station = client.get("/auth/me").json()["station"]
    mine = next(r["row_id"] for r in everyone if r["station"] == station)
    other = next(r["row_id"] for r in everyone if r["station"] != station)
    origin = {"Origin": ORIGIN}
    assert client.post(f"/calls/{mine}", headers=origin).status_code == 200
    assert client.post(f"/calls/{other}", headers=origin).status_code == 403
    assert client.post("/calls/NOPE", headers=origin).status_code == 404
    assert client.post("/start-calls", headers=origin).status_code == 403


def test_bot_invites_list_unregistered_leaders(client: TestClient) -> None:
    client.post("/registration/ingest-form")
    rows = client.get("/bot-invites").json()
    assert rows and set(rows[0]) == {"row_id", "name", "group_name", "coordinator"}
