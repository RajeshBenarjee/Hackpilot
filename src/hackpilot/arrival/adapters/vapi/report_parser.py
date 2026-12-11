"""Turn a Vapi ``end-of-call-report`` server message into a CallResult."""

import logging
from collections.abc import Callable, Mapping
from typing import Any

from hackpilot.arrival.domain import CallOutcome, CallResult

logger = logging.getLogger(__name__)

STRUCTURED_OUTPUT_NAME = "travel_status"

_NO_ANSWER = {"customer-did-not-answer", "call.forwarding.no-answer"}
_BUSY = {"customer-busy", "call.forwarding.operator-busy"}
_VOICEMAIL = {"voicemail"}
_FAILED_EXACT = {
    "twilio-failed-to-connect-call",
    "twilio-reported-customer-misdialed",
    "vonage-failed-to-connect-call",
    "vonage-rejected",
    "vonage-disconnected",
    "sip-outbound-unallocated-number",
    "assistant-not-found",
    "manually-canceled",
}
_FAILED_MARKERS = ("error", "failed", "never-connected", "call.start.")


class ReportParseError(ValueError):
    """The server message is not a usable end-of-call report."""


def classify_ended_reason(reason: str) -> CallOutcome | None:
    """Map Vapi ``endedReason`` to an unanswered outcome; ``None`` = a conversation happened."""
    if reason in _NO_ANSWER:
        return CallOutcome.NO_ANSWER
    if reason in _BUSY:
        return CallOutcome.BUSY
    if reason in _VOICEMAIL:
        return CallOutcome.VOICEMAIL
    if reason in _FAILED_EXACT or any(marker in reason for marker in _FAILED_MARKERS):
        return CallOutcome.FAILED
    return None


class VapiReportParser:
    """Parses end-of-call reports.

    ``row_lookup`` resolves a call id to a row when the payload carries none.
    Web calls (Telegram links) carry a server-issued ``attempt_id`` in
    ``variableValues``: it becomes the result's ``call_id`` and the row is
    resolved from it on the server only, because browser-supplied variables
    (including any ``row_id``) can be forged by anyone holding the public key.
    A call that ended normally but produced no travel details is reported as
    NO_ANSWER, so it is retried instead of being marked CONFIRMED.
    """

    def __init__(self, row_lookup: Callable[[str], str | None]) -> None:
        self._row_lookup = row_lookup

    def parse(self, payload: Mapping[str, Any]) -> CallResult:
        message = _dict(payload.get("message"))
        if message.get("type") != "end-of-call-report":
            raise ReportParseError(f"Not an end-of-call report: {message.get('type')!r}")
        call = _dict(message.get("call"))
        attempt_id = _attempt_id(message, call)
        if attempt_id is not None:
            call_id: str | None = attempt_id
            row = self._row_lookup(attempt_id)
            if row is None:
                raise ReportParseError(f"Unknown attempt {attempt_id!r}")
            row_id = row
        else:
            call_id = str(call.get("id") or "") or None
            row_id = self._row_id(message, call, call_id)
        reason = str(message.get("endedReason") or call.get("endedReason") or "")

        unanswered = classify_ended_reason(reason)
        if unanswered is not None:
            return CallResult(
                row_id=row_id, outcome=unanswered, call_id=call_id, notes=f"Call ended: {reason}"
            )

        data = _travel_data(message)
        if data is None:
            logger.warning(
                "Answered call has no travel details",
                extra={"row_id": row_id, "call_id": call_id, "ended_reason": reason},
            )
            return CallResult(
                row_id=row_id,
                outcome=CallOutcome.NO_ANSWER,
                call_id=call_id,
                notes=f"Call ended without travel details ({reason or 'unknown'})",
            )
        return CallResult(
            row_id=row_id,
            outcome=CallOutcome.ANSWERED,
            reached=_bool(data.get("reached")),
            eta=_text(data.get("eta")),
            delay_minutes=_minutes(data.get("delay_minutes")),
            notes=_text(data.get("notes")) or "",
            problem_reported=_bool(data.get("problem_reported")),
            call_id=call_id,
        )

    def _row_id(
        self, message: Mapping[str, Any], call: Mapping[str, Any], call_id: str | None
    ) -> str:
        artifact = _dict(message.get("artifact"))
        assistant = _dict(message.get("assistant")) or _dict(call.get("assistant"))
        overrides = _dict(call.get("assistantOverrides"))
        candidates = (
            _dict(call.get("metadata")).get("row_id"),
            _dict(assistant.get("metadata")).get("row_id"),
            _dict(overrides.get("metadata")).get("row_id"),
            _dict(artifact.get("variableValues")).get("row_id"),
            _dict(overrides.get("variableValues")).get("row_id"),
        )
        for candidate in candidates:
            if isinstance(candidate, str | int) and str(candidate).strip():
                return str(candidate).strip()
        if call_id and (row := self._row_lookup(call_id)):
            return row
        raise ReportParseError(f"Cannot tell which leader call {call_id!r} was for")


def _attempt_id(message: Mapping[str, Any], call: Mapping[str, Any]) -> str | None:
    for source in (
        _dict(_dict(message.get("artifact")).get("variableValues")),
        _dict(_dict(call.get("assistantOverrides")).get("variableValues")),
    ):
        value = source.get("attempt_id")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _travel_data(message: Mapping[str, Any]) -> dict[str, Any] | None:
    """Structured output named ``travel_status``; legacy analysis.structuredData as fallback."""
    outputs = _dict(_dict(message.get("artifact")).get("structuredOutputs"))
    for entry in outputs.values():
        entry = _dict(entry)
        if entry.get("name") == STRUCTURED_OUTPUT_NAME and isinstance(entry.get("result"), dict):
            return dict(entry["result"])
    legacy = _dict(_dict(message.get("analysis")).get("structuredData"))
    return legacy or None


def _dict(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _bool(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "y", "1"}
    return bool(value)


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _minutes(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return round(float(str(value).strip()))
    except ValueError:
        return None
