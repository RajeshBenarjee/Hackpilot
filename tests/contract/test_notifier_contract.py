"""The same contract runs against every Notifier (Liskov substitution)."""

import io
import json
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from travel_agent.adapters.console_notifier import ConsoleNotifier
from travel_agent.adapters.telegram.bot_api import TelegramBotApi
from travel_agent.adapters.telegram_notifier import TelegramNotifier
from travel_agent.ports import Notifier

Delivered = list[tuple[str, str]]  # (recipient, text)


def console() -> tuple[Notifier, Callable[[], Delivered]]:
    stream = io.StringIO()

    def delivered() -> Delivered:
        out: Delivered = []
        for line in stream.getvalue().splitlines():
            tag, text = line.split("] ", 1)
            out.append(
                ("organizer" if tag == "[ORGANIZER" else tag.removeprefix("[COORDINATOR "), text)
            )
        return out

    return ConsoleNotifier(stream), delivered


def telegram() -> tuple[Notifier, Callable[[], Delivered]]:
    sent: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    chats = {"Coordinator One": "111", "organizer": "999"}
    names = {v: k for k, v in chats.items()}
    notifier = TelegramNotifier(
        bot=TelegramBotApi(
            SecretStr("123456:TEST-TOKEN"), httpx.Client(transport=httpx.MockTransport(handler))
        ),
        organizer_chat_id="999",
        coordinator_chat_ids={"Coordinator One": "111"},
    )
    return notifier, lambda: [(names[m["chat_id"]], m["text"]) for m in sent]


@pytest.fixture(params=[console, telegram], ids=["console", "telegram"])
def setup(request: pytest.FixtureRequest) -> tuple[Notifier, Callable[[], Delivered]]:
    return request.param()  # type: ignore[no-any-return]


def test_coordinator_message_reaches_coordinator(
    setup: tuple[Notifier, Callable[[], Delivered]],
) -> None:
    notifier, delivered = setup
    notifier.notify_coordinator("Coordinator One", "Leader L001 reached Test Junction")
    assert delivered() == [("Coordinator One", "Leader L001 reached Test Junction")]


def test_organizer_message_reaches_organizer(
    setup: tuple[Notifier, Callable[[], Delivered]],
) -> None:
    notifier, delivered = setup
    notifier.notify_organizer("Escalation: L002 unreachable")
    assert delivered() == [("organizer", "Escalation: L002 unreachable")]


def test_unicode_text_is_delivered(setup: tuple[Notifier, Callable[[], Delivered]]) -> None:
    notifier, delivered = setup
    notifier.notify_organizer("देरी: 45 मिनट ✅")
    assert delivered() == [("organizer", "देरी: 45 मिनट ✅")]


def test_console_survives_non_utf8_console() -> None:
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252")
    ConsoleNotifier(stream).notify_organizer("🚨 देरी ✅ ok")
    stream.flush()
    assert raw.getvalue().decode("cp1252").endswith("ok\n") or b"ok" in raw.getvalue()


def test_console_write_failure_is_notifier_error() -> None:
    from travel_agent.ports import NotifierError

    stream = io.StringIO()
    stream.close()
    with pytest.raises(NotifierError):
        ConsoleNotifier(stream).notify_organizer("x")
