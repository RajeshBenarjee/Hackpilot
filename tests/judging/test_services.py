"""Panel, scoring, simulation and results services over the Sheet adapters."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from hackpilot.core.mail import OutboxMailer
from hackpilot.core.proposals import ProposalStatus
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
from hackpilot.core.sheets.table import SheetTable
from hackpilot.judging.adapters.sheet_store import (
    SheetJudgingData,
    SheetJudgingStore,
    SheetSimulationData,
)
from hackpilot.judging.domain import TIMEZONE
from hackpilot.judging.services import (
    PANELS_KIND,
    RESULTS_KIND,
    LinkError,
    PanelService,
    ResultsService,
    ScoringService,
    SimulationService,
)
from tests.fakes import RecordingNotifier
from tests.logistics.helpers import proposals

NOW = datetime(2026, 12, 21, 9, tzinfo=TIMEZONE)
SCORES = {"innovation": 8, "technical": 7, "impact": 9, "presentation": 8}


class Setup:
    def __init__(self, tmp_path: Path) -> None:
        sheet = InMemorySpreadsheet()
        SheetTable(
            sheet.worksheet("Judges"),
            ("judge_id", "name", "email", "college", "expertise_tracks", "max_teams"),
        ).append(
            [
                {
                    "judge_id": "J1",
                    "name": "Dr One",
                    "email": "j1@example.org",
                    "college": "IITH",
                    "expertise_tracks": "AI; Web",
                    "max_teams": "5",
                },
                {
                    "judge_id": "J2",
                    "name": "Dr Two",
                    "email": "j2@example.org",
                    "college": "",
                    "expertise_tracks": "AI",
                    "max_teams": "x",
                },
                {"judge_id": "", "name": "blank"},
            ]
        )
        SheetTable(sheet.worksheet("Teams"), ("team_id", "name", "track", "college")).append(
            [
                {"team_id": "T1", "name": "One", "track": "AI", "college": "CBIT"},
                {"team_id": "T2", "name": "Two", "track": "Web", "college": "VIT"},
            ]
        )
        SheetTable(
            sheet.worksheet("Participants"), ("id", "name", "email", "team_id", "role")
        ).append(
            [
                {
                    "id": "P1",
                    "name": "Asha Rao",
                    "email": "asha@example.org",
                    "team_id": "T1",
                    "role": "leader",
                },
                {
                    "id": "P2",
                    "name": "Ravi",
                    "email": "ravi@example.org",
                    "team_id": "T2",
                    "role": "member",
                },
            ]
        )
        SheetTable(sheet.worksheet("Styles"), ("judge_id", "style", "bias", "noise")).append(
            [{"judge_id": "J1", "style": "harsh", "bias": "-2", "noise": "0"}]
        )
        SheetTable(sheet.worksheet("Strengths"), ("team_id", "strength")).append(
            [{"team_id": "T1", "strength": "8"}, {"team_id": "T2", "strength": "6"}]
        )
        tab = sheet.worksheet
        self.sheet = sheet
        self.data = SheetJudgingData(tab("Judges"), tab("Teams"), tab("Participants"))
        self.store = SheetJudgingStore(
            tab("Plans"), tab("Schedule"), tab("Links"), tab("Scores"), tab("Board")
        )
        self.proposals = proposals()
        self.mailer = OutboxMailer(tmp_path / "outbox")
        self.now = NOW
        tokens = iter(f"tok{i}" for i in range(100))
        self.panels = PanelService(
            self.data,
            self.store,
            self.proposals,
            self.mailer,
            rooms=["Hall A"],
            judges_per_room=2,
            start=datetime(2026, 12, 21, 10, tzinfo=TIMEZONE),
            slot_minutes=15,
            buffer_minutes=5,
            link_base="http://local/",
            link_ttl_hours=2,
            event_name="HP",
            export_dir=tmp_path / "out",
            clock=lambda: self.now,
            new_token=lambda: next(tokens),
        )
        self.scoring = ScoringService(self.store, self.data, clock=lambda: self.now)
        self.notifier = RecordingNotifier()
        self.results = ResultsService(
            self.data, self.store, self.proposals, self.notifier, export_dir=tmp_path / "out"
        )
        self.simulation = SimulationService(
            self.store, self.scoring, SheetSimulationData(tab("Styles"), tab("Strengths"))
        )
        self.proposals.register(PANELS_KIND, self.panels.execute)
        self.proposals.register(RESULTS_KIND, self.results.execute)
        self.tmp = tmp_path


def test_full_judging_cycle(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    assert [j.max_teams for j in s.data.judges()] == [5, 10]
    assert s.data.leader_contacts() == {"T1": ("Asha Rao", "asha@example.org")}
    proposal = s.panels.propose()
    assert "2 teams in 1 rooms, Hall A: 2 teams; judging 10:00-10:35" in proposal.summary
    assert s.panels.current() is None
    done = s.proposals.approve(proposal.id, "organizer")
    assert done.result == "Saved 2 slots; issued 4 one-time links; sent 3 emails", done.error
    assert s.panels.current() is not None
    schedule = SheetTable(s.sheet.worksheet("Schedule"), ()).records()
    assert schedule[0]["judges"] == "Dr One; Dr Two" and schedule[0]["end"] == "10:15"
    assert (tmp_path / "out" / "schedule.csv").exists()
    body = next(e.body for e in s.mailer.sent if e.to == "j1@example.org")
    assert "http://local/judging/score/tok0" in body

    assert s.scoring.form("tok0") == {"judge": "Dr One", "team": "One", "track": "AI"}
    s.scoring.submit("tok0", SCORES, "great demo")
    with pytest.raises(LinkError, match="already used"):
        s.scoring.submit("tok0", SCORES)
    with pytest.raises(LinkError, match="not valid"):
        s.scoring.form("nope")
    s.now = NOW + timedelta(hours=3)
    with pytest.raises(LinkError, match="expired"):
        s.scoring.form("tok1")
    s.now = NOW
    assert s.scoring.progress()["submitted"] == 1

    warn = s.results.propose()
    assert "WARNING: 3 of 4 scores still missing" in warn.summary
    s.proposals.reject(warn.id, "organizer")
    assert s.simulation.run() == 3 and s.simulation.run() == 0
    stored = s.store.scores()
    assert len(stored) == 4 and stored[0].comment == "great demo"
    assert {p["judge_id"]: p["scored"] for p in s.results.judges()} == {"J1": 2, "J2": 2}
    board = s.results.leaderboard()
    assert [x.team_id for x in board] == ["T1", "T2"] and s.results.tracks() == ["AI", "Web"]
    publish = s.results.propose()
    assert "WARNING" not in publish.summary
    done = s.proposals.approve(publish.id, "organizer")
    assert done.status is ProposalStatus.EXECUTED and done.result.startswith(
        "Leaderboard saved (2 teams"
    )
    rows = SheetTable(s.sheet.worksheet("Board"), ()).records()
    assert rows[0]["award"] == "Winner" and rows[1]["award"] == "1st Runner-up"
    assert "Results published" in s.notifier.organizer[0]
    assert (
        (tmp_path / "out" / "leaderboard.md")
        .read_text(encoding="utf-8")
        .startswith("# Leaderboard")
    )


def test_empty_store(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    assert s.store.load_plan() is None and s.store.find_link("x") is None
    s.store.mark_used("missing", NOW)  # no-op
    assert s.results.leaderboard() == []
