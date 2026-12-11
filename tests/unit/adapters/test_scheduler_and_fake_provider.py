import threading

import pytest

from hackpilot.arrival.adapters.fake_call_provider import (
    DEMO_SCENARIOS,
    FakeCallProvider,
    ScriptedCall,
    demo_scripts,
)
from hackpilot.arrival.domain import CallOutcome, CallResult
from hackpilot.arrival.ports import CallProviderError, SchedulerError
from hackpilot.core.threading_scheduler import ThreadingScheduler
from tests.fakes import ManualScheduler, make_leader


def test_threading_scheduler_runs_job_once() -> None:
    scheduler = ThreadingScheduler()
    done = threading.Event()
    seen: list[str] = []

    def job(row: str) -> None:
        seen.append(row)
        done.set()

    scheduler.schedule_retry("L001", 0.01, job)
    assert done.wait(2)
    assert seen == ["L001"]
    scheduler.shutdown()


def test_threading_scheduler_survives_failing_job(caplog: pytest.LogCaptureFixture) -> None:
    scheduler = ThreadingScheduler()
    done = threading.Event()

    def bad(row: str) -> None:
        done.set()
        raise RuntimeError("boom")

    scheduler.schedule_retry("L001", 0, bad)
    assert done.wait(2)
    scheduler.shutdown()


def test_threading_scheduler_shutdown_cancels_and_rejects() -> None:
    scheduler = ThreadingScheduler()
    ran: list[str] = []
    scheduler.schedule_retry("L001", 60, ran.append)
    assert scheduler.pending == 1
    scheduler.shutdown()
    assert scheduler.pending == 0 and ran == []
    with pytest.raises(SchedulerError):
        scheduler.schedule_retry("L001", 1, ran.append)
    with pytest.raises(SchedulerError):
        ThreadingScheduler().schedule_retry("L001", -1, ran.append)


def test_fake_provider_follows_script_and_repeats_last() -> None:
    provider = FakeCallProvider(
        {"L001": [ScriptedCall(CallOutcome.BUSY), ScriptedCall(reached=True)]}
    )
    for _ in range(3):
        provider.place_call(make_leader("L001"))
    outcomes = [r.outcome for r in provider.take_undelivered()]
    assert outcomes == [CallOutcome.BUSY, CallOutcome.ANSWERED, CallOutcome.ANSWERED]
    assert [c for _, c in provider.placed] == ["fake-1", "fake-2", "fake-3"]


def test_fake_provider_default_and_failure() -> None:
    provider = FakeCallProvider({"L002": [ScriptedCall(fail_to_place=True)]})
    provider.place_call(make_leader("L001"))
    assert provider.take_undelivered()[0].reached is True
    with pytest.raises(CallProviderError):
        provider.place_call(make_leader("L002"))


def test_fake_provider_delivers_through_scheduler() -> None:
    scheduler = ManualScheduler()
    received: list[CallResult] = []
    provider = FakeCallProvider({}, scheduler=scheduler, delivery_delay_seconds=2)
    provider.connect(received.append)
    call_id = provider.place_call(make_leader("L001"))
    assert received == []
    scheduler.advance(2)
    assert [r.call_id for r in received] == [call_id]


def test_demo_scripts_cycle() -> None:
    rows = [f"L{i:03d}" for i in range(1, len(DEMO_SCENARIOS) + 2)]
    scripts = demo_scripts(rows)
    assert scripts[rows[0]] == DEMO_SCENARIOS[0]
    assert scripts[rows[-1]] == DEMO_SCENARIOS[0]  # wraps around
