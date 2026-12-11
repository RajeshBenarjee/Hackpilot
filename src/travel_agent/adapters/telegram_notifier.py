"""Telegram notifier for coordinators and the organizer (plain text)."""

import logging
from collections.abc import Mapping

from travel_agent.adapters.telegram.bot_api import TelegramApiError, TelegramBot
from travel_agent.ports import Notifier, NotifierError

logger = logging.getLogger(__name__)


class TelegramNotifier(Notifier):
    """A coordinator without a configured chat id is routed to the organizer
    so the alert is never lost."""

    def __init__(
        self,
        bot: TelegramBot,
        organizer_chat_id: str,
        coordinator_chat_ids: Mapping[str, str],
    ) -> None:
        if not organizer_chat_id:
            raise NotifierError("Telegram organizer chat id is not configured")
        self._bot = bot
        self._organizer_chat_id = organizer_chat_id
        self._coordinator_chat_ids = dict(coordinator_chat_ids)

    def notify_coordinator(self, coordinator: str, message: str) -> None:
        chat_id = self._coordinator_chat_ids.get(coordinator)
        if chat_id is None:
            logger.warning(
                "No Telegram chat id for coordinator; sending to organizer",
                extra={"coordinator": coordinator},
            )
            self._send(
                self._organizer_chat_id,
                f"(No Telegram chat configured for coordinator {coordinator})\n{message}",
            )
            return
        self._send(chat_id, message)

    def notify_organizer(self, message: str) -> None:
        self._send(self._organizer_chat_id, message)

    def _send(self, chat_id: str, text: str) -> None:
        try:
            self._bot.send_message(chat_id, text)
        except TelegramApiError as exc:
            raise NotifierError(str(exc)) from None
