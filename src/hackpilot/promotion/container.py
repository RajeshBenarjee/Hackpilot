"""Composition for the promotion feature (adapters chosen here only)."""

import sys
from dataclasses import dataclass
from pathlib import Path

from hackpilot.core.config import Mode
from hackpilot.core.llm import LLMPort
from hackpilot.core.ports import Scheduler
from hackpilot.core.proposals import ProposalService
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.core.telegram.bot_api import TelegramBot
from hackpilot.core.threading_scheduler import ThreadingScheduler
from hackpilot.core.wiring import build_telegram_bot
from hackpilot.promotion.adapters.poster import PillowPoster
from hackpilot.promotion.adapters.publishers import (
    ChannelRouter,
    ExportPublisher,
    FakePublisher,
    SmtpEmailPublisher,
    TelegramChannelPublisher,
    UnconfiguredPublisher,
)
from hackpilot.promotion.adapters.sheet_store import SheetPostStore
from hackpilot.promotion.adapters.signups import SheetSignupSource
from hackpilot.promotion.config import PromotionSettings
from hackpilot.promotion.domain import Channel, Post
from hackpilot.promotion.ports import PostStore, PublisherPort
from hackpilot.promotion.services import (
    ADJUST_KIND,
    PUBLISH_KIND,
    PlanningService,
    PublishingService,
    StrategyService,
)


@dataclass(frozen=True)
class PromotionContainer:
    settings: PromotionSettings
    planning: PlanningService
    publishing: PublishingService
    strategy: StrategyService
    scheduler: Scheduler
    store: PostStore

    def start(self) -> None:
        """App startup: re-schedule approved posts; start the daily review if enabled."""
        self.publishing.resume()
        if self.settings.promotion_daily_review:
            self.strategy.start_daily(self.scheduler)

    def publishing_posts(self, plan_id: str | None = None) -> list[Post]:
        return self.store.posts(plan_id)

    def planning_post(self, post_id: str) -> Post:
        return self.store.get(post_id)

    def close(self) -> None:
        self.strategy.stop()
        self.scheduler.shutdown()


def build_publisher(
    settings: PromotionSettings, export_dir: Path, bot: TelegramBot | None = None
) -> PublisherPort:
    export = ExportPublisher(export_dir)
    routes: dict[Channel, PublisherPort] = {
        Channel.INSTAGRAM: export,
        Channel.LINKEDIN: export,
        Channel.WHATSAPP: export,
    }
    if settings.mode is Mode.FAKE:
        console = FakePublisher(sys.stdout)
        routes |= {Channel.TELEGRAM: console, Channel.EMAIL: console}
        return ChannelRouter(routes)
    if settings.promotion_telegram_channel:
        routes[Channel.TELEGRAM] = TelegramChannelPublisher(
            bot or build_telegram_bot(settings), settings.promotion_telegram_channel
        )
    else:
        routes[Channel.TELEGRAM] = UnconfiguredPublisher("PROMOTION_TELEGRAM_CHANNEL is not set")
    if settings.smtp_host and settings.smtp_sender:
        routes[Channel.EMAIL] = SmtpEmailPublisher(
            settings.smtp_host,
            settings.smtp_port,
            settings.smtp_sender,
            settings.promotion_email_recipients,
            username=settings.smtp_username,
            password=settings.smtp_password,
            starttls=settings.smtp_starttls,
        )
    else:
        routes[Channel.EMAIL] = UnconfiguredPublisher("SMTP_HOST / SMTP_SENDER are not set")
    return ChannelRouter(routes)


def build_promotion(
    settings: PromotionSettings,
    spreadsheet: Spreadsheet,
    proposals: ProposalService,
    llm: LLMPort,
    *,
    scheduler: Scheduler | None = None,
    publisher: PublisherPort | None = None,
    export_dir: Path | None = None,
) -> PromotionContainer:
    export_dir = export_dir or settings.promotion_export_dir
    scheduler = scheduler or ThreadingScheduler()
    store = SheetPostStore(
        spreadsheet.worksheet(settings.promotion_plans_tab),
        spreadsheet.worksheet(settings.promotion_posts_tab),
    )
    planning = PlanningService(
        store,
        llm,
        proposals,
        form_url=settings.registration_form_url,
        prefill_field=settings.registration_form_prefill_field,
        poster=PillowPoster() if settings.promotion_posters else None,
        poster_dir=export_dir / "posters",
    )
    publishing = PublishingService(
        store,
        publisher or build_publisher(settings, export_dir),
        scheduler,
        poster_path=planning.poster_path,
    )
    strategy = StrategyService(
        store,
        SheetSignupSource(spreadsheet.worksheet(settings.participants_tab)),
        llm,
        proposals,
        planning,
        publishing,
    )
    proposals.register(PUBLISH_KIND, publishing.execute)
    proposals.register(ADJUST_KIND, strategy.execute)
    return PromotionContainer(settings, planning, publishing, strategy, scheduler, store)
