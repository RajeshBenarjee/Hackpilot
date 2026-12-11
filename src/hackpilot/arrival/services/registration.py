"""Use case: link a Telegram chat to the leader whose phone number it shared."""

import logging
from dataclasses import replace

from hackpilot.arrival.domain import TeamLeader
from hackpilot.arrival.ports import StatusRepository
from hackpilot.core.phone import normalize_phone

logger = logging.getLogger(__name__)


class LeaderRegistrationService:
    def __init__(self, repository: StatusRepository) -> None:
        self._repository = repository

    def register(self, phone: str, chat_id: str) -> list[TeamLeader]:
        """Store ``chat_id`` on every leader row with this phone number.

        Returns the updated leaders (empty when the number is not on the list).
        Known limit: the row is rewritten from a fresh read, so a status written
        by a concurrent call result in the same instant could be overwritten.
        """
        wanted = normalize_phone(phone)
        if wanted is None:
            return []
        updated: list[TeamLeader] = []
        for leader in self._repository.list_all():
            if normalize_phone(leader.phone) != wanted:
                continue
            registered = replace(leader, chat_id=chat_id)
            if registered != leader:
                self._repository.update(registered)
            updated.append(registered)
        logger.info("Telegram registration", extra={"matched_rows": [x.row_id for x in updated]})
        return updated

    def register_console_chats(self) -> list[str]:
        """MODE=fake only: give every leader without a chat a console chat id
        (``console-<row_id>``), so the Telegram talk-link flow can be demoed with
        messages printed to the console. Existing chat ids are never changed."""
        assigned: list[str] = []
        for leader in self._repository.list_all():
            if leader.chat_id:
                continue
            self._repository.update(replace(leader, chat_id=f"console-{leader.row_id}"))
            assigned.append(leader.row_id)
        if assigned:
            logger.info("Fake console chats assigned", extra={"rows": assigned})
        return assigned
