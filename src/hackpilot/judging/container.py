"""Judging composition."""

from dataclasses import dataclass
from pathlib import Path

from hackpilot.core.catalog import load_abbreviations, load_entries
from hackpilot.core.config import Mode
from hackpilot.core.mail import Mailer
from hackpilot.core.matching import CanonicalMatcher
from hackpilot.core.ports import Notifier
from hackpilot.core.proposals import ProposalService
from hackpilot.core.sheets.csv_seed import seed_tab_from_csv
from hackpilot.core.sheets.spreadsheet import Spreadsheet
from hackpilot.judging.adapters.sheet_store import (
    SheetJudgingData,
    SheetJudgingStore,
    SheetSimulationData,
)
from hackpilot.judging.config import JudgingSettings
from hackpilot.judging.domain import CollegeNames
from hackpilot.judging.services import (
    PANELS_KIND,
    RESULTS_KIND,
    PanelService,
    ResultsService,
    ScoringService,
    SimulationService,
)

LOCAL_BASE_URL = "http://127.0.0.1:8000"


@dataclass(frozen=True)
class JudgingContainer:
    settings: JudgingSettings
    panels: PanelService
    scoring: ScoringService
    results: ResultsService
    simulation: SimulationService | None  # fake mode only


def _event_file(settings: JudgingSettings, name: str) -> Path | None:
    return settings.event_catalog_dir / name if settings.event_catalog_dir else None


def build_judging(
    settings: JudgingSettings,
    spreadsheet: Spreadsheet,
    proposals: ProposalService,
    *,
    mailer: Mailer,
    notifier: Notifier,
    export_dir: Path | None = None,
) -> JudgingContainer:
    tab = spreadsheet.worksheet
    fake = settings.mode is Mode.FAKE
    if fake:
        for name, file in (
            (settings.judges_tab, "judges.csv"),
            (settings.judge_styles_tab, "judge_styles.csv"),
            (settings.team_strengths_tab, "team_strengths.csv"),
        ):
            seed_tab_from_csv(tab(name), settings.synthetic_dir / file)
    data = SheetJudgingData(
        tab(settings.judges_tab), tab(settings.teams_tab), tab(settings.participants_tab)
    )
    store = SheetJudgingStore(
        tab(settings.judging_plans_tab),
        tab(settings.judging_schedule_tab),
        tab(settings.score_links_tab),
        tab(settings.scores_tab),
        tab(settings.leaderboard_tab),
    )
    export = export_dir or settings.judging_export_dir
    panels = PanelService(
        data,
        store,
        proposals,
        mailer,
        rooms=settings.judging_rooms,
        judges_per_room=settings.judges_per_room,
        start=settings.judging_start,
        slot_minutes=settings.slot_minutes,
        buffer_minutes=settings.buffer_minutes,
        # With the web portal, judges score in it; otherwise the API's own HTML form.
        link_base=settings.web_base_url or settings.public_base_url or LOCAL_BASE_URL,
        link_path="/judge/score/" if settings.web_base_url else "/judging/score/",
        link_ttl_hours=settings.score_link_ttl_hours,
        event_name=settings.event_name,
        export_dir=export,
        time_limit_seconds=settings.judging_time_limit_seconds,
        colleges=CollegeNames(
            CanonicalMatcher(
                load_entries(
                    settings.catalog_dir / "colleges.csv", _event_file(settings, "colleges.csv")
                ),
                settings.fuzzy_match_threshold,
                abbreviations=load_abbreviations(
                    settings.catalog_dir / "abbreviations.csv",
                    _event_file(settings, "abbreviations.csv"),
                ),
            )
        ),
    )
    scoring = ScoringService(store, data)
    results = ResultsService(
        data,
        store,
        proposals,
        notifier,
        export_dir=export,
        main_criterion=settings.judging_main_criterion,
    )
    simulation = (
        SimulationService(
            store,
            scoring,
            SheetSimulationData(tab(settings.judge_styles_tab), tab(settings.team_strengths_tab)),
        )
        if fake
        else None
    )
    proposals.register(PANELS_KIND, panels.execute)
    proposals.register(RESULTS_KIND, results.execute)
    return JudgingContainer(settings, panels, scoring, results, simulation)
