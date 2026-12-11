from dataclasses import replace

import pytest

from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.domain import (
    Action,
    CallOutcome,
    CallResult,
    EscalationPolicy,
    TravelStatus,
)
from hackpilot.arrival.services import CallResultHandler
from tests.fakes import RecordingNotifier, make_leader


@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository([make_leader("L001").start_call(), make_leader("L002")])


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def handler(repo: InMemoryRepository, notifier: RecordingNotifier) -> CallResultHandler:
    return CallResultHandler(repo, notifier, EscalationPolicy(max_attempts=2))


def test_reached_confirms_and_alerts_coordinator(
    handler: CallResultHandler, repo: InMemoryRepository, notifier: RecordingNotifier
) -> None:
    d = handler.handle(CallResult("L001", CallOutcome.ANSWERED, reached=True, notes="at exit 1"))
    assert d is not None and d.action is Action.ALERT
    leader = repo.get("L001")
    assert (leader.status, leader.reached, leader.notes) == (
        TravelStatus.CONFIRMED,
        True,
        "at exit 1",
    )
    assert notifier.coordinator[0][0] == "Coordinator One"
    assert "has reached" in notifier.coordinator[0][1]
    assert notifier.organizer == []


def test_big_delay_escalates_to_both(
    handler: CallResultHandler, repo: InMemoryRepository, notifier: RecordingNotifier
) -> None:
    handler.handle(CallResult("L001", CallOutcome.ANSWERED, eta="12:10", delay_minutes=45))
    leader = repo.get("L001")
    assert (leader.status, leader.delay_minutes, leader.eta) == (
        TravelStatus.ESCALATED,
        45,
        "12:10",
    )
    assert "ESCALATION" in notifier.organizer[0] and "9000000001"[-2:] in notifier.organizer[0]
    assert "organizer has been alerted" in notifier.coordinator[0][1]


def test_no_answer_first_attempt_records_without_alerts(
    handler: CallResultHandler, repo: InMemoryRepository, notifier: RecordingNotifier
) -> None:
    d = handler.handle(CallResult("L001", CallOutcome.NO_ANSWER))
    assert d is not None and d.action is Action.RETRY
    leader = repo.get("L001")
    assert leader.status is TravelStatus.NO_ANSWER and "attempt 1/2" in leader.notes
    assert notifier.coordinator == [] and notifier.organizer == []


def test_unanswered_does_not_erase_earlier_details(
    repo: InMemoryRepository, notifier: RecordingNotifier
) -> None:
    repo.update(replace(repo.get("L001"), eta="10:00", delay_minutes=5, attempts=2))
    CallResultHandler(repo, notifier, EscalationPolicy()).handle(
        CallResult("L001", CallOutcome.BUSY)
    )
    leader = repo.get("L001")
    assert leader.status is TravelStatus.ESCALATED
    assert (leader.eta, leader.delay_minutes) == ("10:00", 5)
    assert "Could not reach" in notifier.coordinator[0][1]


def test_result_for_leader_not_being_called_is_ignored(
    handler: CallResultHandler, repo: InMemoryRepository, notifier: RecordingNotifier
) -> None:
    assert handler.handle(CallResult("L002", CallOutcome.ANSWERED, reached=True)) is None
    assert repo.get("L002").status is TravelStatus.PENDING
    assert notifier.coordinator == []


def test_notifier_failure_keeps_status_update(
    handler: CallResultHandler, repo: InMemoryRepository, notifier: RecordingNotifier
) -> None:
    notifier.fail = True
    d = handler.handle(CallResult("L001", CallOutcome.ANSWERED, problem_reported=True))
    assert d is not None and repo.get("L001").status is TravelStatus.ESCALATED
