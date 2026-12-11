"""Leaderboards (computed live) and publishing results (a Proposal)."""

import csv
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from hackpilot.core.ports import Notifier
from hackpilot.core.proposals import Proposal, ProposalService, ProposalStatus
from hackpilot.judging.domain import CRITERIA, Standing, judge_profiles, standings
from hackpilot.judging.domain.awards import awards
from hackpilot.judging.domain.messages import results_summary
from hackpilot.judging.domain.scoring import tie_action_items
from hackpilot.judging.ports import JudgingData, JudgingStore

RESULTS_KIND = "judging.publish_results"


class ResultsService:
    def __init__(
        self,
        data: JudgingData,
        store: JudgingStore,
        proposals: ProposalService,
        notifier: Notifier,
        *,
        export_dir: Path,
        main_criterion: str = CRITERIA[0],
    ) -> None:
        self._data = data
        self._store = store
        self._proposals = proposals
        self._notifier = notifier
        self._export_dir = export_dir
        self._main = main_criterion

    def leaderboard(self, track: str | None = None) -> list[Standing]:
        return standings(
            self._store.scores(), self._data.teams(), track=track, main_criterion=self._main
        )

    def action_items(self) -> list[str]:
        """Ranks still shared after every tie-break (organizers must decide)."""
        return tie_action_items(self.leaderboard())

    def tracks(self) -> list[str]:
        return sorted({t.track for t in self._data.teams() if t.track})

    def judges(self) -> list[dict[str, Any]]:
        return judge_profiles(self._store.scores())

    def released(self) -> bool:
        """Results were published (an approved publish proposal ran)."""
        return any(
            p.kind == RESULTS_KIND and p.status is ProposalStatus.EXECUTED
            for p in self._proposals.find()
        )

    def propose(self) -> Proposal:
        rows = awards(self.leaderboard())
        links = self._store.links()
        missing = sum(1 for link in links if link.used_at is None)
        summary = results_summary(rows) + (
            f"\nWARNING: {missing} of {len(links)} scores still missing." if missing else ""
        )
        for item in tie_action_items([s for s, _ in rows]):
            summary += f"\nACTION: {item}"
        payload = {"standings": [_standing_dict(s) | {"award": a} for s, a in rows]}
        return self._proposals.propose(RESULTS_KIND, "Publish judging results", payload, summary)

    def execute(self, payload: Mapping[str, Any]) -> str:
        rows = [(_standing(r), r["award"]) for r in payload["standings"]]
        self._store.save_leaderboard(rows)
        self._export(rows)
        self._notifier.notify_organizer(results_summary(rows))
        winners = sum(1 for _, a in rows if a)
        return f"Leaderboard saved ({len(rows)} teams, {winners} awards)"

    def _export(self, rows: list[tuple[Standing, str]]) -> None:
        self._export_dir.mkdir(parents=True, exist_ok=True)
        with (self._export_dir / "leaderboard.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(
                [
                    "rank",
                    "team_id",
                    "team_name",
                    "track",
                    "score",
                    "raw",
                    "tied",
                    "tie_break",
                    "award",
                ]
            )
            for s, award in rows:
                writer.writerow(
                    [
                        s.rank,
                        s.team_id,
                        s.team_name,
                        s.track,
                        repr(s.normalized),
                        f"{s.raw:.2f}",
                        "yes" if s.tied else "",
                        s.tie_break,
                        award,
                    ]
                )
        lines = [
            "# Leaderboard",
            "",
            "| Rank | Team | Track | Score (z) | Raw | Tie-break | Award |",
            "|---:|---|---|---:|---:|---|---|",
        ]
        for s, award in rows:
            rank = f"{s.rank}=" if s.tied else str(s.rank)
            lines.append(
                f"| {rank} | {s.team_name} ({s.team_id}) | {s.track} | {s.normalized:.3f} | "
                f"{s.raw:.2f} | {s.tie_break} | {award} |"
            )
        (self._export_dir / "leaderboard.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _standing_dict(s: Standing) -> dict[str, Any]:
    return {
        "rank": s.rank,
        "team_id": s.team_id,
        "team_name": s.team_name,
        "track": s.track,
        "normalized": s.normalized,
        "raw": s.raw,
        "judges": s.judges,
        "tied": s.tied,
        "tie_break": s.tie_break,
    }


def _standing(r: Mapping[str, Any]) -> Standing:
    return Standing(
        int(r["rank"]),
        r["team_id"],
        r["team_name"],
        r["track"],
        float(r["normalized"]),
        float(r["raw"]),
        int(r["judges"]),
        bool(r["tied"]),
        str(r.get("tie_break", "")),
    )
