import json

import httpx
import pytest
from pydantic import SecretStr

from hackpilot.core.llm import FakeLLM, NimLLM
from hackpilot.core.phone import normalize_phone
from hackpilot.core.ports import LLMError
from hackpilot.core.privacy import mask_email, mask_phone

KEY = "nvapi-secret-key-123456"


@pytest.mark.parametrize(
    ("raw", "masked"),
    [("+919876543210", "+91******3210"), ("9876543210", "******3210"), ("123", "***")],
)
def test_mask_phone(raw: str, masked: str) -> None:
    assert mask_phone(raw) == masked


@pytest.mark.parametrize(
    ("raw", "masked"),
    [("asha.rao@example.com", "a***@example.com"), ("@x.org", "***@x.org"), ("nope", "****")],
)
def test_mask_email(raw: str, masked: str) -> None:
    assert mask_email(raw) == masked


@pytest.mark.parametrize(
    ("raw", "e164"),
    [
        ("98765 43210", "+919876543210"),
        ("+91-98765-43210", "+919876543210"),
        ("09876543210", "+919876543210"),
        ("0091 9876543210", "+919876543210"),
        ("919876543210", "+919876543210"),
        ("+1 650 253 0000", "+16502530000"),
        # formats arrival used to accept with its own regex (now removed)
        (" 90000 00001 ", "+919000000001"),
        ("090000-00001", "+919000000001"),
        ("(+91) 90000.00001", "+919000000001"),
        ("12345", None),
        ("+0123456789", None),
        ("+91abc", None),
        ("not a phone", None),
        ("", None),
    ],
)
def test_normalize_phone(raw: str, e164: str | None) -> None:
    assert normalize_phone(raw) == e164


def test_fake_llm_is_deterministic_and_supports_canned_replies() -> None:
    llm = FakeLLM({"timeline": "1. Teaser"})
    assert llm.complete("make a timeline") == "1. Teaser"
    first = llm.complete("hello", system="be brief")
    assert first == llm.complete("hello", system="be brief")
    assert first != llm.complete("hello")
    assert first.startswith("[fake-llm ") and first.endswith("hello")
    assert len(llm.prompts) == 4


def nim(handler: httpx.MockTransport) -> NimLLM:
    return NimLLM(
        SecretStr(KEY), "model-x", httpx.Client(transport=handler), base_url="https://nim.test/v1/"
    )


def test_nim_sends_chat_completion_and_returns_content() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    assert nim(httpx.MockTransport(handle)).complete("q", system="s", max_tokens=9) == "hi"
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://nim.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    assert body["model"] == "model-x" and body["max_tokens"] == 9
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text=KEY),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
    ],
)
def test_nim_errors_never_include_the_key(response: httpx.Response) -> None:
    with pytest.raises(LLMError) as info:
        nim(httpx.MockTransport(lambda _: response)).complete("q")
    assert KEY not in str(info.value)


def test_nim_network_error() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(LLMError, match="ConnectError"):
        nim(httpx.MockTransport(fail)).complete("q")
