"""Post-event composition."""

from dataclasses import dataclass
from pathlib import Path

from hackpilot.core.config import Mode
from hackpilot.core.llm import LLMPort
from hackpilot.core.mail import Mailer
from hackpilot.core.ports import Scheduler
from hackpilot.core.proposals import ProposalService
from hackpilot.core.sheets.csv_seed import seed_tab_from_csv
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.core.threading_scheduler import ThreadingScheduler
from hackpilot.postevent.adapters.pdf import FpdfCertificate, FpdfReport
from hackpilot.postevent.adapters.sheet_data import SheetPostEventData
from hackpilot.postevent.config import PostEventSettings
from hackpilot.postevent.services import (
    CERTIFICATES_KIND,
    REMINDERS_KIND,
    CertificateService,
    FeedbackService,
    PurgeService,
    ReportService,
)


@dataclass(frozen=True)
class PostEventContainer:
    settings: PostEventSettings
    certificates: CertificateService
    feedback: FeedbackService
    report: ReportService
    purge: PurgeService
    scheduler: Scheduler

    def close(self) -> None:
        self.scheduler.shutdown()


def build_postevent(
    settings: PostEventSettings,
    spreadsheet: Spreadsheet,
    proposals: ProposalService,
    *,
    mailer: Mailer,
    llm: LLMPort | None = None,
    scheduler: Scheduler | None = None,
    export_dir: Path | None = None,
) -> PostEventContainer:
    tab = spreadsheet.worksheet
    if settings.mode is Mode.FAKE:
        seed_tab_from_csv(
            tab(settings.feedback_tab), settings.synthetic_dir / "feedback_responses.csv"
        )
    data = SheetPostEventData(
        tab(settings.participants_tab),
        tab(settings.teams_tab),
        tab(settings.leaderboard_tab),
        tab(settings.feedback_tab),
        tab(settings.google_worksheet_name),
    )
    out = export_dir or settings.postevent_export_dir
    scheduler = scheduler or ThreadingScheduler()
    certificates = CertificateService(
        data,
        proposals,
        mailer,
        FpdfCertificate(settings.event_name, settings.event_dates, settings.certificate_signatory),
        scheduler,
        event_name=settings.event_name,
        feedback_link=settings.feedback_form_url,
        reminder_hours=settings.feedback_reminder_hours,
        output_dir=out / "certificates",
    )
    # Fake mode keeps the deterministic template summary (FakeLLM is not a summariser).
    feedback = FeedbackService(data, llm if settings.mode is Mode.LIVE else None)
    report = ReportService(
        data, feedback, proposals, FpdfReport(), event_name=settings.event_name, output_dir=out
    )
    proposals.register(CERTIFICATES_KIND, certificates.execute)
    proposals.register(REMINDERS_KIND, certificates.execute_reminders)
    return PostEventContainer(
        settings, certificates, feedback, report, PurgeService(proposals), scheduler
    )
