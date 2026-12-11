"""Use case: invite leaders who have not registered with the Telegram bot.

The bot cannot message someone who never opened it, so the invite goes to the
people who can reach the leader: the leader's pickup coordinator (or the
organizer when no coordinator is set), with the text to forward. It runs as an
approved Proposal (kind :data:`INVITE_KIND`).
"""

import logging
from collections.abc import Mapping
from typing import Any

from hackpilot.arrival.domain import TeamLeader
from hackpilot.arrival.ports import LeaderNotFoundError, Notifier, StatusRepository
from hackpilot.core.privacy import mask_phone

logger = logging.getLogger(__name__)

INVITE_KIND = "arrival.bot_invite"


class BotInviteService:
    def __init__(self, repository: StatusRepository, notifier: Notifier, bot_link: str) -> None:
        self._repository = repository
        self._notifier = notifier
        self._bot_link = bot_link

    def unregistered(self) -> list[TeamLeader]:
        return [x for x in self._repository.list_all() if not x.chat_id]

    def proposal(self) -> tuple[str, dict[str, Any], str] | None:
        """``(title, payload, summary)`` for an invite Proposal, or ``None`` if everyone
        is registered. The payload holds row ids only (no phone numbers)."""
        pending = self.unregistered()
        if not pending:
            return None
        rows = [x.row_id for x in pending]
        title = f"Send bot registration invites to {len(rows)} leader(s)"
        summary = (
            "Each leader's coordinator (or the organizer) gets the text to forward: open "
            f"{self._bot_link or 'the event bot'} and send /start. Rows: {', '.join(rows)}"
        )
        return title, {"row_ids": rows}, summary

    def execute(self, payload: Mapping[str, Any]) -> str:
        """Proposal executor. Skips leaders who registered meanwhile."""
        sent = skipped = 0
        for row_id in payload.get("row_ids", []):
            try:
                leader = self._repository.get(str(row_id))
            except LeaderNotFoundError:
                skipped += 1
                continue
            if leader.chat_id:
                skipped += 1
                continue
            message = self._message(leader)
            if leader.coordinator:
                self._notifier.notify_coordinator(leader.coordinator, message)
            else:
                self._notifier.notify_organizer(message)
            sent += 1
        logger.info("Bot invites sent", extra={"sent": sent, "skipped": skipped})
        return f"{sent} invite(s) sent, {skipped} skipped (already registered or removed)"

    def _message(self, leader: TeamLeader) -> str:
        link = self._bot_link or "the event Telegram bot"
        return (
            f"Please forward to {leader.name} ({leader.group_name}, phone "
            f"{mask_phone(leader.phone)}):\n"
            f"Hi {leader.name}, for your travel check-in on the event day, open {link} "
            "in Telegram, send /start and share your phone number. It takes 10 seconds."
        )
