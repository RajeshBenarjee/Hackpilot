"""Domain enumerations. ``StrEnum`` so values serialise cleanly to the Sheet."""

from enum import StrEnum


class TravelMode(StrEnum):
    TRAIN = "train"
    BUS = "bus"


class TravelStatus(StrEnum):
    PENDING = "PENDING"
    CALLING = "CALLING"
    CONFIRMED = "CONFIRMED"
    NO_ANSWER = "NO_ANSWER"
    DELAYED = "DELAYED"
    ESCALATED = "ESCALATED"


class CallOutcome(StrEnum):
    """Provider-agnostic result of placing a call.

    Mapping a provider's own reason codes (e.g. Vapi ``endedReason``) onto these
    values is the job of the provider's adapter, not the domain.
    """

    ANSWERED = "ANSWERED"
    NO_ANSWER = "NO_ANSWER"
    BUSY = "BUSY"
    VOICEMAIL = "VOICEMAIL"
    FAILED = "FAILED"

    @property
    def is_unanswered(self) -> bool:
        """True when no human conversation took place."""
        return self is not CallOutcome.ANSWERED


class Action(StrEnum):
    """What the system should do after a call."""

    RETRY = "RETRY"
    ALERT = "ALERT"
    ESCALATE = "ESCALATE"
