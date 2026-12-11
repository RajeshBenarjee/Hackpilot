from dataclasses import FrozenInstanceError, replace
from datetime import datetime

import pytest

from hackpilot.arrival.domain import (
    CallOutcome,
    CallResult,
    InvalidEntityError,
    TeamLeader,
    TravelStatus,
)


def test_defaults(leader: TeamLeader) -> None:
    assert leader.status is TravelStatus.PENDING
    assert leader.reached is False
    assert leader.attempts == 0


def test_is_immutable(leader: TeamLeader) -> None:
    with pytest.raises(FrozenInstanceError):
        leader.status = TravelStatus.CONFIRMED  # type: ignore[misc]


def test_start_call_counts_attempt_and_sets_calling(leader: TeamLeader) -> None:
    calling = leader.start_call()
    assert calling.status is TravelStatus.CALLING
    assert calling.attempts == 1
    assert leader.attempts == 0  # original untouched


@pytest.mark.parametrize("field", ["row_id", "name", "phone"])
def test_blank_required_fields_rejected(leader: TeamLeader, field: str) -> None:
    with pytest.raises(InvalidEntityError):
        replace(leader, **{field: "  "})  # type: ignore[arg-type]


def test_negative_attempts_rejected(leader: TeamLeader) -> None:
    with pytest.raises(InvalidEntityError):
        replace(leader, attempts=-1)


def test_naive_datetime_rejected(leader: TeamLeader) -> None:
    with pytest.raises(InvalidEntityError):
        replace(leader, expected_arrival=datetime(2026, 12, 20, 9, 30))  # noqa: DTZ001


def test_status_serialises_as_plain_string() -> None:
    assert str(TravelStatus.NO_ANSWER) == "NO_ANSWER"


def test_call_outcome_is_unanswered() -> None:
    assert not CallOutcome.ANSWERED.is_unanswered
    assert all(o.is_unanswered for o in CallOutcome if o is not CallOutcome.ANSWERED)


def test_call_result_requires_row_id() -> None:
    with pytest.raises(InvalidEntityError):
        CallResult(row_id="", outcome=CallOutcome.ANSWERED)


def test_effective_delay() -> None:
    assert CallResult(row_id="1", outcome=CallOutcome.ANSWERED).effective_delay == 0
    assert (
        CallResult(row_id="1", outcome=CallOutcome.ANSWERED, delay_minutes=-5).effective_delay == 0
    )
    assert (
        CallResult(row_id="1", outcome=CallOutcome.ANSWERED, delay_minutes=12).effective_delay == 12
    )
