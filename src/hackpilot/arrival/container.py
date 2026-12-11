"""Composition root: the only module that knows concrete adapter classes."""

from dataclasses import dataclass
from pathlib import Path

import httpx

from hackpilot.arrival.adapters.csv_leaders import load_leaders_csv
from hackpilot.arrival.adapters.fake_call_provider import (
    FakeCallProvider,
    demo_scripts,
    load_scenario_scripts,
)
from hackpilot.arrival.adapters.google_sheet_repository import GoogleSheetRepository
from hackpilot.arrival.adapters.in_memory_link_tokens import InMemoryLinkTokenStore
from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.adapters.telegram.link_call_provider import TelegramLinkCallProvider
from hackpilot.arrival.adapters.telegram.registration_bot import (
    TelegramRegistrationHandler,
    TelegramUpdatePoller,
)
from hackpilot.arrival.adapters.vapi.auth import VapiSecretVerifier
from hackpilot.arrival.adapters.vapi.call_provider import VapiCallProvider
from hackpilot.arrival.adapters.vapi.payload_recorder import PayloadRecorder
from hackpilot.arrival.adapters.vapi.report_parser import VapiReportParser
from hackpilot.arrival.adapters.vapi.web_call import VapiWebCallConfig
from hackpilot.arrival.config import ArrivalSettings, CallChannel
from hackpilot.arrival.domain import EscalationPolicy
from hackpilot.arrival.ports import (
    CallProvider,
    CallProviderError,
    LinkTokenStore,
    Notifier,
    Scheduler,
    StatusRepository,
)
from hackpilot.arrival.services import (
    CallCampaignService,
    CallResultHandler,
    LeaderRegistrationService,
    TalkSessionService,
)
from hackpilot.arrival.services.invites import BotInviteService
from hackpilot.core.config import Mode
from hackpilot.core.events import EventBus, InMemoryEventBus, LeadersSynced
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.telegram.bot_api import TelegramBot
from hackpilot.core.telegram.console_bot import ConsoleTelegramBot
from hackpilot.core.threading_scheduler import ThreadingScheduler
from hackpilot.core.wiring import HTTP_TIMEOUT_SECONDS, open_worksheet

# Shared builders, re-exported so callers can keep using the composition root.
from hackpilot.core.wiring import build_live_telegram_bot as build_live_telegram_bot
from hackpilot.core.wiring import build_notifier as build_notifier
from hackpilot.core.wiring import build_telegram_bot as build_telegram_bot
from hackpilot.core.wiring import build_telegram_notifier as build_telegram_notifier

FAKE_DATA_PATH = PROJECT_ROOT / "data" / "leaders.csv"
WEBHOOK_LOG_DIR = PROJECT_ROOT / "artifacts" / "vapi-webhooks"  # git-ignored


def build_policy(settings: ArrivalSettings) -> EscalationPolicy:
    return EscalationPolicy(
        max_attempts=settings.max_attempts,
        delay_threshold_min=settings.delay_threshold_min,
    )


def build_repository(
    settings: ArrivalSettings, fake_data: Path = FAKE_DATA_PATH
) -> StatusRepository:
    if settings.mode is Mode.FAKE:
        return InMemoryRepository(load_leaders_csv(fake_data))
    return build_sheet_repository(settings)


def build_sheet_repository(settings: ArrivalSettings) -> GoogleSheetRepository:
    return GoogleSheetRepository(open_worksheet(settings))


def link_base_url(settings: ArrivalSettings) -> str:
    """Where talk links point. Live mode needs the real https tunnel URL."""
    url = settings.public_base_url.rstrip("/")
    if settings.mode is Mode.LIVE and (not url.startswith("https://") or "example." in url):
        raise CallProviderError("PUBLIC_BASE_URL must be your real https tunnel URL")
    return url or "http://127.0.0.1:8000"


def build_vapi_call_provider(settings: ArrivalSettings) -> VapiCallProvider:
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
    settings: ArrivalSettings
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
    events: EventBus
    registration: LeaderRegistrationService
    invites: BotInviteService

    def start_background(self) -> None:
        if self.poller is not None:
            self.poller.start()

    def close(self) -> None:
        if self.poller is not None:
            self.poller.stop()
        self.scheduler.shutdown()


def build_container(
    settings: ArrivalSettings,
    *,
    repository: StatusRepository | None = None,
    notifier: Notifier | None = None,
    call_provider: CallProvider | None = None,
    scheduler: Scheduler | None = None,
    payload_log_dir: Path | None = None,
    telegram_bot: TelegramBot | None = None,
    link_tokens: LinkTokenStore | None = None,
    events: EventBus | None = None,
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
            arrivals_csv = settings.fake_arrivals_csv
            call_provider = FakeCallProvider(
                load_scenario_scripts(arrivals_csv)
                if arrivals_csv is not None and arrivals_csv.exists()
                else demo_scripts([leader.row_id for leader in repository.list_all()]),
                scheduler=scheduler,
                delivery_delay_seconds=settings.fake_call_delay_seconds,
            )
        else:
            call_provider = build_vapi_call_provider(settings)

    events = events or InMemoryEventBus()
    handler = CallResultHandler(repository, notifier, build_policy(settings), events=events)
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
        events=events,
    )
    if isinstance(call_provider, FakeCallProvider):
        call_provider.connect(campaign.handle_result)

    registration = LeaderRegistrationService(repository)
    if link_channel and isinstance(bot, ConsoleTelegramBot):
        # Nobody can /start a console bot: give leaders console chat ids now and
        # whenever registration syncs new ones, so talk links print to the console.
        registration.register_console_chats()
        events.subscribe(LeadersSynced, lambda _event: registration.register_console_chats())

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
            TelegramUpdatePoller(bot, TelegramRegistrationHandler(bot, registration))
            if link_channel and settings.mode is Mode.LIVE and bot is not None
            else None
        ),
        events=events,
        registration=registration,
        invites=BotInviteService(repository, notifier, bot_link(settings)),
    )


def bot_link(settings: ArrivalSettings) -> str:
    name = settings.telegram_bot_username.strip().lstrip("@")
    return f"https://t.me/{name}" if name else ""
