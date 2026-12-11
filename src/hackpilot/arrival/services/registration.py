"""Use case: link a Telegram chat to the leader whose phone number it shared."""

import logging
from dataclasses import replace

from hackpilot.arrival.domain import DomainError, TeamLeader, to_e164
from hackpilot.arrival.ports import StatusRepository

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
        try:
            wanted = to_e164(phone)
        except DomainError:
            return []
        updated: list[TeamLeader] = []
        for leader in self._repository.list_all():
            try:
                if to_e164(leader.phone) != wanted:
                    continue
            except DomainError:
                continue
            registered = replace(leader, chat_id=chat_id)
            if registered != leader:
                self._repository.update(registered)
            updated.append(registered)
        logger.info("Telegram registration", extra={"matched_rows": [x.row_id for x in updated]})
        return updated
