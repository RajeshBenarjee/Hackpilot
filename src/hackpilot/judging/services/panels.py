"""Plan panels and slots (a Proposal); on approval issue one-time scoring links."""

import csv
import dataclasses
import hashlib
import secrets
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from hackpilot.core.mail import Email, Mailer, send_all
from hackpilot.core.proposals import Proposal, ProposalService
from hackpilot.judging.domain import TIMEZONE, CollegeNames, JudgingPlan, plan_panels
from hackpilot.judging.domain.messages import judge_email, leader_slot_email
from hackpilot.judging.domain.serialize import plan_from_dict, plan_to_dict
from hackpilot.judging.ports import JudgingData, JudgingStore, ScoreLink

PANELS_KIND = "judging.panels"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class PanelService:
    def __init__(
        self,
        data: JudgingData,
        store: JudgingStore,
        proposals: ProposalService,
        mailer: Mailer,
        *,
        rooms: Sequence[str],
        judges_per_room: int,
        start: datetime,
        slot_minutes: int,
        buffer_minutes: int,
        link_base: str,
        link_path: str = "/judging/score/",
        link_ttl_hours: float,
        event_name: str,
        export_dir: Path,
        time_limit_seconds: float = 4.0,
        colleges: CollegeNames | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(TIMEZONE),
        new_token: Callable[[], str] = lambda: secrets.token_urlsafe(18),
    ) -> None:
        self._data = data
        self._store = store
        self._proposals = proposals
        self._mailer = mailer
        self._rooms = list(rooms)
        self._per_room = judges_per_room
        self._start = start
        self._slot = slot_minutes
        self._buffer = buffer_minutes
        self._link_base = link_base.rstrip("/")
        self._link_path = link_path
        self._ttl = timedelta(hours=link_ttl_hours)
        self._event = event_name
        self._export_dir = export_dir
        self._time_limit = time_limit_seconds
        self._colleges = colleges or CollegeNames()
        self._clock = clock
        self._new_token = new_token

    def propose(self) -> Proposal:
        # Conflict of interest compares catalog names ("IIT-H" == "IIT Hyderabad").
        canonical = self._colleges.canonical
        teams = [dataclasses.replace(t, college=canonical(t.college)) for t in self._data.teams()]
        judges = [dataclasses.replace(j, college=canonical(j.college)) for j in self._data.judges()]
        plan = plan_panels(
            judges,
            teams,
            self._rooms,
            judges_per_room=self._per_room,
            start=self._start,
            slot_minutes=self._slot,
            buffer_minutes=self._buffer,
            time_limit_seconds=self._time_limit,
        )
        last = max(s.end for s in plan.slots) if plan.slots else self._start
        summary = (
            f"{len(teams)} teams in {len(plan.panels)} rooms, "
            + ", ".join(f"{p.room}: {len(p.team_ids)} teams" for p in plan.panels)
            + f"; judging {self._start:%H:%M}-{last:%H:%M}; "
            f"{len(plan.conflicts_avoided)} conflict-of-interest pairs kept apart. "
            "Approving emails judges their one-time scoring links and leaders their slot."
        )
        return self._proposals.propose(
            PANELS_KIND, "Judging panels and schedule", {"plan": plan_to_dict(plan)}, summary
        )

    def execute(self, payload: Mapping[str, Any]) -> str:
        plan = plan_from_dict(payload["plan"])
        teams = {t.team_id: t for t in self._data.teams()}
        judges = {j.judge_id: j for j in self._data.judges()}
        self._store.save_plan(plan, teams, judges)
        self._export(plan, teams)
        expires = self._clock() + self._ttl
        links: list[ScoreLink] = []
        emails: list[Email] = []
        for panel in plan.panels:
            for judge_id in panel.judge_ids:
                rows = []
                for team_id in panel.team_ids:
                    token = self._new_token()
                    links.append(ScoreLink(token_hash(token), judge_id, team_id, expires))
                    slot = plan.slot_of(team_id)
                    assert slot is not None
                    name = teams[team_id].name if team_id in teams else team_id
                    rows.append((slot, name, f"{self._link_base}{self._link_path}{token}"))
                judge = judges.get(judge_id)
                if judge is not None:
                    subject, body = judge_email(judge.name, panel.room, rows, self._event)
                    emails.append(Email(judge.email, subject, body, tag="judge-links"))
        self._store.add_links(links)
        leaders = self._data.leader_contacts()
        for slot in plan.slots:
            if slot.team_id in leaders:
                name, email = leaders[slot.team_id]
                team = teams[slot.team_id].name if slot.team_id in teams else slot.team_id
                subject, body = leader_slot_email(name, team, slot, self._event)
                emails.append(Email(email, subject, body, tag="judging-slot"))
        sent, failures = send_all(self._mailer, emails)
        result = (
            f"Saved {len(plan.slots)} slots; issued {len(links)} one-time links; sent {sent} emails"
        )
        return result + (f"; {len(failures)} emails failed" if failures else "")

    def current(self) -> JudgingPlan | None:
        return self._store.load_plan()

    def _export(self, plan: JudgingPlan, teams: Mapping[str, Any]) -> None:
        self._export_dir.mkdir(parents=True, exist_ok=True)
        with (self._export_dir / "schedule.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(["room", "start", "end", "team_id", "team_name", "judges"])
            for slot in sorted(plan.slots, key=lambda s: (s.room, s.start)):
                panel = plan.panel_of(slot.team_id)
                team = teams.get(slot.team_id)
                writer.writerow(
                    [
                        slot.room,
                        f"{slot.start:%H:%M}",
                        f"{slot.end:%H:%M}",
                        slot.team_id,
                        team.name if team else "",
                        " ".join(panel.judge_ids) if panel else "",
                    ]
                )
