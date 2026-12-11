"""Live-mode wiring with the network replaced: calls are 'placed' by a stub
provider and results come back through POST /vapi/webhook as Vapi payloads."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.api.app import create_app
from hackpilot.arrival.config import ArrivalSettings, CallChannel
from hackpilot.arrival.container import build_container
from hackpilot.arrival.domain import TeamLeader, TravelStatus
from hackpilot.arrival.ports import CallProvider, RepositoryError
from hackpilot.core.config import Mode
from tests.fakes import ManualScheduler, RecordingNotifier, make_leader
from tests.vapi_payloads import end_of_call_report

SECRET = "webhook-secret-xyz"
AUTH = {"X-Vapi-Secret": SECRET}


class StubVapi(CallProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def place_call(self, leader: TeamLeader) -> str:
        call_id = f"call-{len(self.calls) + 1}"
        self.calls.append((leader.row_id, call_id))
        return call_id


class Env:
    def __init__(self, log_dir: Path) -> None:
        self.log_dir = log_dir
        settings = ArrivalSettings(
            _env_file=None,
            mode=Mode.LIVE,
            call_channel=CallChannel.PHONE,
            vapi_webhook_secret=SecretStr(SECRET),
        )
        self.repo = InMemoryRepository([make_leader("L001"), make_leader("L002")])
        self.notifier = RecordingNotifier()
        self.scheduler = ManualScheduler()
        self.vapi = StubVapi()
        self.container = build_container(
            settings,
            repository=self.repo,
            notifier=self.notifier,
            scheduler=self.scheduler,
            call_provider=self.vapi,
            payload_log_dir=log_dir,
        )


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path / "webhooks")


@pytest.fixture
def client(env: Env) -> Iterator[TestClient]:
    with TestClient(create_app(env.container)) as c:
        yield c


def post(client: TestClient, payload: dict[str, object], headers: dict[str, str] = AUTH) -> object:
    return client.post("/vapi/webhook", json=payload, headers=headers)


def test_secret_required_on_protected_routes(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.post("/start-calls").status_code == 401
    assert client.get("/status").status_code == 401
    assert client.post("/vapi/webhook", json={}).status_code == 401
    assert (
        client.post("/vapi/webhook", json={}, headers={"X-Vapi-Secret": "nope"}).status_code == 401
    )
    assert client.get("/status", headers={"Authorization": f"Bearer {SECRET}"}).status_code == 200


def test_answered_call_via_webhook(env: Env, client: TestClient) -> None:
    client.post("/start-calls", headers=AUTH)
    payload = end_of_call_report(
        call_id="call-1", row_id="L001", result={"reached": True, "notes": "at gate 2"}
    )
    response = client.post("/vapi/webhook", json=payload, headers=AUTH)
    assert response.json() == {
        "handled": True,
        "row_id": "L001",
        "action": "ALERT",
        "status": "CONFIRMED",
        "detail": "Reached station",
    }
    assert env.repo.get("L001").notes == "at gate 2"
    assert len(env.notifier.coordinator) == 1

    again = client.post("/vapi/webhook", json=payload, headers=AUTH).json()
    assert again["handled"] is False  # Vapi duplicate: no second alert
    assert len(env.notifier.coordinator) == 1


def test_unanswered_twice_escalates_via_webhook(env: Env, client: TestClient) -> None:
    client.post("/start-calls", headers=AUTH)
    client.post(
        "/vapi/webhook",
        headers=AUTH,
        json=end_of_call_report(
            call_id="call-2", row_id="L002", ended_reason="customer-did-not-answer"
        ),
    )
    assert env.repo.get("L002").status is TravelStatus.NO_ANSWER
    env.scheduler.advance(300)
    assert env.vapi.calls[-1] == ("L002", "call-3")
    # Row id only resolvable through the call-id index this time:
    client.post(
        "/vapi/webhook",
        headers=AUTH,
        json=end_of_call_report(call_id="call-3", row_id=None, ended_reason="voicemail"),
    )
    assert env.repo.get("L002").status is TravelStatus.ESCALATED
    assert len(env.notifier.organizer) == 1


def test_other_message_types_are_ignored(client: TestClient) -> None:
    r = client.post("/vapi/webhook", headers=AUTH, json={"message": {"type": "status-update"}})
    assert r.status_code == 200 and r.json()["handled"] is False


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("not json", 400),
        (end_of_call_report(row_id=None, call_id="unknown"), 422),
        (end_of_call_report(row_id="L999", result={"reached": True}), 404),
    ],
)
def test_bad_webhooks(client: TestClient, body: object, code: int) -> None:
    if isinstance(body, str):
        r = client.post("/vapi/webhook", content=body, headers=AUTH)
    else:
        r = client.post("/vapi/webhook", json=body, headers=AUTH)
    assert r.status_code == code


def test_repository_outage_is_503(
    env: Env, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: object) -> None:
        raise RepositoryError("Sheet unavailable")

    monkeypatch.setattr(env.repo, "list_all", down)
    monkeypatch.setattr(env.repo, "get_pending", down)
    monkeypatch.setattr(env.repo, "get", down)
    assert client.get("/status", headers=AUTH).status_code == 503
    assert client.post("/start-calls", headers=AUTH).status_code == 503
    payload = end_of_call_report(result={"reached": True})
    assert client.post("/vapi/webhook", json=payload, headers=AUTH).status_code == 503


def test_call_single_leader(env: Env, client: TestClient) -> None:
    assert client.post("/calls/L002").status_code == 401
    assert client.post("/calls/L002", headers=AUTH).json()["started"] == ["L002"]
    assert env.vapi.calls == [("L002", "call-1")]
    assert env.repo.get("L001").status is TravelStatus.PENDING  # nobody else called
    assert client.post("/calls/L002", headers=AUTH).json()["skipped"] == ["L002"]
    assert client.post("/calls/L999", headers=AUTH).status_code == 404


def test_raw_payloads_are_saved_locally(env: Env, client: TestClient) -> None:
    client.post("/calls/L001", headers=AUTH)
    client.post(
        "/vapi/webhook",
        headers=AUTH,
        json=end_of_call_report(call_id="call-1", result={"reached": True}),
    )
    client.post("/vapi/webhook", headers=AUTH, json={"message": {"type": "status-update"}})
    names = sorted(p.name for p in env.log_dir.iterdir())
    assert len(names) == 2
    assert any(n.endswith("-end-of-call-report.json") for n in names)
