import json
import logging

import httpx
import pytest
from pydantic import SecretStr

from travel_agent.adapters.telegram.bot_api import (
    MAX_MESSAGE_LENGTH,
    TelegramApiError,
    TelegramBotApi,
)
from travel_agent.adapters.telegram_notifier import TelegramNotifier
from travel_agent.ports import NotifierError

TOKEN = "123456:SUPER-SECRET-TOKEN"


def recorder(
    reply: httpx.Response | None = None,
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply or httpx.Response(200, json={"ok": True, "result": {}})

    return httpx.MockTransport(handle), seen


def bot(transport: httpx.MockTransport) -> TelegramBotApi:
    return TelegramBotApi(SecretStr(TOKEN), httpx.Client(transport=transport))


def notifier(transport: httpx.MockTransport) -> TelegramNotifier:
    return TelegramNotifier(bot(transport), "999", {"Coordinator One": "111"})


# --- bot client -------------------------------------------------------------------


def test_send_message_posts_plain_text() -> None:
    transport, seen = recorder()
    bot(transport).send_message("111", "hello")
    (request,) = seen
    assert request.url.path == f"/bot{TOKEN}/sendMessage"
    assert json.loads(request.content) == {"chat_id": "111", "text": "hello"}


def test_send_message_with_markup() -> None:
    transport, seen = recorder()
    bot(transport).send_message("1", "x", reply_markup={"remove_keyboard": True})
    assert json.loads(seen[0].content)["reply_markup"] == {"remove_keyboard": True}


def test_long_messages_are_truncated() -> None:
    transport, seen = recorder()
    bot(transport).send_message("1", "x" * 5000)
    assert len(json.loads(seen[0].content)["text"]) == MAX_MESSAGE_LENGTH


def test_get_updates() -> None:
    reply = httpx.Response(200, json={"ok": True, "result": [{"update_id": 5}, "junk"]})
    transport, seen = recorder(reply)
    assert bot(transport).get_updates(offset=4, timeout_seconds=30) == [{"update_id": 5}]
    body = json.loads(seen[0].content)
    assert body == {"timeout": 30, "allowed_updates": ["message"], "offset": 4}


def test_api_error_never_leaks_token() -> None:
    transport, _ = recorder(
        httpx.Response(403, json={"ok": False, "description": "Forbidden: bot blocked"})
    )
    with pytest.raises(TelegramApiError) as info:
        bot(transport).send_message("1", "hi")
    assert "403" in str(info.value) and "bot blocked" in str(info.value)
    assert TOKEN not in str(info.value)


@pytest.mark.parametrize(
    ("reply", "match"),
    [
        (httpx.Response(502, text="Bad gateway"), "502: no description"),
        (httpx.Response(500, json=["x"]), "500: no description"),
        (httpx.Response(200, text="not json"), "invalid response"),
    ],
)
def test_bad_responses(reply: httpx.Response, match: str) -> None:
    transport, _ = recorder(reply)
    with pytest.raises(TelegramApiError, match=match):
        bot(transport).send_message("1", "hi")


def test_network_error_never_leaks_token() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"failed to reach {request.url}")

    with pytest.raises(TelegramApiError) as info:
        bot(httpx.MockTransport(boom)).send_message("1", "hi")
    assert TOKEN not in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_missing_token_rejected() -> None:
    with pytest.raises(TelegramApiError):
        TelegramBotApi(SecretStr(""), httpx.Client())


# --- notifier ---------------------------------------------------------------------


def test_unknown_coordinator_falls_back_to_organizer(caplog: pytest.LogCaptureFixture) -> None:
    transport, seen = recorder()
    with caplog.at_level(logging.WARNING):
        notifier(transport).notify_coordinator("Stranger", "hello")
    body = json.loads(seen[0].content)
    assert body["chat_id"] == "999"
    assert "Stranger" in body["text"] and body["text"].endswith("hello")
    assert "No Telegram chat id" in caplog.text


def test_api_failure_becomes_notifier_error() -> None:
    transport, _ = recorder(httpx.Response(400, json={"description": "chat not found"}))
    with pytest.raises(NotifierError, match="chat not found") as info:
        notifier(transport).notify_organizer("hi")
    assert TOKEN not in str(info.value)


def test_missing_organizer_rejected() -> None:
    transport, _ = recorder()
    with pytest.raises(NotifierError):
        TelegramNotifier(bot(transport), "", {})
