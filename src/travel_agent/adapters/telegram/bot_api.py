"""Minimal, token-safe Telegram Bot API client shared by every Telegram adapter."""

from typing import Any, Protocol

import httpx
from pydantic import SecretStr

TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096
_ELLIPSIS = "…"


class TelegramApiError(Exception):
    """A Bot API call failed. The message never contains the bot token."""


class TelegramBot(Protocol):
    def send_message(
        self, chat_id: str, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None: ...

    def get_updates(self, offset: int | None, timeout_seconds: int) -> list[dict[str, Any]]: ...


class TelegramBotApi:
    """Real client. The token is part of every URL, so httpx errors are replaced
    by ``TelegramApiError`` carrying only the status code and Telegram's description."""

    def __init__(self, bot_token: SecretStr, client: httpx.Client) -> None:
        if not bot_token.get_secret_value():
            raise TelegramApiError("Telegram bot token is not configured")
        self._token = bot_token
        self._client = client

    def send_message(
        self, chat_id: str, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None:
        if len(text) > MAX_MESSAGE_LENGTH:
            text = text[: MAX_MESSAGE_LENGTH - len(_ELLIPSIS)] + _ELLIPSIS
        body: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            body["reply_markup"] = reply_markup
        self._call("sendMessage", body)

    def get_updates(self, offset: int | None, timeout_seconds: int) -> list[dict[str, Any]]:
        body: dict[str, Any] = {"timeout": timeout_seconds, "allowed_updates": ["message"]}
        if offset is not None:
            body["offset"] = offset
        result = self._call("getUpdates", body, timeout=timeout_seconds + 10)
        return [u for u in result if isinstance(u, dict)] if isinstance(result, list) else []

    def _call(self, method: str, body: dict[str, Any], timeout: float | None = None) -> Any:
        url = f"{TELEGRAM_API}/bot{self._token.get_secret_value()}/{method}"
        try:
            if timeout is None:
                response = self._client.post(url, json=body)
            else:
                response = self._client.post(url, json=body, timeout=timeout)
        except httpx.HTTPError as exc:
            # str(exc) may contain the URL (and so the token): never include it.
            raise TelegramApiError(f"Telegram request failed: {type(exc).__name__}") from None
        if response.status_code != 200:
            raise TelegramApiError(
                f"Telegram returned {response.status_code}: {_description(response)}"
            )
        try:
            return response.json().get("result")
        except (ValueError, AttributeError):
            raise TelegramApiError("Telegram returned an invalid response") from None


def _description(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return "no description"
    if isinstance(payload, dict):
        return str(payload.get("description", "no description"))
    return "no description"
