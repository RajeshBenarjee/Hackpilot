import pytest

from hackpilot.arrival.adapters.vapi.report_parser import (
    ReportParseError,
    VapiReportParser,
    classify_ended_reason,
)
from hackpilot.arrival.domain import CallOutcome
from tests.vapi_payloads import end_of_call_report

parser = VapiReportParser(row_lookup={"call-known": "L009"}.get)
DATA = {
    "reached": False,
    "eta": "10:20",
    "delay_minutes": 35.4,
    "notes": "late train",
    "problem_reported": False,
}


@pytest.mark.parametrize(
    ("reason", "outcome"),
    [
        ("customer-did-not-answer", CallOutcome.NO_ANSWER),
        ("call.forwarding.no-answer", CallOutcome.NO_ANSWER),
        ("customer-busy", CallOutcome.BUSY),
        ("voicemail", CallOutcome.VOICEMAIL),
        ("twilio-failed-to-connect-call", CallOutcome.FAILED),
        ("call.in-progress.error-vapifault-transport-never-connected", CallOutcome.FAILED),
        ("call.start.error-subscription-insufficient-credits", CallOutcome.FAILED),
        ("openai-llm-failed", CallOutcome.FAILED),
        ("sip-outbound-unallocated-number", CallOutcome.FAILED),
        ("customer-ended-call", None),
        ("assistant-ended-call", None),
        ("silence-timed-out", None),
        ("call.in-progress.twilio-completed-call", None),
    ],
)
def test_classify_ended_reason(reason: str, outcome: CallOutcome | None) -> None:
    assert classify_ended_reason(reason) == outcome


def test_answered_with_structured_output() -> None:
    r = parser.parse(end_of_call_report(result=DATA))
    assert r.outcome is CallOutcome.ANSWERED
    assert (r.row_id, r.call_id, r.eta, r.delay_minutes, r.notes) == (
        "L001",
        "call-123",
        "10:20",
        35,
        "late train",
    )
    assert not r.reached and not r.problem_reported


def test_legacy_structured_data_fallback_and_string_values() -> None:
    r = parser.parse(
        end_of_call_report(
            legacy_structured_data={
                "reached": "yes",
                "problem_reported": "true",
                "delay_minutes": "not sure",
            }
        )
    )
    assert r.reached and r.problem_reported and r.delay_minutes is None


@pytest.mark.parametrize("reason", ["customer-busy", "voicemail", "customer-did-not-answer"])
def test_unanswered_reason_wins_over_extracted_data(reason: str) -> None:
    r = parser.parse(end_of_call_report(ended_reason=reason, result={"reached": True}))
    assert r.outcome.is_unanswered and not r.reached and reason in r.notes


def test_answered_without_details_is_retried_as_no_answer() -> None:
    r = parser.parse(end_of_call_report(ended_reason="customer-ended-call", result=None))
    assert r.outcome is CallOutcome.NO_ANSWER and "without travel details" in r.notes


def test_null_structured_output_result_means_no_details() -> None:
    payload = end_of_call_report()
    payload["message"]["artifact"]["structuredOutputs"] = {
        "so-1": {"name": "travel_status", "result": None}
    }
    assert parser.parse(payload).outcome is CallOutcome.NO_ANSWER


@pytest.mark.parametrize("where", ["variables", "assistant_metadata", "call_metadata"])
def test_row_id_found_in_every_location(where: str) -> None:
    assert parser.parse(end_of_call_report(row_in=where, result=DATA)).row_id == "L001"


def test_row_id_falls_back_to_call_id_lookup() -> None:
    payload = end_of_call_report(row_id=None, call_id="call-known", result=DATA)
    assert parser.parse(payload).row_id == "L009"


def test_unknown_call_raises() -> None:
    with pytest.raises(ReportParseError, match="call-x"):
        parser.parse(end_of_call_report(row_id=None, call_id="call-x"))


@pytest.mark.parametrize("payload", [{}, {"message": "x"}, {"message": {"type": "status-update"}}])
def test_non_reports_raise(payload: dict[str, object]) -> None:
    with pytest.raises(ReportParseError):
        parser.parse(payload)
