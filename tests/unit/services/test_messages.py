import pytest

from hackpilot.arrival.domain import CallOutcome, CallResult, EscalationPolicy
from hackpilot.arrival.services import AlertComposer
from tests.fakes import make_leader

composer = AlertComposer()
policy = EscalationPolicy()


@pytest.mark.parametrize(
    ("result", "attempts", "expected"),
    [
        (CallResult("L001", CallOutcome.ANSWERED, reached=True), 1, "has reached Test Junction"),
        (CallResult("L001", CallOutcome.ANSWERED), 1, "on schedule for 20 Dec 09:30"),
        (CallResult("L001", CallOutcome.ANSWERED, delay_minutes=10, eta="09:40"), 1, "10 min late"),
        (CallResult("L001", CallOutcome.ANSWERED, delay_minutes=50), 1, "Delayed 50 min"),
        (CallResult("L001", CallOutcome.NO_ANSWER), 2, "after 2 calls"),
    ],
)
def test_coordinator_messages(result: CallResult, attempts: int, expected: str) -> None:
    leader = make_leader(attempts=attempts)
    text = composer.coordinator_alert(leader, result, policy.decide(result, attempts))
    assert expected in text and "Leader L001 (Group A)" in text


def test_details_and_organizer_message() -> None:
    result = CallResult(
        "L001", CallOutcome.ANSWERED, eta="10:00", notes="lost bag", problem_reported=True
    )
    decision = policy.decide(result, 1)
    text = composer.organizer_escalation(make_leader(), result, decision)
    for part in (
        "ESCALATION",
        "9000000001",
        "Leader reported a problem",
        "ETA: 10:00",
        "Notes: lost bag",
        "Coordinator: Coordinator One",
        "train to Test Junction",
    ):
        assert part in text
