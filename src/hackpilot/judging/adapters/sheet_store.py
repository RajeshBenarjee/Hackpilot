"""Judging data in the Google Sheet (or the in-memory one in fake mode)."""

import json
from collections import defaultdict
from datetime import datetime
from typing import Any

from hackpilot.core.sheets.leaderboard_tab import LEADERBOARD_COLUMNS
from hackpilot.core.sheets.participants_tab import PARTICIPANT_LEADER_ROLE
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.judging.domain import (
    CRITERIA,
    Judge,
    JudgeStyle,
    JudgingPlan,
    JudgingTeam,
    Score,
    Standing,
)
from hackpilot.judging.domain.serialize import plan_from_dict, plan_to_dict
from hackpilot.judging.ports import JudgingData, JudgingStore, ScoreLink, SimulationData

JUDGE_COLUMNS = ("judge_id", "name", "email", "college", "expertise_tracks", "max_teams")
SCHEDULE_COLUMNS = ("room", "start", "end", "team_id", "team_name", "track", "judges")
LINK_COLUMNS = ("token_hash", "judge_id", "team_id", "expires_at", "used_at")
SCORE_COLUMNS = ("judge_id", "team_id", *CRITERIA, "total", "comment", "submitted_at")
PLAN_COLUMNS = ("saved_at", "plan_json")


def _int(text: str, default: int) -> int:
    try:
        return int(float(text))
    except ValueError:
        return default


class SheetJudgingData(JudgingData):
    def __init__(self, judges: Worksheet, teams: Worksheet, participants: Worksheet) -> None:
        self._judges = SheetTable(judges, JUDGE_COLUMNS)
        self._teams = SheetTable(teams, ())
        self._participants = SheetTable(participants, ())

    def judges(self) -> list[Judge]:
        return [
            Judge(
                r["judge_id"],
                r.get("name", ""),
                r.get("email", ""),
                r.get("college", ""),
                tuple(t.strip() for t in r.get("expertise_tracks", "").split(";") if t.strip()),
                _int(r.get("max_teams", ""), 10),
            )
            for r in self._judges.records()
            if r.get("judge_id")
        ]

    def teams(self) -> list[JudgingTeam]:
        return [
            JudgingTeam(r["team_id"], r.get("name", ""), r.get("track", ""), r.get("college", ""))
            for r in self._teams.records()
            if r.get("team_id")
        ]

    def leader_contacts(self) -> dict[str, tuple[str, str]]:
        found: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for r in self._participants.records():
            if r.get("role") == PARTICIPANT_LEADER_ROLE and r.get("team_id"):
                found[r["team_id"]].append((r.get("name", ""), r.get("email", "")))
        return {team: rows[0] for team, rows in found.items() if len(rows) == 1}


class SheetJudgingStore(JudgingStore):
    def __init__(
        self,
        plans: Worksheet,
        schedule: Worksheet,
        links: Worksheet,
        scores: Worksheet,
        leaderboard: Worksheet,
    ) -> None:
        self._plans = SheetTable(plans, PLAN_COLUMNS)
        self._schedule = SheetTable(schedule, SCHEDULE_COLUMNS)
        self._links = SheetTable(links, LINK_COLUMNS)
        self._scores = SheetTable(scores, SCORE_COLUMNS)
        self._leaderboard = SheetTable(leaderboard, LEADERBOARD_COLUMNS)

    def save_plan(
        self, plan: JudgingPlan, teams: dict[str, JudgingTeam], judges: dict[str, Judge]
    ) -> None:
        rows = []
        for slot in plan.slots:
            panel = plan.panel_of(slot.team_id)
            team = teams.get(slot.team_id)
            rows.append(
                {
                    "room": slot.room,
                    "start": slot.start.strftime("%Y-%m-%d %H:%M"),
                    "end": slot.end.strftime("%H:%M"),
                    "team_id": slot.team_id,
                    "team_name": team.name if team else "",
                    "track": team.track if team else "",
                    "judges": "; ".join(
                        judges[j].name if j in judges else j
                        for j in (panel.judge_ids if panel else ())
                    ),
                }
            )
        self._schedule.ensure_header()
        self._schedule.replace_all(rows)
        self._plans.append(
            [
                {
                    "saved_at": datetime.now().astimezone().isoformat(),
                    "plan_json": json.dumps(plan_to_dict(plan)),
                }
            ]
        )

    def load_plan(self) -> JudgingPlan | None:
        rows = [r for r in self._plans.records() if r.get("plan_json")]
        if not rows:
            return None
        data: dict[str, Any] = json.loads(rows[-1]["plan_json"])
        return plan_from_dict(data)

    def add_links(self, links: list[ScoreLink]) -> None:
        self._links.append(
            [
                {
                    "token_hash": link.token_hash,
                    "judge_id": link.judge_id,
                    "team_id": link.team_id,
                    "expires_at": link.expires_at.isoformat(),
                    "used_at": "",
                }
                for link in links
            ]
        )

    @staticmethod
    def _link(r: dict[str, str]) -> ScoreLink:
        return ScoreLink(
            r["token_hash"],
            r.get("judge_id", ""),
            r.get("team_id", ""),
            datetime.fromisoformat(r["expires_at"]),
            datetime.fromisoformat(r["used_at"]) if r.get("used_at") else None,
        )

    def find_link(self, token_hash: str) -> ScoreLink | None:
        for r in self._links.records():
            if r.get("token_hash") == token_hash:
                return self._link(r)
        return None

    def mark_used(self, token_hash: str, at: datetime) -> None:
        header = self._links.header()
        for number, r in self._links.rows():
            if r.get("token_hash") == token_hash:
                self._links.update_cells(number, header, {"used_at": at.isoformat()})
                return

    def links(self) -> list[ScoreLink]:
        return [self._link(r) for r in self._links.records() if r.get("token_hash")]

    def add_score(self, score: Score, at: datetime) -> None:
        record = {
            "judge_id": score.judge_id,
            "team_id": score.team_id,
            "total": f"{score.total:.2f}",
            "comment": score.comment,
            "submitted_at": at.isoformat(),
        }
        record |= {name: str(value) for name, value in score.criteria.items()}
        self._scores.append([record])

    def scores(self) -> list[Score]:
        found = []
        for r in self._scores.records():
            if not r.get("judge_id"):
                continue
            criteria = {name: _int(r.get(name, ""), 0) for name in CRITERIA if r.get(name)}
            at = r.get("submitted_at", "")
            found.append(
                Score(
                    r["judge_id"],
                    r.get("team_id", ""),
                    criteria,
                    r.get("comment", ""),
                    datetime.fromisoformat(at) if at else None,
                )
            )
        return found

    def save_leaderboard(self, rows: list[tuple[Standing, str]]) -> None:
        self._leaderboard.ensure_header()
        self._leaderboard.replace_all(
            [
                {
                    "rank": str(s.rank),
                    "team_id": s.team_id,
                    "team_name": s.team_name,
                    "track": s.track,
                    "score": repr(s.normalized),
                    "raw_score": f"{s.raw:.2f}",
                    "tied": "yes" if s.tied else "no",
                    "award": award,
                    "tie_break": s.tie_break,
                }
                for s, award in rows
            ]
        )


class SheetSimulationData(SimulationData):
    def __init__(self, styles: Worksheet, strengths: Worksheet) -> None:
        self._styles = SheetTable(styles, ())
        self._strengths = SheetTable(strengths, ())

    def styles(self) -> dict[str, JudgeStyle]:
        return {
            r["judge_id"]: JudgeStyle(
                r.get("style", "neutral"), float(r.get("bias") or 0), float(r.get("noise") or 0)
            )
            for r in self._styles.records()
            if r.get("judge_id")
        }

    def strengths(self) -> dict[str, float]:
        return {
            r["team_id"]: float(r.get("strength") or 0)
            for r in self._strengths.records()
            if r.get("team_id")
        }
