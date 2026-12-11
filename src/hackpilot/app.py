"""Composition root: the only module that imports every feature.

One spreadsheet (in-memory in fake mode, the Google Sheet in live mode), one
event bus and one proposal service are shared by all features. Features talk
only through those: registration writes team leaders into the ``Leaders`` tab
and arrival calls whoever is in it.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from hackpilot.arrival.adapters.google_sheet_repository import GoogleSheetRepository
from hackpilot.arrival.api.invite_routes import router as invite_router
from hackpilot.arrival.api.routes import router as arrival_router
from hackpilot.arrival.api.talk_routes import router as talk_router
from hackpilot.arrival.config import ArrivalSettings
from hackpilot.arrival.container import Container as ArrivalContainer
from hackpilot.arrival.container import build_container as build_arrival
from hackpilot.arrival.services.invites import INVITE_KIND
from hackpilot.core.api_auth import OrganizerVerifier, SignedIn
from hackpilot.core.auth.setup import build_web_auth
from hackpilot.core.auth.web import WebAuth
from hackpilot.core.auth.web import router as auth_router
from hackpilot.core.config import Mode
from hackpilot.core.events import EventBus, InMemoryEventBus
from hackpilot.core.live import LiveFeed
from hackpilot.core.live import router as live_router
from hackpilot.core.mail import Mailer
from hackpilot.core.paths import ARTIFACTS_DIR, SYNTHETIC_DIR
from hackpilot.core.ports import Scheduler
from hackpilot.core.proposals import ProposalService
from hackpilot.core.proposals.api import router as proposals_router
from hackpilot.core.proposals.kinds import PURGE_RAW_REGISTRATIONS
from hackpilot.core.proposals.sheet import SheetAuditLog, SheetProposalRepository
from hackpilot.core.sheets.leaders_tab import LEADERS_COLUMNS, OWNER_COLUMN
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.wiring import build_llm, build_mailer, open_spreadsheet
from hackpilot.dashboard.config import DashboardSettings
from hackpilot.judging.api.routes import judge_router as judging_me_router
from hackpilot.judging.api.routes import public_router as judging_public_router
from hackpilot.judging.api.routes import router as judging_router
from hackpilot.judging.config import JudgingSettings
from hackpilot.judging.container import JudgingContainer, build_judging
from hackpilot.logistics.api.routes import router as logistics_router
from hackpilot.logistics.config import LogisticsSettings
from hackpilot.logistics.container import LogisticsContainer, build_logistics
from hackpilot.postevent.api.routes import router as postevent_router
from hackpilot.postevent.config import PostEventSettings
from hackpilot.postevent.container import PostEventContainer, build_postevent
from hackpilot.promotion.api.routes import router as promotion_router
from hackpilot.promotion.config import PromotionSettings
from hackpilot.promotion.container import PromotionContainer, build_promotion
from hackpilot.registration.api.routes import analytics_router
from hackpilot.registration.api.routes import router as registration_router
from hackpilot.registration.config import RegistrationSettings
from hackpilot.registration.container import RegistrationContainer, build_registration


class AppSettings(
    ArrivalSettings,
    RegistrationSettings,
    PromotionSettings,
    LogisticsSettings,
    JudgingSettings,
    PostEventSettings,
    DashboardSettings,
):
    """Every feature's settings, read from one ``.env``."""


def load_app_settings() -> AppSettings:
    return AppSettings()


@dataclass(frozen=True)
class HackPilot:
    settings: AppSettings
    spreadsheet: Spreadsheet
    events: EventBus
    proposals: ProposalService
    arrival: ArrivalContainer
    registration: RegistrationContainer
    promotion: PromotionContainer
    logistics: LogisticsContainer
    judging: JudgingContainer
    postevent: PostEventContainer
    mailer: Mailer
    auth: WebAuth
    live: LiveFeed


def build_hackpilot(
    settings: AppSettings,
    *,
    spreadsheet: Spreadsheet | None = None,
    events: EventBus | None = None,
    promotion_scheduler: Scheduler | None = None,
    promotion_export_dir: Path | None = None,
    postevent_scheduler: Scheduler | None = None,
    mailer: Mailer | None = None,
    artifacts_dir: Path | None = None,
    **arrival_overrides: Any,
) -> HackPilot:
    """Wire every feature. ``arrival_overrides`` go to arrival's ``build_container``
    (e.g. ``notifier=``, ``scheduler=`` in tests)."""
    spreadsheet = spreadsheet or open_spreadsheet(settings)
    events = events or InMemoryEventBus()

    leaders_tab = spreadsheet.worksheet(settings.google_worksheet_name)
    # Arrival needs the header; the ownership column guards rows people typed in.
    SheetTable(leaders_tab, (*LEADERS_COLUMNS, OWNER_COLUMN)).ensure_header()

    proposals = ProposalService(
        SheetProposalRepository(spreadsheet.worksheet(settings.proposals_tab)),
        SheetAuditLog(spreadsheet.worksheet(settings.audit_log_tab)),
        auto_approve=settings.auto_approve,
        events=events,
    )
    arrival = build_arrival(
        settings,
        repository=GoogleSheetRepository(leaders_tab),
        events=events,
        **arrival_overrides,
    )
    proposals.register(INVITE_KIND, arrival.invites.execute)
    registration = build_registration(settings, spreadsheet, events=events)
    proposals.register(PURGE_RAW_REGISTRATIONS, registration.registrations.purge_raw)
    llm = build_llm(settings)
    promotion = build_promotion(
        settings,
        spreadsheet,
        proposals,
        llm,
        scheduler=promotion_scheduler,
        export_dir=promotion_export_dir,
    )
    # One outbox for every feature's email (fake mode: .eml files under artifacts/outbox).
    # ``artifacts_dir`` (tests, the demo) redirects every generated file.
    mailer = mailer or build_mailer(settings, (artifacts_dir or ARTIFACTS_DIR) / "outbox")
    logistics = build_logistics(
        settings,
        spreadsheet,
        proposals,
        mailer=mailer,
        notifier=arrival.notifier,
        events=events,
        export_dir=artifacts_dir / "logistics" if artifacts_dir else None,
    )
    judging = build_judging(
        settings,
        spreadsheet,
        proposals,
        mailer=mailer,
        notifier=arrival.notifier,
        export_dir=artifacts_dir / "judging" if artifacts_dir else None,
    )
    postevent = build_postevent(
        settings,
        spreadsheet,
        proposals,
        mailer=mailer,
        llm=llm,
        scheduler=postevent_scheduler,
        export_dir=artifacts_dir / "postevent" if artifacts_dir else None,
    )
    auth = build_web_auth(
        settings, spreadsheet.worksheet(settings.users_tab), SYNTHETIC_DIR / "users.csv"
    )

    def station_of(row_id: str) -> str:
        try:
            return arrival.repository.get(row_id).station
        except Exception:  # unknown row or Sheet error: the message goes to admins only
            return ""

    live = LiveFeed(station_of)
    live.attach(events)
    return HackPilot(
        settings,
        spreadsheet,
        events,
        proposals,
        arrival,
        registration,
        promotion,
        logistics,
        judging,
        postevent,
        mailer,
        auth,
        live,
    )


class SettingsOut(BaseModel):
    """Read-only view for the portal's Settings page (no secrets)."""

    mode: str
    auto_approve: bool
    call_channel: str
    event_name: str
    event_dates: str
    judging_rooms: list[str]
    judges_per_room: int
    judging_main_criterion: str
    email: str  # "outbox" (fake) or "smtp"
    google_sheet: bool
    telegram: bool
    llm: bool
    sign_in: bool
    web_base_url: str


def settings_view(settings: AppSettings, auth: WebAuth) -> SettingsOut:
    fake = settings.mode is Mode.FAKE
    return SettingsOut(
        mode=settings.mode.value,
        auto_approve=settings.auto_approve,
        call_channel=settings.call_channel.value,
        event_name=settings.event_name,
        event_dates=settings.event_dates,
        judging_rooms=list(settings.judging_rooms),
        judges_per_room=settings.judges_per_room,
        judging_main_criterion=settings.judging_main_criterion,
        email="outbox" if fake else "smtp",
        google_sheet=bool(settings.google_sheet_id) and not fake,
        telegram=settings.telegram_bot_token is not None and not fake,
        llm=settings.nvidia_api_key is not None and not fake,
        sign_in=auth.codec is not None,
        web_base_url=settings.web_base_url,
    )


def create_app(hackpilot: HackPilot) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        hackpilot.arrival.start_background()
        hackpilot.promotion.start()
        hackpilot.registration.start()
        try:
            yield
        finally:
            hackpilot.registration.close()
            hackpilot.postevent.close()
            hackpilot.promotion.close()
            hackpilot.arrival.close()

    settings = hackpilot.settings
    app = FastAPI(title="HackPilot", lifespan=lifespan)
    app.state.container = hackpilot.arrival  # arrival routes read this name
    app.state.registration = hackpilot.registration
    app.state.proposals = hackpilot.proposals
    app.state.promotion = hackpilot.promotion
    app.state.logistics = hackpilot.logistics
    app.state.judging = hackpilot.judging
    app.state.postevent = hackpilot.postevent
    app.state.auth = hackpilot.auth
    app.state.live = hackpilot.live
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Organizer-Key", "Authorization"],
    )

    settings_router = APIRouter(tags=["settings"], dependencies=[SignedIn])

    @settings_router.get("/settings", summary="Mode, channels and event details (read-only)")
    def read_settings() -> SettingsOut:
        return settings_view(settings, hackpilot.auth)

    app.state.organizer_verifier = OrganizerVerifier(
        settings.organizer_api_key, allow_without_key=settings.mode is Mode.FAKE
    )
    for router in (
        arrival_router,
        talk_router,
        invite_router,
        registration_router,
        analytics_router,
        promotion_router,
        logistics_router,
        judging_router,
        judging_public_router,
        judging_me_router,
        postevent_router,
        proposals_router,
        auth_router,
        live_router,
        settings_router,
    ):
        app.include_router(router)
    return app
