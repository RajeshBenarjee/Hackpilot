import dataclasses
import logging
from dataclasses import dataclass

import pytest

from hackpilot.core.events import DomainEvent, InMemoryEventBus, LeaderStatusChanged


@dataclass(frozen=True, kw_only=True)
class Pinged(DomainEvent):
    n: int


@dataclass(frozen=True, kw_only=True)
class LoudPinged(Pinged):
    pass


@dataclass(frozen=True, kw_only=True)
class Other(DomainEvent):
    pass


def changed(**overrides: object) -> LeaderStatusChanged:
    fields: dict[str, object] = {
        "row_id": "L001",
        "old_status": "CALLING",
        "new_status": "DELAYED",
        "eta": "10:30",
        "delay_minutes": 20,
    }
    return LeaderStatusChanged(**(fields | overrides))  # type: ignore[arg-type]


def test_publish_without_subscribers_is_a_no_op() -> None:
    InMemoryEventBus().publish(Pinged(n=1))


def test_handlers_get_matching_events_in_subscription_order() -> None:
    bus = InMemoryEventBus()
    seen: list[str] = []
    bus.subscribe(Pinged, lambda e: seen.append(f"a{e.n}"))
    bus.subscribe(Other, lambda e: seen.append("other"))
    bus.subscribe(Pinged, lambda e: seen.append(f"b{e.n}"))
    bus.publish(Pinged(n=1))
    bus.publish(Pinged(n=2))
    assert seen == ["a1", "b1", "a2", "b2"]


def test_subscribing_to_a_base_class_receives_subclasses() -> None:
    bus = InMemoryEventBus()
    everything: list[DomainEvent] = []
    pings: list[Pinged] = []
    bus.subscribe(DomainEvent, everything.append)
    bus.subscribe(Pinged, pings.append)
    bus.publish(LoudPinged(n=3))
    bus.publish(Other())
    assert [type(e) for e in everything] == [LoudPinged, Other]
    assert [p.n for p in pings] == [3]


def test_failing_subscriber_is_logged_and_others_still_run(
    caplog: pytest.LogCaptureFixture,
) -> None:
    bus = InMemoryEventBus()
    seen: list[int] = []

    def boom(event: Pinged) -> None:
        raise RuntimeError("subscriber bug")

    bus.subscribe(Pinged, boom)
    bus.subscribe(Pinged, lambda e: seen.append(e.n))
    with caplog.at_level(logging.ERROR, logger="hackpilot.core.events"):
        bus.publish(Pinged(n=7))  # must not raise
    assert seen == [7]
    assert caplog.records[0].getMessage() == "Event subscriber failed"
    assert caplog.records[0].event == "Pinged"  # type: ignore[attr-defined]


def test_handler_may_subscribe_while_handling() -> None:
    bus = InMemoryEventBus()
    late: list[int] = []

    def first(event: Pinged) -> None:
        bus.subscribe(Pinged, lambda e: late.append(e.n))

    bus.subscribe(Pinged, first)
    bus.publish(Pinged(n=1))  # the new handler is not called for this event
    bus.publish(Pinged(n=2))
    assert late == [2]


def test_events_are_immutable_and_timestamped_in_utc() -> None:
    event = changed()
    assert event.occurred_at.utcoffset() is not None
    assert event.occurred_at.utcoffset().total_seconds() == 0  # type: ignore[union-attr]
    with pytest.raises(dataclasses.FrozenInstanceError):
        event.new_status = "CONFIRMED"  # type: ignore[misc]


def test_leader_status_changed_carries_plain_values() -> None:
    event = changed(eta=None, delay_minutes=None)
    assert (event.row_id, event.old_status, event.new_status) == ("L001", "CALLING", "DELAYED")
    assert event.eta is None and event.delay_minutes is None
