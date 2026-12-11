"""Fake/live wiring for the shared adapters.

Each builder picks a console or in-process stand-in in fake mode and the real
external service in live mode. Feature containers compose these.
"""

import httpx

from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.console_notifier import ConsoleNotifier
from hackpilot.core.ports import Notifier, NotifierError, RepositoryError
from hackpilot.core.sheets.gspread_worksheet import GspreadWorksheet
from hackpilot.core.telegram.bot_api import TelegramApiError, TelegramBot, TelegramBotApi
from hackpilot.core.telegram.console_bot import ConsoleTelegramBot
from hackpilot.core.telegram.notifier import TelegramNotifier

HTTP_TIMEOUT_SECONDS = 10.0


def open_worksheet(settings: CoreSettings) -> GspreadWorksheet:
    """Open the configured worksheet tab, translating gspread errors to ``RepositoryError``."""
    import gspread

    if not settings.google_sheet_id:
        raise RepositoryError("GOOGLE_SHEET_ID is not set")
    try:
        client = gspread.service_account(filename=str(settings.google_creds_path))
        worksheet = client.open_by_key(settings.google_sheet_id).worksheet(
            settings.google_worksheet_name
        )
    except gspread.WorksheetNotFound:
        raise RepositoryError(
            f"Worksheet {settings.google_worksheet_name!r} not found; "
            "check GOOGLE_WORKSHEET_NAME (it is the tab name, not the file name)"
        ) from None
    except (OSError, ValueError, gspread.exceptions.GSpreadException) as exc:
        detail = str(exc) or str(exc.__cause__) or type(exc).__name__
        raise RepositoryError(f"Cannot open the Google Sheet: {detail}") from exc
    return GspreadWorksheet(worksheet)


def build_telegram_bot(settings: CoreSettings) -> TelegramBot:
    if settings.mode is Mode.FAKE:
        return ConsoleTelegramBot()
    return build_live_telegram_bot(settings)


def build_live_telegram_bot(settings: CoreSettings) -> TelegramBotApi:
    if settings.telegram_bot_token is None:
        raise NotifierError("TELEGRAM_BOT_TOKEN is not set")
    try:
        return TelegramBotApi(
            settings.telegram_bot_token, httpx.Client(timeout=HTTP_TIMEOUT_SECONDS)
        )
    except TelegramApiError as exc:
        raise NotifierError(str(exc)) from None


def build_notifier(settings: CoreSettings, bot: TelegramBot | None = None) -> Notifier:
    if settings.mode is Mode.FAKE:
        return ConsoleNotifier()
    return build_telegram_notifier(settings, bot)


def build_telegram_notifier(
    settings: CoreSettings, bot: TelegramBot | None = None
) -> TelegramNotifier:
    return TelegramNotifier(
        bot=bot or build_live_telegram_bot(settings),
        organizer_chat_id=settings.telegram_organizer_chat_id,
        coordinator_chat_ids=settings.telegram_coordinator_chat_ids,
    )
