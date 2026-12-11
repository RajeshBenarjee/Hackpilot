"""Scoring through one-time links, progress, and the fake-mode judge simulation."""

import threading
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from hackpilot.judging.domain import TIMEZONE, Score, simulated_scores, validate
from hackpilot.judging.domain.simulation import style_of, submission_delay
from hackpilot.judging.ports import JudgingData, JudgingStore, ScoreLink, SimulationData
from hackpilot.judging.services.panels import token_hash


class LinkError(Exception):
    """Unknown, used or expired scoring link (message is safe to show)."""


class ScoringService:
    def __init__(
        self,
        store: JudgingStore,
        data: JudgingData,
        clock: Callable[[], datetime] = lambda: datetime.now(TIMEZONE),
    ) -> None:
        self._store = store
        self._data = data
        self._clock = clock
        self._lock = threading.Lock()

    def _valid_link(self, token: str) -> ScoreLink:
        link = self._store.find_link(token_hash(token))
        if link is None:
            raise LinkError("This scoring link is not valid.")
        if link.used_at is not None:
            raise LinkError(
                "This scoring link was already used. Ask an organizer to correct a score."
            )
        if self._clock() > link.expires_at:
            raise LinkError("This scoring link has expired.")
        return link

    def form(self, token: str) -> dict[str, str]:
        link = self._valid_link(token)
        judges = {j.judge_id: j.name for j in self._data.judges()}
        teams = {t.team_id: t for t in self._data.teams()}
        team = teams.get(link.team_id)
        return {
            "judge": judges.get(link.judge_id, link.judge_id),
            "team": team.name if team else link.team_id,
            "track": team.track if team else "",
        }

    def submit(self, token: str, criteria: Mapping[str, object], comment: str = "") -> Score:
        with self._lock:
            link = self._valid_link(token)
            return self._record(link, validate(criteria), comment)

    def _record(
        self, link: ScoreLink, criteria: dict[str, int], comment: str, at: datetime | None = None
    ) -> Score:
        now = at or self._clock()
        score = Score(link.judge_id, link.team_id, criteria, comment[:500], now)
        self._store.add_score(score, now)
        self._store.mark_used(link.token_hash, now)
        return score

    def progress(self) -> dict[str, Any]:
        links = self._store.links()
        done = Counter(link.judge_id for link in links if link.used_at is not None)
        total = Counter(link.judge_id for link in links)
        return {
            "expected": len(links),
            "submitted": sum(done.values()),
            "judges": [
                {"judge_id": j, "submitted": done[j], "expected": total[j]} for j in sorted(total)
            ],
        }

    def record_simulated(
        self, link: ScoreLink, criteria: dict[str, int], at: datetime | None = None
    ) -> Score:
        with self._lock:
            return self._record(link, criteria, "simulated judge", at)


class SimulationService:
    """Fake mode: every judge with an unused link scores (harsh/lenient styles)."""

    def __init__(self, store: JudgingStore, scoring: ScoringService, data: SimulationData) -> None:
        self._store = store
        self._scoring = scoring
        self._data = data

    def run(self) -> int:
        styles = self._data.styles()
        strengths = self._data.strengths()
        plan = self._store.load_plan()
        count = 0
        for link in self._store.links():
            if link.used_at is not None:
                continue
            criteria = simulated_scores(
                link.judge_id,
                link.team_id,
                strengths.get(link.team_id, 6.0),
                style_of(styles, link.judge_id),
            )
            slot = plan.slot_of(link.team_id) if plan else None
            at = slot.end + submission_delay(link.judge_id, link.team_id) if slot else None
            self._scoring.record_simulated(link, criteria, at)
            count += 1
        return count
