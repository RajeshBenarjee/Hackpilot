"""Vapi server-message payloads shaped like docs.vapi.ai examples (checked 2026-12-11)."""

from typing import Any


def end_of_call_report(
    *,
    ended_reason: str = "assistant-ended-call",
    row_id: str | None = "L001",
    call_id: str = "call-123",
    result: dict[str, Any] | None = None,
    legacy_structured_data: dict[str, Any] | None = None,
    row_in: str = "variables",
) -> dict[str, Any]:
    artifact: dict[str, Any] = {"transcript": "AI: Hello\nUser: Hi", "messages": []}
    call: dict[str, Any] = {"id": call_id, "type": "outboundPhoneCall", "status": "ended"}
    assistant: dict[str, Any] = {"name": "Travel agent"}
    if row_id is not None:
        if row_in == "variables":
            artifact["variableValues"] = {"row_id": row_id, "leader_name": "X"}
        elif row_in == "assistant_metadata":
            assistant["metadata"] = {"row_id": row_id}
        elif row_in == "call_metadata":
            call["metadata"] = {"row_id": row_id}
    if result is not None:
        artifact["structuredOutputs"] = {
            "so-other": {"name": "something_else", "result": {"reached": False}},
            "so-1": {"name": "travel_status", "result": result},
        }
    message: dict[str, Any] = {
        "type": "end-of-call-report",
        "timestamp": 1795127474240,
        "endedReason": ended_reason,
        "artifact": artifact,
        "analysis": {"structuredData": legacy_structured_data} if legacy_structured_data else {},
        "call": call,
        "assistant": assistant,
        "customer": {"number": "+919000000001"},
    }
    return {"message": message}
