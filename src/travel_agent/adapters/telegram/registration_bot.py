"""Leaders register by sending /start to the bot and sharing their own contact.

Polls getUpdates (long polling, free). Only one process may poll a bot token.
"""

import logging
import threading
from typing import Any

from travel_agent.adapters.telegram.bot_api import TelegramApiError, TelegramBot
from travel_agent.services import LeaderRegistrationService

logger = logging.getLogger(__name__)

SHARE_BUTTON = "📱 Share my phone number"
ASK_CONTACT = (
    "Welcome to the event travel desk 👋\n"
    "Please tap the button below to share your phone number, so we can match you "
    "to your group. We use it only for your travel check-in."
)
NOT_OWN_CONTACT = "Please share your own number using the button below."
NOT_ON_LIST = "Sorry, this number is not on our travel list. Please contact your coordinator."
HELP = "Send /start to register for travel check-in links."


class TelegramRegistrationHandler:
    """Turns one Telegram update into a reply (and maybe a registration)."""

    def __init__(self, bot: TelegramBot, registration: LeaderRegistrationService) -> None:
        self._bot = bot
        self._registration = registration

    def handle(self, update: dict[str, Any]) -> None:
        message = update.get("message")
        if not isinstance(message, dict):
            return
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        if chat.get("type") != "private" or "id" not in chat:
            return
        chat_id = str(chat["id"])

        contact = message.get("contact")
        if isinstance(contact, dict):
            self._on_contact(chat_id, sender, contact)
        elif str(message.get("text", "")).strip().startswith("/start"):
            self._reply(chat_id, ASK_CONTACT, _contact_keyboard())
        else:
            self._reply(chat_id, HELP)

    def _on_contact(self, chat_id: str, sender: dict[str, Any], contact: dict[str, Any]) -> None:
        # A forwarded contact card carries someone else's user_id (or none).
        if contact.get("user_id") is None or contact.get("user_id") != sender.get("id"):
            self._reply(chat_id, NOT_OWN_CONTACT, _contact_keyboard())
            return
        leaders = self._registration.register(str(contact.get("phone_number", "")), chat_id)
        if not leaders:
            self._reply(chat_id, NOT_ON_LIST, {"remove_keyboard": True})
            return
        groups = ", ".join(sorted({x.group_name for x in leaders}))
        self._reply(
            chat_id,
            f"Thank you, {leaders[0].name}! You are registered for {groups}. "
            "We'll send your travel check-in link here.",
            {"remove_keyboard": True},
        )

    def _reply(self, chat_id: str, text: str, markup: dict[str, Any] | None = None) -> None:
        try:
            self._bot.send_message(chat_id, text, reply_markup=markup)
        except TelegramApiError as exc:
            logger.error("Telegram reply failed", extra={"error": str(exc)})


def _contact_keyboard() -> dict[str, Any]:
    return {
        "keyboard": [[{"text": SHARE_BUTTON, "request_contact": True}]],
        "one_time_keyboard": True,
        "resize_keyboard": True,
    }


class TelegramUpdatePoller:
    """Background thread: long-poll getUpdates and hand each update to the handler."""

    def __init__(
        self,
        bot: TelegramBot,
        handler: TelegramRegistrationHandler,
        poll_timeout_seconds: int = 30,
        error_backoff_seconds: float = 5.0,
    ) -> None:
        self._bot = bot
        self._handler = handler
        self._timeout = poll_timeout_seconds
        self._backoff = error_backoff_seconds
        self._offset: int | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def poll_once(self) -> int:
        """Fetch and handle one batch; returns how many updates were handled."""
        updates = self._bot.get_updates(self._offset, self._timeout)
        for update in updates:
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                self._offset = update_id + 1
            try:
                self._handler.handle(update)
            except Exception:
                logger.exception("Telegram update failed", extra={"update_id": update_id})
        return len(updates)

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="telegram-poller", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        logger.info("Telegram registration poller started")
        while not self._stop.is_set():
            try:
                self.poll_once()
            except TelegramApiError as exc:
                logger.error("Telegram polling failed", extra={"error": str(exc)})
                self._stop.wait(self._backoff)
            except Exception:
                logger.exception("Telegram polling crashed; retrying")
                self._stop.wait(self._backoff)
