import pytest

from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.adapters.telegram.registration_bot import (
    NOT_ON_LIST,
    NOT_OWN_CONTACT,
    SHARE_BUTTON,
    TelegramRegistrationHandler,
    TelegramUpdatePoller,
)
from hackpilot.arrival.services import LeaderRegistrationService
from tests.fakes import FakeTelegramBot, make_leader, private_message


@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository(
        [make_leader("L001", phone="9000000001"), make_leader("L002", phone="+91 90000 00002")]
    )


@pytest.fixture
def bot() -> FakeTelegramBot:
    return FakeTelegramBot()


@pytest.fixture
def handler(bot: FakeTelegramBot, repo: InMemoryRepository) -> TelegramRegistrationHandler:
    return TelegramRegistrationHandler(bot, LeaderRegistrationService(repo))


def contact(user_id: int, phone: str, owner: int | None = None) -> dict[str, object]:
    return {
        "update_id": 1,
        "message": private_message(
            user_id, contact={"phone_number": phone, "user_id": owner or user_id}
        ),
    }


def test_start_asks_for_contact(handler: TelegramRegistrationHandler, bot: FakeTelegramBot) -> None:
    handler.handle({"message": private_message(77, text="/start")})
    ((chat, _, markup),) = bot.sent
    assert chat == "77"
    assert markup is not None
    button = markup["keyboard"][0][0]
    assert button == {"text": SHARE_BUTTON, "request_contact": True}


@pytest.mark.parametrize("phone", ["919000000001", "+919000000001", "9000000001"])
def test_own_contact_registers_matching_row(
    handler: TelegramRegistrationHandler,
    bot: FakeTelegramBot,
    repo: InMemoryRepository,
    phone: str,
) -> None:
    handler.handle(contact(77, phone))
    assert repo.get("L001").chat_id == "77"
    assert repo.get("L002").chat_id is None
    assert "registered for Group A" in bot.sent[0][1]
    assert bot.sent[0][2] == {"remove_keyboard": True}


def test_number_formats_in_sheet_are_normalised(
    handler: TelegramRegistrationHandler, repo: InMemoryRepository
) -> None:
    handler.handle(contact(88, "919000000002"))
    assert repo.get("L002").chat_id == "88"


def test_someone_elses_contact_is_rejected(
    handler: TelegramRegistrationHandler, bot: FakeTelegramBot, repo: InMemoryRepository
) -> None:
    handler.handle(contact(77, "919000000001", owner=12345))
    assert repo.get("L001").chat_id is None
    assert bot.sent[0][1] == NOT_OWN_CONTACT


def test_contact_without_user_id_is_rejected(
    handler: TelegramRegistrationHandler, repo: InMemoryRepository
) -> None:
    update = {"message": private_message(77, contact={"phone_number": "919000000001"})}
    handler.handle(update)
    assert repo.get("L001").chat_id is None


def test_unknown_number(handler: TelegramRegistrationHandler, bot: FakeTelegramBot) -> None:
    handler.handle(contact(77, "919999999999"))
    assert bot.sent[0][1] == NOT_ON_LIST


def test_invalid_number(handler: TelegramRegistrationHandler, bot: FakeTelegramBot) -> None:
    handler.handle(contact(77, "12"))
    assert bot.sent[0][1] == NOT_ON_LIST


def test_group_chats_and_non_messages_ignored(
    handler: TelegramRegistrationHandler, bot: FakeTelegramBot
) -> None:
    group = private_message(77, text="/start")
    group["chat"]["type"] = "group"
    handler.handle({"message": group})
    handler.handle({"edited_message": {}})
    assert bot.sent == []


def test_other_text_gets_help(handler: TelegramRegistrationHandler, bot: FakeTelegramBot) -> None:
    handler.handle({"message": private_message(77, text="hello")})
    assert "/start" in bot.sent[0][1]


def test_reply_failure_is_contained(
    handler: TelegramRegistrationHandler, bot: FakeTelegramBot
) -> None:
    bot.fail = True
    handler.handle({"message": private_message(77, text="/start")})  # no exception


def test_reregistering_same_chat_does_not_rewrite(
    handler: TelegramRegistrationHandler, repo: InMemoryRepository
) -> None:
    handler.handle(contact(77, "919000000001"))
    before = repo.get("L001")
    handler.handle(contact(77, "919000000001"))
    assert repo.get("L001") is before


def test_poller_tracks_offset_and_survives_bad_updates(
    bot: FakeTelegramBot, handler: TelegramRegistrationHandler, repo: InMemoryRepository
) -> None:
    poller = TelegramUpdatePoller(bot, handler, poll_timeout_seconds=1)
    bot.updates = [{"update_id": 10, "message": "garbage"}, contact(77, "919000000001")]
    bot.updates[1]["update_id"] = 11
    assert poller.poll_once() == 2
    assert poller.poll_once() == 0
    assert bot.offsets == [None, 12]
    assert repo.get("L001").chat_id == "77"


def test_poller_contains_handler_crash(bot: FakeTelegramBot) -> None:
    class Boom(TelegramRegistrationHandler):
        def __init__(self) -> None:
            pass

        def handle(self, update: dict[str, object]) -> None:
            raise RuntimeError("boom")

    bot.updates = [{"update_id": 3}]
    poller = TelegramUpdatePoller(bot, Boom())
    assert poller.poll_once() == 1


def test_poller_thread_starts_and_stops(
    bot: FakeTelegramBot, handler: TelegramRegistrationHandler
) -> None:
    poller = TelegramUpdatePoller(bot, handler, poll_timeout_seconds=0, error_backoff_seconds=0)
    poller.start()
    poller.start()  # idempotent
    poller.stop()
