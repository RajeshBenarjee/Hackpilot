from datetime import UTC, datetime, timedelta

import pytest

from hackpilot.arrival.adapters.in_memory_link_tokens import InMemoryLinkTokenStore
from hackpilot.arrival.adapters.telegram.link_call_provider import (
    NOT_REGISTERED,
    TelegramLinkCallProvider,
)
from hackpilot.arrival.ports import CallProviderError, LinkTokenError
from tests.fakes import FakeTelegramBot, make_leader


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 6, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def test_tokens_are_random_long_and_not_consumed_by_reads() -> None:
    store = InMemoryLinkTokenStore(1800)
    a, b = store.issue("L001", "att_1"), store.issue("L001", "att_2")
    assert a.token != b.token and len(a.token) >= 32
    for _ in range(3):
        assert store.get_usable(a.token).attempt_id == "att_1"
    assert store.find_by_attempt("att_2") == b
    assert store.find_by_attempt("nope") is None


def test_token_expires() -> None:
    clock = Clock()
    store = InMemoryLinkTokenStore(1800, clock=clock)
    token = store.issue("L001", "att_1").token
    clock.now += timedelta(seconds=1799)
    store.get_usable(token)
    clock.now += timedelta(seconds=1)
    with pytest.raises(LinkTokenError) as info:
        store.get_usable(token)
    assert info.value.reason == "expired"


def test_token_allows_one_conversation() -> None:
    store = InMemoryLinkTokenStore(1800)
    token = store.issue("L001", "att_1").token
    assert store.mark_started(token).started_at is not None
    for action in (store.get_usable, store.mark_started):
        with pytest.raises(LinkTokenError) as info:
            action(token)
        assert info.value.reason == "used"


def test_unknown_token() -> None:
    with pytest.raises(LinkTokenError) as info:
        InMemoryLinkTokenStore(10).get_usable("nope")
    assert info.value.reason == "unknown"


def test_old_tokens_are_purged() -> None:
    clock = Clock()
    store = InMemoryLinkTokenStore(60, clock=clock)
    old = store.issue("L001", "att_old").token
    clock.now += timedelta(days=2)
    store.issue("L001", "att_new")
    assert store.find_by_attempt("att_old") is None
    with pytest.raises(LinkTokenError):
        store.get_usable(old)


def provider(bot: FakeTelegramBot, store: InMemoryLinkTokenStore) -> TelegramLinkCallProvider:
    return TelegramLinkCallProvider(
        bot, store, "https://demo.trycloudflare.com/", link_ttl_minutes=30
    )


def test_sends_button_link_without_leader_details_in_url() -> None:
    bot, store = FakeTelegramBot(), InMemoryLinkTokenStore(1800)
    leader = make_leader("L001", chat_id="555", phone="9000000001").start_call()
    attempt_id = provider(bot, store).place_call(leader)
    ((chat_id, text, markup),) = bot.sent
    assert chat_id == "555" and "expires in 30 minutes" in text and "Reminder" not in text
    (url,) = bot.link_urls()
    assert url.startswith("https://demo.trycloudflare.com/talk/")
    assert "L001" not in url and "9000000001" not in url and attempt_id not in url
    token = url.rsplit("/", 1)[1]
    assert store.get_usable(token).attempt_id == attempt_id and attempt_id.startswith("att_")
    assert markup is not None and "inline_keyboard" in markup


def test_second_attempt_is_a_reminder_with_a_new_link() -> None:
    bot, store = FakeTelegramBot(), InMemoryLinkTokenStore(1800)
    p = provider(bot, store)
    leader = make_leader("L001", chat_id="555").start_call()
    first = p.place_call(leader)
    second = p.place_call(leader.start_call())
    assert first != second
    assert "Reminder" in bot.sent[1][1]
    assert len(set(bot.link_urls())) == 2


def test_unregistered_leader_cannot_be_called() -> None:
    bot = FakeTelegramBot()
    links = provider(bot, InMemoryLinkTokenStore(1800))
    assert links.unreachable_reason(make_leader("L001")) == NOT_REGISTERED
    assert links.unreachable_reason(make_leader("L001", chat_id="5")) is None
    with pytest.raises(CallProviderError, match="not registered with bot"):
        links.place_call(make_leader("L001"))
    assert bot.sent == []


def test_telegram_failure_becomes_call_provider_error() -> None:
    bot = FakeTelegramBot()
    bot.fail = True
    with pytest.raises(CallProviderError, match="blocked"):
        provider(bot, InMemoryLinkTokenStore(1800)).place_call(make_leader(chat_id="5"))


def test_base_url_must_be_http() -> None:
    with pytest.raises(CallProviderError):
        TelegramLinkCallProvider(FakeTelegramBot(), InMemoryLinkTokenStore(1), "ftp://x")
