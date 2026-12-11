"""Composition root: the only module that knows concrete adapter classes."""

from dataclasses import dataclass
from pathlib import Path

import httpx

from travel_agent.adapters.console_notifier import ConsoleNotifier
from travel_agent.adapters.csv_leaders import load_leaders_csv
from travel_agent.adapters.fake_call_provider import FakeCallProvider, demo_scripts
from travel_agent.adapters.google_sheet_repository import GoogleSheetRepository
from travel_agent.adapters.gspread_worksheet import GspreadWorksheet
from travel_agent.adapters.in_memory_link_tokens import InMemoryLinkTokenStore
from travel_agent.adapters.in_memory_repository import InMemoryRepository
from travel_agent.adapters.telegram.bot_api import TelegramApiError, TelegramBot, TelegramBotApi
from travel_agent.adapters.telegram.console_bot import ConsoleTelegramBot
from travel_agent.adapters.telegram.link_call_provider import TelegramLinkCallProvider
from travel_agent.adapters.telegram.registration_bot import (
    TelegramRegistrationHandler,
    TelegramUpdatePoller,
)
from travel_agent.adapters.telegram_notifier import TelegramNotifier
from travel_agent.adapters.threading_scheduler import ThreadingScheduler
from travel_agent.adapters.vapi.auth import VapiSecretVerifier
from travel_agent.adapters.vapi.call_provider import VapiCallProvider
from travel_agent.adapters.vapi.payload_recorder import PayloadRecorder
from travel_agent.adapters.vapi.report_parser import VapiReportParser
from travel_agent.adapters.vapi.web_call import VapiWebCallConfig
from travel_agent.config import CallChannel, Mode, Settings
from travel_agent.domain import EscalationPolicy
from travel_agent.ports import (
    CallProvider,
    CallProviderError,
    LinkTokenStore,
    Notifier,
    NotifierError,
    RepositoryError,
    Scheduler,
    StatusRepository,
)
from travel_agent.services import (
    CallCampaignService,
    CallResultHandler,
    LeaderRegistrationService,
    TalkSessionService,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FAKE_DATA_PATH = PROJECT_ROOT / "data" / "leaders.csv"
WEBHOOK_LOG_DIR = PROJECT_ROOT / "artifacts" / "vapi-webhooks"  # git-ignored
HTTP_TIMEOUT_SECONDS = 10.0


def build_policy(settings: Settings) -> EscalationPolicy:
    return EscalationPolicy(
        max_attempts=settings.max_attempts,
        delay_threshold_min=settings.delay_threshold_min,
    )


def build_repository(settings: Settings, fake_data: Path = FAKE_DATA_PATH) -> StatusRepository:
    if settings.mode is Mode.FAKE:
        return InMemoryRepository(load_leaders_csv(fake_data))
    return build_sheet_repository(settings)


def build_sheet_repository(settings: Settings) -> GoogleSheetRepository:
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
    return GoogleSheetRepository(GspreadWorksheet(worksheet))


def build_telegram_bot(settings: Settings) -> TelegramBot:
    if settings.mode is Mode.FAKE:
        return ConsoleTelegramBot()
    return build_live_telegram_bot(settings)


def build_live_telegram_bot(settings: Settings) -> TelegramBotApi:
    if settings.telegram_bot_token is None:
        raise NotifierError("TELEGRAM_BOT_TOKEN is not set")
    try:
        return TelegramBotApi(
            settings.telegram_bot_token, httpx.Client(timeout=HTTP_TIMEOUT_SECONDS)
        )
    except TelegramApiError as exc:
        raise NotifierError(str(exc)) from None


def build_notifier(settings: Settings, bot: TelegramBot | None = None) -> Notifier:
    if settings.mode is Mode.FAKE:
        return ConsoleNotifier()
    return build_telegram_notifier(settings, bot)


def build_telegram_notifier(settings: Settings, bot: TelegramBot | None = None) -> TelegramNotifier:
    return TelegramNotifier(
        bot=bot or build_live_telegram_bot(settings),
        organizer_chat_id=settings.telegram_organizer_chat_id,
        coordinator_chat_ids=settings.telegram_coordinator_chat_ids,
    )


def link_base_url(settings: Settings) -> str:
    """Where talk links point. Live mode needs the real https tunnel URL."""
    url = settings.public_base_url.rstrip("/")
    if settings.mode is Mode.LIVE and (not url.startswith("https://") or "example." in url):
        raise CallProviderError("PUBLIC_BASE_URL must be your real https tunnel URL")
    return url or "http://127.0.0.1:8000"


def build_vapi_call_provider(settings: Settings) -> VapiCallProvider:
    if settings.vapi_api_key is None:
        raise CallProviderError("VAPI_API_KEY is not set")
    return VapiCallProvider(
        api_key=settings.vapi_api_key,
        assistant_id=settings.vapi_assistant_id,
        phone_number_id=settings.vapi_phone_number_id,
        client=httpx.Client(timeout=HTTP_TIMEOUT_SECONDS),
    )


@dataclass(frozen=True)
class Container:
    settings: Settings
    repository: StatusRepository
    notifier: Notifier
    call_provider: CallProvider
    scheduler: Scheduler
    campaign: CallCampaignService
    report_parser: VapiReportParser
    verifier: VapiSecretVerifier
    payload_recorder: PayloadRecorder
    link_tokens: LinkTokenStore
    talk_sessions: TalkSessionService
    web_call: VapiWebCallConfig
    poller: TelegramUpdatePoller | None

    def start_background(self) -> None:
        if self.poller is not None:
            self.poller.start()

    def close(self) -> None:
        if self.poller is not None:
            self.poller.stop()
        self.scheduler.shutdown()


def build_container(
    settings: Settings,
    *,
    repository: StatusRepository | None = None,
    notifier: Notifier | None = None,
    call_provider: CallProvider | None = None,
    scheduler: Scheduler | None = None,
    payload_log_dir: Path | None = None,
    telegram_bot: TelegramBot | None = None,
    link_tokens: LinkTokenStore | None = None,
) -> Container:
    """Wire the app. Keyword overrides let tests substitute any port."""
    link_channel = settings.call_channel is CallChannel.TELEGRAM_LINK
    repository = repository or build_repository(settings)
    needs_bot = link_channel or (notifier is None and settings.mode is Mode.LIVE)
    bot = telegram_bot or (build_telegram_bot(settings) if needs_bot else None)
    notifier = notifier or build_notifier(settings, bot)
    scheduler = scheduler or ThreadingScheduler()
    link_tokens = link_tokens or InMemoryLinkTokenStore(settings.talk_link_ttl_seconds)
    if call_provider is None:
        if link_channel:
            assert bot is not None
            call_provider = TelegramLinkCallProvider(
                bot,
                link_tokens,
                link_base_url(settings),
                link_ttl_minutes=round(settings.talk_link_ttl_seconds / 60),
            )
        elif settings.mode is Mode.FAKE:
            call_provider = FakeCallProvider(
                demo_scripts([leader.row_id for leader in repository.list_all()]),
                scheduler=scheduler,
                delivery_delay_seconds=settings.fake_call_delay_seconds,
            )
        else:
            call_provider = build_vapi_call_provider(settings)

    handler = CallResultHandler(repository, notifier, build_policy(settings))
    campaign = CallCampaignService(
        repository=repository,
        call_provider=call_provider,
        handler=handler,
        scheduler=scheduler,
        # Link channel: no reply within the window -> the "retry" is an immediate reminder.
        retry_delay_seconds=0 if link_channel else settings.retry_delay_seconds,
        call_timeout_seconds=(
            settings.link_response_timeout_seconds
            if link_channel
            else settings.call_timeout_seconds
        ),
        in_progress_grace_seconds=settings.call_in_progress_grace_seconds,
    )
    if isinstance(call_provider, FakeCallProvider):
        call_provider.connect(campaign.handle_result)

    return Container(
        settings=settings,
        repository=repository,
        notifier=notifier,
        call_provider=call_provider,
        scheduler=scheduler,
        campaign=campaign,
        report_parser=VapiReportParser(row_lookup=campaign.row_for_call),
        verifier=VapiSecretVerifier(
            settings.vapi_webhook_secret, allow_unsigned=settings.mode is Mode.FAKE
        ),
        payload_recorder=PayloadRecorder(
            payload_log_dir or (WEBHOOK_LOG_DIR if settings.mode is Mode.LIVE else None)
        ),
        link_tokens=link_tokens,
        talk_sessions=TalkSessionService(link_tokens, repository, campaign),
        web_call=VapiWebCallConfig(settings.vapi_public_key, settings.vapi_assistant_id),
        poller=(
            TelegramUpdatePoller(
                bot, TelegramRegistrationHandler(bot, LeaderRegistrationService(repository))
            )
            if link_channel and settings.mode is Mode.LIVE and bot is not None
            else None
        ),
    )
