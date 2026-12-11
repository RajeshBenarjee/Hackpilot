"""Fake/live wiring for the shared adapters.

Each builder picks a console or in-process stand-in in fake mode and the real
external service in live mode. Feature containers compose these.
"""

from pathlib import Path

import httpx

from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.console_notifier import ConsoleNotifier
from hackpilot.core.llm import FakeLLM, LLMPort, NimLLM, UnconfiguredLLM
from hackpilot.core.mail import Mailer, OutboxMailer, SmtpMailer, UnconfiguredMailer
from hackpilot.core.ports import Notifier, NotifierError, RepositoryError
from hackpilot.core.sheets.gspread_worksheet import GspreadWorksheet
from hackpilot.core.sheets.retry_http import RetryingHTTPClient
from hackpilot.core.sheets.spreadsheet import GspreadSpreadsheet, InMemorySpreadsheet, Spreadsheet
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
        client = gspread.service_account(
            filename=str(settings.google_creds_path), http_client=RetryingHTTPClient
        )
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


def open_spreadsheet(settings: CoreSettings) -> Spreadsheet:
    """Fake mode: an empty in-memory spreadsheet. Live: the Google Sheet GOOGLE_SHEET_ID."""
    if settings.mode is Mode.FAKE:
        return InMemorySpreadsheet()
    import gspread

    if not settings.google_sheet_id:
        raise RepositoryError("GOOGLE_SHEET_ID is not set")
    try:
        client = gspread.service_account(
            filename=str(settings.google_creds_path), http_client=RetryingHTTPClient
        )
        spreadsheet = client.open_by_key(settings.google_sheet_id)
    except (OSError, ValueError, gspread.exceptions.GSpreadException) as exc:
        detail = str(exc) or str(exc.__cause__) or type(exc).__name__
        raise RepositoryError(f"Cannot open the Google Sheet: {detail}") from exc
    return GspreadSpreadsheet(spreadsheet, settings.sheet_read_cache_seconds)


def build_llm(settings: CoreSettings) -> LLMPort:
    """Fake mode: deterministic FakeLLM. Live: NVIDIA NIM, or without NVIDIA_API_KEY a
    stand-in that always fails, so posts and reports use their rule-based text."""
    if settings.mode is Mode.FAKE:
        return FakeLLM()
    if settings.nvidia_api_key is None:
        return UnconfiguredLLM("NVIDIA_API_KEY is not set; using rule-based text")
    return NimLLM(
        settings.nvidia_api_key,
        settings.llm_model,
        httpx.Client(timeout=60.0),
        base_url=settings.llm_base_url,
    )


def build_mailer(settings: CoreSettings, outbox_dir: Path) -> Mailer:
    """Fake mode: .eml files in ``outbox_dir``. Live: SMTP (needs SMTP_HOST and SMTP_SENDER)."""
    if settings.mode is Mode.FAKE:
        return OutboxMailer(outbox_dir)
    if not (settings.smtp_host and settings.smtp_sender):
        return UnconfiguredMailer("SMTP_HOST / SMTP_SENDER are not set")
    return SmtpMailer(
        settings.smtp_host,
        settings.smtp_port,
        settings.smtp_sender,
        username=settings.smtp_username,
        password=settings.smtp_password,
        starttls=settings.smtp_starttls,
    )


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
