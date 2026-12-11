"""Judging plan <-> JSON-safe dict (proposal payload and the Sheet)."""

from datetime import datetime
from typing import Any

from hackpilot.judging.domain.entities import JudgingPlan, Panel, Slot


def plan_to_dict(plan: JudgingPlan) -> dict[str, Any]:
    return {
        "panels": [
            {"room": p.room, "judge_ids": list(p.judge_ids), "team_ids": list(p.team_ids)}
            for p in plan.panels
        ],
        "slots": [[s.team_id, s.room, s.start.isoformat(), s.end.isoformat()] for s in plan.slots],
        "conflicts_avoided": [list(pair) for pair in plan.conflicts_avoided],
    }


def plan_from_dict(data: dict[str, Any]) -> JudgingPlan:
    return JudgingPlan(
        tuple(
            Panel(p["room"], tuple(p["judge_ids"]), tuple(p["team_ids"])) for p in data["panels"]
        ),
        tuple(
            Slot(t, room, datetime.fromisoformat(a), datetime.fromisoformat(b))
            for t, room, a, b in data["slots"]
        ),
        tuple((j, t) for j, t in data.get("conflicts_avoided", [])),
    )
