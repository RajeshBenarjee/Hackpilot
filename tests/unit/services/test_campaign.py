from collections.abc import Sequence

import pytest

from hackpilot.arrival.adapters.fake_call_provider import FakeCallProvider, ScriptedCall
from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.domain import CallOutcome, CallResult, EscalationPolicy, TravelStatus
from hackpilot.arrival.services import CallCampaignService, CallResultHandler
from tests.fakes import ManualScheduler, RecordingNotifier, make_leader

RETRY, TIMEOUT = 300.0, 900.0


class Rig:
    def __init__(self, scripts: dict[str, Sequence[ScriptedCall]], rows: Sequence[str] = ("L001",)):
        self.repo = InMemoryRepository([make_leader(r) for r in rows])
        self.notifier = RecordingNotifier()
        self.scheduler = ManualScheduler()
        self.provider = FakeCallProvider(scripts)  # results queue until pumped
        handler = CallResultHandler(self.repo, self.notifier, EscalationPolicy(max_attempts=2))
        self.campaign = CallCampaignService(
            self.repo, self.provider, handler, self.scheduler, RETRY, TIMEOUT
        )

    def pump(self) -> None:
        for result in self.provider.take_undelivered():
            self.campaign.handle_result(result)

    def status(self, row: str = "L001") -> TravelStatus:
        return self.repo.get(row).status


def test_start_calls_pending_only_and_marks_calling() -> None:
    rig = Rig({}, rows=("L001", "L002"))
    rig.repo.update(make_leader("L002", status=TravelStatus.CONFIRMED))
    report = rig.campaign.start()
    assert (report.started, report.failed, report.skipped) == (["L001"], [], [])
    assert rig.status() is TravelStatus.CALLING and rig.repo.get("L001").attempts == 1


def test_no_answer_retries_after_delay_then_escalates() -> None:
    rig = Rig({"L001": [ScriptedCall(CallOutcome.NO_ANSWER)]})
    rig.campaign.start()
    rig.pump()
    assert rig.status() is TravelStatus.NO_ANSWER
    assert RETRY in rig.scheduler.delays()
    rig.scheduler.advance(RETRY - 1)
    assert len(rig.provider.placed) == 1
    rig.scheduler.advance(1)
    assert len(rig.provider.placed) == 2 and rig.status() is TravelStatus.CALLING
    rig.pump()
    assert rig.status() is TravelStatus.ESCALATED and rig.repo.get("L001").attempts == 2
    assert len(rig.notifier.organizer) == 1
    rig.scheduler.advance(10 * TIMEOUT)  # watchdogs fire harmlessly, no more calls
    assert len(rig.provider.placed) == 2


def test_provider_failure_counts_as_failed_attempt_and_retries() -> None:
    rig = Rig({"L001": [ScriptedCall(fail_to_place=True), ScriptedCall(reached=True)]})
    report = rig.campaign.start()
    assert report.failed == ["L001"] and rig.status() is TravelStatus.NO_ANSWER
    rig.scheduler.advance(RETRY)
    rig.pump()
    assert rig.status() is TravelStatus.CONFIRMED


def test_lost_report_is_treated_as_failed_after_timeout() -> None:
    rig = Rig({"L001": [ScriptedCall(reached=True)]})
    rig.campaign.start()
    rig.provider.take_undelivered()  # the webhook never arrives
    rig.scheduler.advance(TIMEOUT)
    assert rig.status() is TravelStatus.NO_ANSWER
    assert "No end-of-call report" in rig.repo.get("L001").notes


def test_watchdog_does_nothing_when_report_arrived() -> None:
    rig = Rig({"L001": [ScriptedCall(reached=True)]})
    rig.campaign.start()
    rig.pump()
    rig.scheduler.advance(TIMEOUT)
    assert rig.status() is TravelStatus.CONFIRMED


def test_duplicate_and_superseded_reports_are_ignored() -> None:
    rig = Rig({"L001": [ScriptedCall(CallOutcome.NO_ANSWER), ScriptedCall(reached=True)]})
    rig.campaign.start()
    (first,) = rig.provider.take_undelivered()
    assert rig.campaign.handle_result(first) is not None
    assert rig.campaign.handle_result(first) is None  # duplicate
    rig.scheduler.advance(RETRY)  # second call now in progress
    assert rig.campaign.handle_result(first) is None  # stale report from call 1
    rig.pump()
    assert rig.status() is TravelStatus.CONFIRMED


def test_row_for_call_lookup() -> None:
    rig = Rig({})
    rig.campaign.start()
    (row, call_id) = rig.provider.placed[0]
    assert rig.campaign.row_for_call(call_id) == row
    assert rig.campaign.row_for_call("unknown") is None


def test_redial_skips_leader_no_longer_callable() -> None:
    rig = Rig({})
    rig.repo.update(make_leader("L001", status=TravelStatus.ESCALATED))
    assert rig.campaign.call_leader("L001") == "skipped"


def test_background_job_errors_are_contained(caplog: pytest.LogCaptureFixture) -> None:
    rig = Rig({"L001": [ScriptedCall(CallOutcome.NO_ANSWER)]})
    rig.campaign.start()
    rig.pump()
    rig.campaign._repository = _Broken()  # type: ignore[assignment]  # noqa: SLF001
    rig.scheduler.advance(TIMEOUT * 2)  # redial + watchdog both hit the broken repo
    assert "Redial failed" in caplog.text


class _Broken:
    def __getattr__(self, name: str) -> object:
        raise RuntimeError("repository exploded")


def test_result_without_call_id_is_accepted() -> None:
    rig = Rig({})
    rig.campaign.start()
    rig.provider.take_undelivered()
    d = rig.campaign.handle_result(CallResult("L001", CallOutcome.ANSWERED, reached=True))
    assert d is not None and rig.status() is TravelStatus.CONFIRMED
