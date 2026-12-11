import json

import httpx
import pytest
from pydantic import SecretStr

from hackpilot.arrival.adapters.vapi.call_provider import VapiCallProvider
from hackpilot.arrival.ports import CallProviderError
from tests.fakes import make_leader

KEY = "vapi-private-key-123456"


def provider(handler: httpx.MockTransport) -> VapiCallProvider:
    return VapiCallProvider(SecretStr(KEY), "asst-1", "phone-1", httpx.Client(transport=handler))


def test_creates_call_with_current_vapi_fields() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"id": "call-abc", "status": "queued"})

    call_id = provider(httpx.MockTransport(handle)).place_call(
        make_leader("L007", phone="9000000007")
    )
    assert call_id == "call-abc"
    (request,) = seen
    assert str(request.url) == "https://api.vapi.ai/call"
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    body = json.loads(request.content)
    assert body["assistantId"] == "asst-1" and body["phoneNumberId"] == "phone-1"
    assert body["customer"] == {"number": "+919000000007", "name": "Leader L007"}
    overrides = body["assistantOverrides"]
    assert overrides["metadata"] == {"row_id": "L007"}
    assert overrides["variableValues"]["row_id"] == "L007"
    assert overrides["variableValues"]["expected_arrival"] == "2026-12-20 09:30"
    assert "metadata" not in body  # not a documented CreateCallDTO field


@pytest.mark.parametrize(
    ("response", "match"),
    [
        (httpx.Response(400, json={"message": ["customer.number must be E.164"]}), "400"),
        (httpx.Response(402, text="Payment required"), "Payment required"),
        (httpx.Response(201, json={"status": "queued"}), "no call id"),
        (httpx.Response(201, text="not json"), "no call id"),
    ],
)
def test_errors_become_call_provider_errors(response: httpx.Response, match: str) -> None:
    with pytest.raises(CallProviderError, match=match) as info:
        provider(httpx.MockTransport(lambda r: response)).place_call(make_leader())
    assert KEY not in str(info.value)


def test_network_error() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout")

    with pytest.raises(CallProviderError, match="ConnectTimeout"):
        provider(httpx.MockTransport(boom)).place_call(make_leader())


def test_bad_phone_is_rejected_before_calling() -> None:
    with pytest.raises(CallProviderError):
        provider(httpx.MockTransport(lambda r: httpx.Response(500))).place_call(
            make_leader(phone="12345")
        )


@pytest.mark.parametrize(("key", "asst", "phone"), [("", "a", "p"), (KEY, "", "p"), (KEY, "a", "")])
def test_missing_configuration(key: str, asst: str, phone: str) -> None:
    with pytest.raises(CallProviderError):
        VapiCallProvider(SecretStr(key), asst, phone, httpx.Client())
