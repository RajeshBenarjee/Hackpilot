"""Escalation rules: decide what to do after a call. Pure, deterministic."""

from dataclasses import dataclass

from hackpilot.arrival.domain.entities import CallResult
from hackpilot.arrival.domain.enums import Action, TravelStatus
from hackpilot.arrival.domain.exceptions import InvalidPolicyError


@dataclass(frozen=True, slots=True)
class Decision:
    action: Action
    status: TravelStatus
    reason: str


class EscalationPolicy:
    """Decides RETRY / ALERT / ESCALATE for a finished call.

    Rules, first match wins:

    1. Unanswered and ``attempts < max_attempts``   -> RETRY,    NO_ANSWER
    2. Unanswered and ``attempts >= max_attempts``  -> ESCALATE, ESCALATED
    3. Answered and a problem was reported          -> ESCALATE, ESCALATED
    4. Answered and delay >= ``delay_threshold_min``-> ESCALATE, ESCALATED
    5. Answered and 0 < delay < threshold           -> ALERT,    DELAYED
    6. Answered otherwise (reached / on time)       -> ALERT,    CONFIRMED
    """

    def __init__(self, max_attempts: int = 2, delay_threshold_min: int = 30) -> None:
        if max_attempts < 1:
            raise InvalidPolicyError("max_attempts must be >= 1")
        if delay_threshold_min < 1:
            raise InvalidPolicyError("delay_threshold_min must be >= 1")
        self._max_attempts = max_attempts
        self._delay_threshold_min = delay_threshold_min

    @property
    def max_attempts(self) -> int:
        return self._max_attempts

    @property
    def delay_threshold_min(self) -> int:
        return self._delay_threshold_min

    def decide(self, result: CallResult, attempts: int) -> Decision:
        """Decide the next step.

        ``attempts`` is the number of calls made to this leader *including*
        the call that produced ``result``.
        """
        if attempts < 1:
            raise InvalidPolicyError("attempts must count the current call (>= 1)")

        if result.outcome.is_unanswered:
            if attempts < self._max_attempts:
                return Decision(
                    Action.RETRY,
                    TravelStatus.NO_ANSWER,
                    f"{result.outcome.value} on attempt {attempts}/{self._max_attempts}",
                )
            return Decision(
                Action.ESCALATE,
                TravelStatus.ESCALATED,
                f"{result.outcome.value} after {attempts} attempts",
            )

        if result.problem_reported:
            return Decision(Action.ESCALATE, TravelStatus.ESCALATED, "Leader reported a problem")

        delay = result.effective_delay
        if delay >= self._delay_threshold_min:
            return Decision(
                Action.ESCALATE,
                TravelStatus.ESCALATED,
                f"Delayed {delay} min (threshold {self._delay_threshold_min})",
            )
        if delay > 0:
            return Decision(Action.ALERT, TravelStatus.DELAYED, f"Delayed {delay} min")

        reason = "Reached station" if result.reached else "On schedule"
        return Decision(Action.ALERT, TravelStatus.CONFIRMED, reason)
