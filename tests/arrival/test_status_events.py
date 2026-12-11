"""Arrival publishes LeaderStatusChanged on every row update that changes status/ETA/delay."""

from dataclasses import replace

from hackpilot.arrival.adapters.fake_call_provider import FakeCallProvider, ScriptedCall
from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.config import ArrivalSettings, CallChannel
from hackpilot.arrival.container import build_container
from hackpilot.arrival.domain import CallOutcome, CallResult, EscalationPolicy, TravelStatus
from hackpilot.arrival.services import CallCampaignService, CallResultHandler
from hackpilot.arrival.services.status_events import status_change_event
from hackpilot.core.config import Mode
from hackpilot.core.events import InMemoryEventBus, LeaderStatusChanged
from tests.fakes import ManualScheduler, RecordingNotifier, make_leader


def recorder(bus: InMemoryEventBus) -> list[LeaderStatusChanged]:
    seen: list[LeaderStatusChanged] = []
    bus.subscribe(LeaderStatusChanged, seen.append)
    return seen


def summary(events: list[LeaderStatusChanged]) -> list[tuple[str, str, str]]:
    return [(e.row_id, e.old_status, e.new_status) for e in events]


def test_event_only_when_status_eta_or_delay_change() -> None:
    before = make_leader()
    assert status_change_event(before, replace(before, chat_id="42", notes="x")) is None
    assert status_change_event(before, replace(before, eta="11:00")) is not None
    assert status_change_event(before, replace(before, delay_minutes=5)) is not None
    event = status_change_event(before, before.start_call())
    assert event is not None
    assert (event.row_id, event.old_status, event.new_status) == ("L001", "PENDING", "CALLING")


def test_result_handler_publishes_after_updating_the_row() -> None:
    repo = InMemoryRepository([make_leader().start_call()])
    bus = InMemoryEventBus()
    seen: list[TravelStatus] = []
    bus.subscribe(LeaderStatusChanged, lambda e: seen.append(repo.get(e.row_id).status))
    events = recorder(bus)
    handler = CallResultHandler(repo, RecordingNotifier(), EscalationPolicy(), events=bus)

    handler.handle(CallResult("L001", CallOutcome.ANSWERED, eta="10:40", delay_minutes=20))

    assert summary(events) == [("L001", "CALLING", "DELAYED")]
    assert (events[0].eta, events[0].delay_minutes) == ("10:40", 20)
    assert seen == [TravelStatus.DELAYED]  # subscriber sees the row already written


def test_ignored_result_publishes_nothing() -> None:
    repo = InMemoryRepository([make_leader()])  # PENDING, not being called
    bus = InMemoryEventBus()
    events = recorder(bus)
    CallResultHandler(repo, RecordingNotifier(), EscalationPolicy(), events=bus).handle(
        CallResult("L001", CallOutcome.ANSWERED, reached=True)
    )
    assert events == []


def test_campaign_publishes_calling_then_result() -> None:
    repo = InMemoryRepository([make_leader()])
    bus = InMemoryEventBus()
    events = recorder(bus)
    provider = FakeCallProvider({"L001": [ScriptedCall(reached=True)]})
    handler = CallResultHandler(repo, RecordingNotifier(), EscalationPolicy(), events=bus)
    campaign = CallCampaignService(repo, provider, handler, ManualScheduler(), 300, 900, events=bus)

    campaign.start()
    for result in provider.take_undelivered():
        campaign.handle_result(result)

    assert summary(events) == [("L001", "PENDING", "CALLING"), ("L001", "CALLING", "CONFIRMED")]


def run_fake_campaign(bus: InMemoryEventBus) -> dict[str, str]:
    rows = [f"L{i:03d}" for i in range(1, 8)]
    repo = InMemoryRepository([make_leader(r) for r in rows])
    scheduler = ManualScheduler()
    settings = ArrivalSettings(
        _env_file=None, mode=Mode.FAKE, call_channel=CallChannel.PHONE
    )
    container = build_container(
        settings,
        repository=repo,
        notifier=RecordingNotifier(),
        scheduler=scheduler,
        events=bus,
    )
    assert container.events is bus
    container.campaign.start()
    for _ in range(10):
        scheduler.advance(1000)
    return {x.row_id: x.status.value for x in repo.list_all()}


def test_container_events_track_every_row_to_its_final_status() -> None:
    bus = InMemoryEventBus()
    events = recorder(bus)
    final = run_fake_campaign(bus)
    last = {e.row_id: e.new_status for e in events}
    assert last == final
    for prev, nxt in zip(events, events[1:], strict=False):
        if prev.row_id == nxt.row_id:
            assert nxt.old_status == prev.new_status


def test_failing_subscriber_does_not_change_arrival_behavior() -> None:
    baseline = run_fake_campaign(InMemoryEventBus())
    broken = InMemoryEventBus()

    def boom(event: LeaderStatusChanged) -> None:
        raise RuntimeError("downstream module bug")

    broken.subscribe(LeaderStatusChanged, boom)
    assert run_fake_campaign(broken) == baseline
