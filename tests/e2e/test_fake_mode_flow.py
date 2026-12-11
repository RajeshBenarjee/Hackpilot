"""End-to-end in MODE=fake: HTTP API -> campaign -> FakeCallProvider -> results ->
repository + notifications, with retries/timeouts on a virtual clock."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.api.app import create_app
from hackpilot.arrival.config import ArrivalSettings, CallChannel
from hackpilot.arrival.container import Container, build_container
from hackpilot.core.config import Mode
from tests.fakes import ManualScheduler, RecordingNotifier, make_leader

ROWS = [f"L{i:03d}" for i in range(1, 8)]  # one per demo scenario


class World:
    def __init__(self) -> None:
        self.settings = ArrivalSettings(
            _env_file=None,
            mode=Mode.FAKE,
            call_channel=CallChannel.PHONE,  # scripted phone-call simulation
            retry_delay_seconds=300,
            call_timeout_seconds=900,
            fake_call_delay_seconds=2,
            fake_arrivals_csv=None,  # the built-in demo scenarios, in Sheet order
        )
        self.repo = InMemoryRepository([make_leader(r, coordinator=f"Coord {r}") for r in ROWS])
        self.notifier = RecordingNotifier()
        self.scheduler = ManualScheduler()
        self.container: Container = build_container(
            self.settings, repository=self.repo, notifier=self.notifier, scheduler=self.scheduler
        )

    def status(self) -> dict[str, str]:
        return {x.row_id: x.status.value for x in self.repo.list_all()}


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    with TestClient(create_app(world.container)) as c:
        yield c


def test_full_fake_campaign(world: World, client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "mode": "fake"}

    started = client.post("/start-calls").json()
    assert started["started"] == [r for r in ROWS if r != "L006"]
    assert started["failed"] == ["L006"]  # simulated provider error on attempt 1

    world.scheduler.advance(2)  # first results arrive
    assert world.status() == {
        "L001": "CONFIRMED",  # reached
        "L002": "NO_ANSWER",  # no answer, retry scheduled
        "L003": "NO_ANSWER",  # busy, retry scheduled
        "L004": "DELAYED",  # 15 min late
        "L005": "ESCALATED",  # problem reported
        "L006": "NO_ANSWER",  # failed to place, retry scheduled
        "L007": "NO_ANSWER",  # voicemail, retry scheduled
    }

    world.scheduler.advance(300)  # retries placed
    world.scheduler.advance(2)  # retry results arrive
    final = world.status()
    assert final == {
        "L001": "CONFIRMED",
        "L002": "ESCALATED",  # no answer twice -> organizer
        "L003": "ESCALATED",  # answered on retry but 45 min late -> organizer
        "L004": "DELAYED",
        "L005": "ESCALATED",
        "L006": "CONFIRMED",
        "L007": "CONFIRMED",  # answered on retry: on schedule, not yet reached
    }

    world.scheduler.advance(3600)  # watchdogs fire; nothing changes, no extra calls
    assert world.status() == final
    assert world.scheduler.jobs == []

    leaders = {x.row_id: x for x in world.repo.list_all()}
    assert [leaders[r].attempts for r in ROWS] == [1, 2, 2, 1, 1, 2, 2]
    assert leaders["L003"].delay_minutes == 45 and leaders["L003"].eta == "12:10"
    assert leaders["L007"].reached is False and leaders["L007"].eta == "09:30"
    l7 = [m for name, m in world.notifier.coordinator if name == "Coord L007"]
    assert "on schedule" in l7[0]

    coordinators = [name for name, _ in world.notifier.coordinator]
    assert sorted(coordinators) == sorted(f"Coord {r}" for r in ROWS)  # everyone told once
    organizer = "\n".join(world.notifier.organizer)
    assert len(world.notifier.organizer) == 3
    assert "Leader L002" in organizer and "after 2 attempts" in organizer
    assert "Leader L003" in organizer and "Delayed 45 min" in organizer
    assert "Leader L005" in organizer and "Lost luggage" in organizer

    body = client.get("/status").json()
    assert {x["row_id"]: x["status"] for x in body} == final


def test_start_twice_does_not_double_call(world: World, client: TestClient) -> None:
    client.post("/start-calls")
    second = client.post("/start-calls").json()
    assert second == {"started": [], "failed": [], "skipped": [], "skip_reasons": {}}
