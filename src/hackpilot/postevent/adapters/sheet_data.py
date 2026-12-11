"""Post-event inputs from the shared tabs (contracts in ``hackpilot.core.sheets``)."""

from collections import Counter

from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.postevent.domain import Recipient
from hackpilot.postevent.ports import PostEventData


class SheetPostEventData(PostEventData):
    def __init__(
        self,
        participants: Worksheet,
        teams: Worksheet,
        leaderboard: Worksheet,
        feedback: Worksheet,
        leaders: Worksheet,
    ) -> None:
        self._participants = SheetTable(participants, ())
        self._teams = SheetTable(teams, ())
        self._leaderboard = SheetTable(leaderboard, ())
        self._feedback = SheetTable(feedback, ())
        self._leaders = SheetTable(leaders, ())

    def recipients(self) -> list[Recipient]:
        teams = {r["team_id"]: r for r in self._teams.records() if r.get("team_id")}
        board = {r["team_id"]: r for r in self.leaderboard()}
        found = []
        for r in self._participants.records():
            if not r.get("id"):
                continue
            team = teams.get(r.get("team_id", ""), {})
            result = board.get(r.get("team_id", ""), {})
            rank = result.get("rank", "")
            found.append(
                Recipient(
                    participant_id=r["id"],
                    name=r.get("name", ""),
                    email=r.get("email", ""),
                    team_id=r.get("team_id", ""),
                    team_name=team.get("name", ""),
                    track=team.get("track", "") or r.get("track", ""),
                    college=r.get("college", ""),
                    award=result.get("award", ""),
                    rank=int(rank) if rank.isdigit() else None,
                )
            )
        return found

    def feedback_rows(self) -> list[dict[str, str]]:
        return self._feedback.records()

    def leaderboard(self) -> list[dict[str, str]]:
        return [r for r in self._leaderboard.records() if r.get("team_id")]

    def registration_stats(self) -> dict[str, object]:
        people = [r for r in self._participants.records() if r.get("id")]
        return {
            "participants": len(people),
            "teams": sum(1 for r in self._teams.records() if r.get("team_id")),
            "colleges": len({r.get("college", "") for r in people if r.get("college")}),
            "sources": dict(Counter(r.get("source", "") or "unknown" for r in people)),
        }

    def arrival_statuses(self) -> dict[str, int]:
        return dict(
            Counter(
                r.get("status", "") or "PENDING" for r in self._leaders.records() if r.get("row_id")
            )
        )
