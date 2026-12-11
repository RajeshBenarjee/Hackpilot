"""End-to-end, MODE=fake, CALL_CHANNEL=telegram_link, through the HTTP app:
link sent -> page -> session -> started -> webhook -> Sheet + coordinator alert,
and link ignored -> reminder -> escalation."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.api.app import create_app
from hackpilot.arrival.config import ArrivalSettings, CallChannel
from hackpilot.arrival.container import build_container
from hackpilot.arrival.domain import TravelStatus
from hackpilot.core.config import Mode
from tests.fakes import FakeTelegramBot, ManualScheduler, RecordingNotifier, make_leader
from tests.vapi_payloads import end_of_call_report

SECRET = "webhook-secret-xyz"
AUTH = {"X-Vapi-Secret": SECRET}
WINDOW = 600


class World:
    def __init__(self) -> None:
        settings = ArrivalSettings(
            _env_file=None,
            mode=Mode.FAKE,
            call_channel=CallChannel.TELEGRAM_LINK,
            public_base_url="https://demo.trycloudflare.com",
            vapi_public_key="pk_test_public",
            vapi_assistant_id="asst_1",
            vapi_webhook_secret=SecretStr(SECRET),
            link_response_timeout_seconds=WINDOW,
            retry_delay_seconds=300,  # ignored for this channel: reminder is immediate
        )
        self.repo = InMemoryRepository(
            [
                make_leader("L001", chat_id="555", phone="9000000001", coordinator="Coord A"),
                make_leader("L002", chat_id="666", phone="9000000002", coordinator="Coord B"),
                make_leader("L003", phone="9000000003", coordinator="Coord C"),  # not registered
            ]
        )
        self.bot = FakeTelegramBot()
        self.notifier = RecordingNotifier()
        self.scheduler = ManualScheduler()
        self.container = build_container(
            settings,
            repository=self.repo,
            notifier=self.notifier,
            scheduler=self.scheduler,
            telegram_bot=self.bot,
        )

    def status(self, row: str) -> TravelStatus:
        return self.repo.get(row).status

    def token_for(self, chat_id: str, index: int = -1) -> str:
        return self.bot.link_urls(chat_id)[index].rsplit("/", 1)[1]


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    with TestClient(create_app(world.container)) as c:
        yield c


def report(attempt_id: str, **kwargs: Any) -> dict[str, Any]:
    payload = end_of_call_report(row_id=None, call_id="vapi-web-call-1", **kwargs)
    payload["message"]["artifact"]["variableValues"] = {
        "attempt_id": attempt_id,
        "row_id": "FORGED",
    }
    return payload


def test_link_talk_webhook_updates_sheet_and_alerts(world: World, client: TestClient) -> None:
    started = client.post("/start-calls", headers=AUTH).json()
    assert started["started"] == ["L001", "L002"] and started["failed"] == []
    assert started["skipped"] == ["L003"]
    assert started["skip_reasons"] == {"L003": "not registered with bot"}
    assert world.status("L001") is TravelStatus.CALLING
    token = world.token_for("555")

    # Opening the page (or a link preview) does not use the link; page has no leader data.
    for _ in range(2):
        page = client.get(f"/talk/{token}")
        assert page.status_code == 200 and "Start talking" in page.text
    assert "L001" not in page.text and "9000000001" not in page.text
    assert "esm.sh/@vapi-ai/web@3.1.1" in page.text
    assert page.headers["cache-control"] == "no-store"

    session = client.post(f"/talk/{token}/session").json()
    assert session["publicKey"] == "pk_test_public" and session["assistantId"] == "asst_1"
    variables = session["assistantOverrides"]["variableValues"]
    assert set(session["assistantOverrides"]) == {"variableValues"}  # no metadata
    assert variables["leader_name"] == "Leader L001" and variables["station"] == "Test Junction"
    assert variables["attempt_id"].startswith("att_")
    assert "phone" not in str(session) and "9000000001" not in str(session)
    assert client.post(f"/talk/{token}/session").status_code == 200  # mic retry is fine

    assert client.post(f"/talk/{token}/started").status_code == 204
    assert client.post(f"/talk/{token}/started").status_code == 410
    assert client.post(f"/talk/{token}/session").status_code == 410
    assert client.get(f"/talk/{token}").status_code == 410

    result = client.post(
        "/vapi/webhook",
        headers=AUTH,
        json=report(variables["attempt_id"], result={"reached": True, "notes": "At platform 1"}),
    ).json()
    assert result["handled"] and result["row_id"] == "L001" and result["status"] == "CONFIRMED"
    leader = world.repo.get("L001")
    assert (leader.status, leader.reached, leader.notes) == (
        TravelStatus.CONFIRMED,
        True,
        "At platform 1",
    )
    assert [name for name, _ in world.notifier.coordinator] == ["Coord A"]
    assert "has reached Test Junction" in world.notifier.coordinator[0][1]

    # The unregistered leader was skipped untouched: still PENDING, no attempt used,
    # nobody escalated. Organizers see "registered with bot: no" instead.
    world.scheduler.advance(0)
    assert world.status("L003") is TravelStatus.PENDING
    assert world.repo.get("L003").attempts == 0
    assert not [m for m in world.notifier.organizer if "L003" in m]
    rows = {r["row_id"]: r for r in client.get("/status", headers=AUTH).json()}
    assert rows["L003"]["registered_with_bot"] is False
    assert rows["L001"]["registered_with_bot"] is True


def test_ignored_link_gets_reminder_then_escalates(world: World, client: TestClient) -> None:
    client.post("/calls/L002", headers=AUTH)
    assert len(world.bot.link_urls("666")) == 1
    world.scheduler.advance(WINDOW - 1)
    assert len(world.bot.link_urls("666")) == 1 and world.notifier.organizer == []

    world.scheduler.advance(1)  # 10 min, no completed call -> one reminder
    links = world.bot.link_urls("666")
    assert len(links) == 2 and "Reminder" in world.bot.sent[-1][1]
    assert world.status("L002") is TravelStatus.CALLING
    assert world.repo.get("L002").attempts == 2

    world.scheduler.advance(WINDOW)  # still nothing -> escalate (policy unchanged)
    assert world.status("L002") is TravelStatus.ESCALATED
    assert len(world.notifier.organizer) == 1 and "Leader L002" in world.notifier.organizer[0]
    assert "after 2 attempts" in world.notifier.organizer[0]
    assert len(world.bot.link_urls("666")) == 2  # no third link

    # A link tapped after escalation tells the leader to contact their coordinator.
    page = client.get(f"/talk/{world.token_for('666')}")
    assert page.status_code == 200 and "coordinator" in page.text
    assert client.post(f"/talk/{world.token_for('666')}/session").status_code == 409


def test_unknown_and_forged_links(world: World, client: TestClient) -> None:
    assert client.get("/talk/not-a-real-token").status_code == 404
    assert client.post("/talk/not-a-real-token/session").status_code == 404
    assert client.post("/talk/not-a-real-token/started").status_code == 404
    forged = report("att_forged", result={"reached": True})
    assert client.post("/vapi/webhook", headers=AUTH, json=forged).status_code == 422


def test_session_needs_vapi_web_config(world: World) -> None:
    settings = ArrivalSettings(
        _env_file=None, mode=Mode.FAKE, public_base_url="https://x.example.org"
    )
    container = build_container(
        settings,
        repository=world.repo,
        notifier=world.notifier,
        scheduler=world.scheduler,
        telegram_bot=world.bot,
    )
    with TestClient(create_app(container)) as c:
        c.post("/calls/L001")
        token = world.bot.link_urls("555")[-1].rsplit("/", 1)[1]
        assert c.post(f"/talk/{token}/session").status_code == 503
