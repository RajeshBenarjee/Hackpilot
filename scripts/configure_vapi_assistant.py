"""Configure the saved Vapi assistant for this project (field names: docs.vapi.ai, 2026-12-11).

    uv run python scripts/configure_vapi_assistant.py            # dry run: show what would change
    uv run python scripts/configure_vapi_assistant.py --apply    # create/update via the API

What it does:
1. Finds or creates the structured output ``travel_status`` (POST /structured-output),
   which extracts reached / eta / delay_minutes / notes / problem_reported.
2. PATCHes the assistant (PATCH /assistant/{id}):
   - server.url = PUBLIC_BASE_URL + /vapi/webhook, with the X-Vapi-Secret header
     (set on the saved assistant: Vapi withholds credentials for per-call URLs)
   - serverMessages includes end-of-call-report
   - artifactPlan.structuredOutputIds includes travel_status
   - firstMessage and the system prompt (keeps your chosen model/provider)

Never prints secret values. Re-run it whenever the tunnel URL changes.
"""

import argparse
import json
import sys
from typing import Any

import httpx

from hackpilot.arrival.adapters.vapi.report_parser import STRUCTURED_OUTPUT_NAME
from hackpilot.arrival.config import ArrivalSettings, load_settings

VAPI_API = "https://api.vapi.ai"
WEBHOOK_PATH = "/vapi/webhook"

TRAVEL_STATUS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reached": {
            "type": "boolean",
            "description": "True only if the leader confirmed they have ALREADY reached"
            " the station.",
        },
        "eta": {
            "type": "string",
            "description": "Expected arrival time at the station as HH:MM (24h, IST), if given.",
        },
        "delay_minutes": {
            "type": "number",
            "description": "Minutes later than the scheduled arrival; 0 if on time or reached.",
        },
        "problem_reported": {
            "type": "boolean",
            "description": "True if the leader reported any problem: missed train/bus, "
            "illness, lost member or luggage, cancellation, safety issue, or needs help.",
        },
        "notes": {
            "type": "string",
            "description": "One short English sentence summarising the leader's situation.",
        },
    },
    "required": ["reached", "problem_reported"],
}

FIRST_MESSAGE = (
    "Hello {{leader_name}}, this is the event travel desk. I'm calling to check on "
    "{{group_name}}'s journey to {{station}}. Is this a good moment?"
)

SYSTEM_PROMPT = """You are a polite, efficient travel-desk assistant for an event.
You are calling {{leader_name}}, team leader of {{group_name}}, who is travelling by
{{travel_mode}} to {{station}}, scheduled to arrive at {{expected_arrival}} (IST).
Pickup coordinator: {{coordinator}}.

Goals, in order. Ask one short question at a time:
1. Have they already reached {{station}}?
2. If not: what is their expected arrival time, and roughly how many minutes late
   compared to {{expected_arrival}}?
3. Is everything fine, or is there any problem (missed train/bus, someone unwell,
   a missing member or luggage, cancellation, anything they need help with)?
4. Repeat back what you understood in one sentence, tell them the coordinator will be
   informed, thank them, and end the call.

Rules: speak in the language the leader uses (English or Hindi). Keep every reply
under two sentences. Never invent details. If they are busy, ask only questions 1
and 3, then end the call. If you reach voicemail, end the call without a message."""


def _headers(settings: ArrivalSettings) -> dict[str, str]:
    assert settings.vapi_api_key is not None
    return {"Authorization": f"Bearer {settings.vapi_api_key.get_secret_value()}"}


def _check(response: httpx.Response, action: str) -> Any:
    if response.status_code >= 400:
        raise SystemExit(f"{action} failed: HTTP {response.status_code}: {response.text[:400]}")
    return response.json()


def find_structured_output(client: httpx.Client, settings: ArrivalSettings) -> str | None:
    data = _check(
        client.get(f"{VAPI_API}/structured-output", headers=_headers(settings)),
        "List structured outputs",
    )
    items = data.get("results", data) if isinstance(data, dict) else data
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("name") == STRUCTURED_OUTPUT_NAME:
            return str(item["id"])
    return None


def assistant_patch(
    settings: ArrivalSettings, assistant: dict[str, Any], output_id: str
) -> dict[str, Any]:
    assert settings.vapi_webhook_secret is not None
    server_messages = list(assistant.get("serverMessages") or [])
    if "end-of-call-report" not in server_messages:
        server_messages.append("end-of-call-report")

    artifact_plan = dict(assistant.get("artifactPlan") or {})
    ids = list(artifact_plan.get("structuredOutputIds") or [])
    if output_id not in ids:
        ids.append(output_id)
    artifact_plan["structuredOutputIds"] = ids

    model = dict(assistant.get("model") or {})
    if not model.get("provider") or not model.get("model"):
        raise SystemExit("The assistant has no model yet: pick one in the Vapi dashboard first.")
    model["messages"] = [{"role": "system", "content": SYSTEM_PROMPT}]

    return {
        "firstMessage": FIRST_MESSAGE,
        "model": model,
        "serverMessages": server_messages,
        "artifactPlan": artifact_plan,
        "server": {
            "url": settings.public_base_url.rstrip("/") + WEBHOOK_PATH,
            "timeoutSeconds": 20,
            "headers": {"X-Vapi-Secret": settings.vapi_webhook_secret.get_secret_value()},
        },
    }


def _masked(body: dict[str, Any]) -> str:
    shown = json.loads(json.dumps(body))
    if "headers" in shown.get("server", {}):
        shown["server"]["headers"] = {k: "***" for k in shown["server"]["headers"]}
    return json.dumps(shown, indent=2, ensure_ascii=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="send the changes to Vapi")
    args = parser.parse_args()

    settings = load_settings()
    missing = [
        name
        for name, ok in (
            ("VAPI_API_KEY", settings.vapi_api_key is not None),
            ("VAPI_ASSISTANT_ID", bool(settings.vapi_assistant_id)),
            ("VAPI_WEBHOOK_SECRET", settings.vapi_webhook_secret is not None),
            (
                "PUBLIC_BASE_URL (your real tunnel URL)",
                settings.public_base_url.startswith("https://")
                and "example." not in settings.public_base_url,
            ),
        )
        if not ok
    ]
    if missing:
        print(f"Set these in .env first: {missing}")
        return 1

    with httpx.Client(timeout=20) as client:
        assistant = _check(
            client.get(
                f"{VAPI_API}/assistant/{settings.vapi_assistant_id}", headers=_headers(settings)
            ),
            "Get assistant",
        )
        output_id = find_structured_output(client, settings)
        if output_id is None:
            new_output = {
                "name": STRUCTURED_OUTPUT_NAME,
                "type": "ai",
                "description": "Travel status of an event team leader, from the call.",
                "schema": TRAVEL_STATUS_SCHEMA,
            }
            if not args.apply:
                print("Would create structured output:\n" + json.dumps(new_output, indent=2))
                output_id = "<new-structured-output-id>"
            else:
                created = _check(
                    client.post(
                        f"{VAPI_API}/structured-output", json=new_output, headers=_headers(settings)
                    ),
                    "Create structured output",
                )
                output_id = str(created["id"])
                print(f"Created structured output {STRUCTURED_OUTPUT_NAME}: {output_id}")
        else:
            print(f"Using existing structured output {STRUCTURED_OUTPUT_NAME}: {output_id}")

        body = assistant_patch(settings, assistant, output_id)
        if not args.apply:
            print("Would PATCH the assistant with:\n" + _masked(body))
            print("\nDry run only. Re-run with --apply to make these changes.")
            return 0
        _check(
            client.patch(
                f"{VAPI_API}/assistant/{settings.vapi_assistant_id}",
                json=body,
                headers=_headers(settings),
            ),
            "Update assistant",
        )
        print(f"Assistant updated. Webhook: {body['server']['url']}")
        saved = _check(
            client.get(
                f"{VAPI_API}/assistant/{settings.vapi_assistant_id}", headers=_headers(settings)
            ),
            "Read back assistant",
        )
    return report_readback(saved, body, output_id)


def report_readback(saved: dict[str, Any], sent: dict[str, Any], output_id: str) -> int:
    """Print which settings Vapi actually kept (names only, never secret values)."""
    server = saved.get("server") or {}
    checks = {
        "server.url": server.get("url") == sent["server"]["url"],
        "server.headers has X-Vapi-Secret": "X-Vapi-Secret" in (server.get("headers") or {}),
        "serverMessages has end-of-call-report": "end-of-call-report"
        in (saved.get("serverMessages") or []),
        "artifactPlan.structuredOutputIds has travel_status": output_id
        in ((saved.get("artifactPlan") or {}).get("structuredOutputIds") or []),
        "firstMessage": saved.get("firstMessage") == sent["firstMessage"],
    }
    for name, ok in checks.items():
        print(f"  {'OK  ' if ok else 'MISS'} {name}")
    header_key = "server.headers has X-Vapi-Secret"
    if not checks[header_key]:
        print(
            "  Vapi did not echo server.headers (it may hide them). If the first webhook "
            "gets 401 in the server log, create a Custom Credential in the dashboard "
            "(header X-Vapi-Secret, or Bearer) with your VAPI_WEBHOOK_SECRET and attach it to "
            "the assistant's Server URL."
        )
    return 0 if all(ok for name, ok in checks.items() if name != header_key) else 1


if __name__ == "__main__":
    sys.exit(main())
