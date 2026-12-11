"""'Calls' a leader by sending a one-time Telegram link that opens a Vapi web call."""

import secrets

from hackpilot.arrival.domain import TeamLeader
from hackpilot.arrival.ports import CallProvider, CallProviderError, LinkTokenStore
from hackpilot.core.telegram.bot_api import TelegramApiError, TelegramBot

NOT_REGISTERED = "not registered with bot"


class TelegramLinkCallProvider(CallProvider):
    """``place_call`` sends the link and returns a fresh ``attempt_id``.

    The link is an inline-keyboard button (no link preview, so nothing fetches
    it but the leader). Attempt 2+ is worded as a reminder.
    """

    def __init__(
        self,
        bot: TelegramBot,
        tokens: LinkTokenStore,
        public_base_url: str,
        link_ttl_minutes: int = 30,
    ) -> None:
        base = public_base_url.rstrip("/")
        if not base.startswith(("https://", "http://")):
            raise CallProviderError("Talk links need an http(s) base URL")
        self._bot = bot
        self._tokens = tokens
        self._base = base
        self._ttl_minutes = link_ttl_minutes

    def unreachable_reason(self, leader: TeamLeader) -> str | None:
        return None if leader.chat_id else NOT_REGISTERED

    def place_call(self, leader: TeamLeader) -> str:
        if not leader.chat_id:
            raise CallProviderError(NOT_REGISTERED)
        attempt_id = "att_" + secrets.token_urlsafe(12)
        token = self._tokens.issue(leader.row_id, attempt_id)
        try:
            self._bot.send_message(
                leader.chat_id,
                self._text(leader),
                reply_markup={
                    "inline_keyboard": [
                        [{"text": "🎙️ Tap to talk", "url": f"{self._base}/talk/{token.token}"}]
                    ]
                },
            )
        except TelegramApiError as exc:
            raise CallProviderError(f"Could not send the talk link: {exc}") from None
        return attempt_id

    def _text(self, leader: TeamLeader) -> str:
        if leader.attempts > 1:
            return (
                f"⏰ Reminder, {leader.name}: we still need {leader.group_name}'s travel "
                f"update. Please tap the button below and talk to our assistant (about 1 minute)."
            )
        return (
            f"Hello {leader.name} 👋\nThis is the event travel desk. Please tap the button "
            f"below to talk to our assistant for about a minute about {leader.group_name}'s "
            f"journey to {leader.station}.\n"
            f"The link is personal and expires in {self._ttl_minutes} minutes."
        )
