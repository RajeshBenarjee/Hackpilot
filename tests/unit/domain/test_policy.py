import pytest

from hackpilot.arrival.domain import (
    Action,
    CallOutcome,
    CallResult,
    EscalationPolicy,
    InvalidPolicyError,
    TravelStatus,
)

UNANSWERED = [CallOutcome.NO_ANSWER, CallOutcome.BUSY, CallOutcome.VOICEMAIL, CallOutcome.FAILED]


def answered(**kwargs: object) -> CallResult:
    return CallResult(row_id="2", outcome=CallOutcome.ANSWERED, **kwargs)  # type: ignore[arg-type]


# --- The five required scenarios -------------------------------------------------


def test_answered_and_reached_alerts_confirmed(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(reached=True), attempts=1)
    assert (d.action, d.status) == (Action.ALERT, TravelStatus.CONFIRMED)


def test_answered_delayed_at_or_over_threshold_escalates(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(delay_minutes=45), attempts=1)
    assert (d.action, d.status) == (Action.ESCALATE, TravelStatus.ESCALATED)


def test_answered_with_problem_escalates(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(problem_reported=True, notes="missed train"), attempts=1)
    assert (d.action, d.status) == (Action.ESCALATE, TravelStatus.ESCALATED)


def test_no_answer_first_attempt_retries(policy: EscalationPolicy) -> None:
    d = policy.decide(CallResult(row_id="2", outcome=CallOutcome.NO_ANSWER), attempts=1)
    assert (d.action, d.status) == (Action.RETRY, TravelStatus.NO_ANSWER)


def test_no_answer_at_max_attempts_escalates(policy: EscalationPolicy) -> None:
    d = policy.decide(CallResult(row_id="2", outcome=CallOutcome.NO_ANSWER), attempts=2)
    assert (d.action, d.status) == (Action.ESCALATE, TravelStatus.ESCALATED)


# --- Boundaries and precedence ---------------------------------------------------


def test_delay_exactly_threshold_escalates(policy: EscalationPolicy) -> None:
    assert policy.decide(answered(delay_minutes=30), attempts=1).action is Action.ESCALATE


def test_delay_just_under_threshold_alerts_delayed(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(delay_minutes=29), attempts=1)
    assert (d.action, d.status) == (Action.ALERT, TravelStatus.DELAYED)


def test_attempts_above_max_still_escalates(policy: EscalationPolicy) -> None:
    d = policy.decide(CallResult(row_id="2", outcome=CallOutcome.NO_ANSWER), attempts=3)
    assert d.action is Action.ESCALATE


def test_problem_takes_precedence_over_reached(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(reached=True, problem_reported=True), attempts=1)
    assert d.action is Action.ESCALATE


def test_none_delay_is_on_time(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(reached=False, delay_minutes=None), attempts=1)
    assert (d.action, d.status) == (Action.ALERT, TravelStatus.CONFIRMED)
    assert d.reason == "On schedule"


def test_negative_delay_treated_as_on_time(policy: EscalationPolicy) -> None:
    assert policy.decide(answered(delay_minutes=-10), attempts=1).status is TravelStatus.CONFIRMED


def test_answered_on_second_attempt_is_not_escalated(policy: EscalationPolicy) -> None:
    d = policy.decide(answered(reached=True), attempts=2)
    assert d.status is TravelStatus.CONFIRMED


@pytest.mark.parametrize("outcome", UNANSWERED)
def test_all_unanswered_outcomes_retry_then_escalate(
    policy: EscalationPolicy, outcome: CallOutcome
) -> None:
    result = CallResult(row_id="2", outcome=outcome)
    assert policy.decide(result, attempts=1).action is Action.RETRY
    assert policy.decide(result, attempts=2).action is Action.ESCALATE


def test_custom_policy_values() -> None:
    p = EscalationPolicy(max_attempts=3, delay_threshold_min=10)
    assert (p.max_attempts, p.delay_threshold_min) == (3, 10)
    no_answer = CallResult(row_id="2", outcome=CallOutcome.NO_ANSWER)
    assert p.decide(no_answer, attempts=2).action is Action.RETRY
    assert p.decide(answered(delay_minutes=10), attempts=1).action is Action.ESCALATE


# --- Validation ------------------------------------------------------------------


@pytest.mark.parametrize(("max_attempts", "threshold"), [(0, 30), (-1, 30), (2, 0), (2, -5)])
def test_invalid_policy_arguments_raise(max_attempts: int, threshold: int) -> None:
    with pytest.raises(InvalidPolicyError):
        EscalationPolicy(max_attempts=max_attempts, delay_threshold_min=threshold)


def test_zero_attempts_is_rejected(policy: EscalationPolicy) -> None:
    with pytest.raises(InvalidPolicyError):
        policy.decide(answered(), attempts=0)
