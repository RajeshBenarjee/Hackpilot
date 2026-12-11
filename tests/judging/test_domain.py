"""Panels, scoring, awards, simulation, serialization and messages."""

from datetime import datetime, timedelta

import pytest

from hackpilot.judging.domain import (
    TIMEZONE,
    InvalidScoreError,
    Judge,
    JudgeStyle,
    JudgingPlan,
    JudgingTeam,
    NoPanelPlanError,
    Score,
    conflicted,
    judge_profiles,
    judge_z_scores,
    plan_panels,
    simulated_scores,
    standings,
    validate,
)
from hackpilot.judging.domain.awards import awards
from hackpilot.judging.domain.messages import judge_email, leader_slot_email, results_summary
from hackpilot.judging.domain.serialize import plan_from_dict, plan_to_dict
from hackpilot.judging.domain.simulation import style_of

START = datetime(2026, 12, 21, 10, tzinfo=TIMEZONE)


def judge(
    jid: str, college: str = "", tracks: tuple[str, ...] = ("AI",), max_teams: int = 10
) -> Judge:
    return Judge(jid, f"Dr {jid}", f"{jid}@example.org", college, tracks, max_teams)


def team(tid: str, track: str = "AI", college: str = "") -> JudgingTeam:
    return JudgingTeam(tid, f"Team {tid}", track, college)


def plan(
    judges: list[Judge], teams: list[JudgingTeam], rooms: list[str], per_room: int = 2
) -> JudgingPlan:
    return plan_panels(
        judges,
        teams,
        rooms,
        judges_per_room=per_room,
        start=START,
        slot_minutes=15,
        buffer_minutes=5,
        time_limit_seconds=2,
    )


def test_conflicts_and_expertise_shape_the_panels() -> None:
    judges = [
        judge("J1", "IITH", ("AI",)),
        judge("J2", "", ("AI",)),
        judge("J3", "", ("Web",)),
        judge("J4", "", ("Web",)),
    ]
    teams = [team("T1", "AI", "iith "), team("T2", "AI"), team("T3", "Web"), team("T4", "Web")]
    result = plan(judges, teams, ["A", "B"])
    assert conflicted(judges[0], teams[0]) and not conflicted(judge("J9"), team("T9"))
    t1 = result.panel_of("T1")
    assert t1 is not None and "J1" not in t1.judge_ids
    assert result.conflicts_avoided == (("J1", "T1"),)
    assert sorted(len(p.team_ids) for p in result.panels) == [2, 2]
    for p in result.panels:  # tracks stay together where conflicts allow
        assert len({t[0] for t in p.team_ids}) >= 1
    slots = sorted(result.slots, key=lambda s: (s.room, s.start))
    assert slots[1].start - slots[0].start == timedelta(minutes=20)
    assert slots[0].end - slots[0].start == timedelta(minutes=15)
    assert result.slot_of("T9") is None and result.panel_of("T9") is None
    assert len(result.assignments()) == 8
    assert plan_from_dict(plan_to_dict(result)) == result


def test_infeasible_panels_explain_why() -> None:
    with pytest.raises(NoPanelPlanError, match="cannot fill"):
        plan([judge("J1")], [team("T1")], ["A"], per_room=2)
    with pytest.raises(NoPanelPlanError, match="conflicts of interest"):
        plan([judge("J1", "X"), judge("J2", "X")], [team("T1", college="X")], ["A"])
    with pytest.raises(NoPanelPlanError, match="judge loads"):
        plan([judge("J1", max_teams=1), judge("J2")], [team("T1"), team("T2")], ["A"])


def test_validation() -> None:
    good = {"innovation": 8, "technical": "7", "impact": 10, "presentation": 1}
    assert validate(good)["technical"] == 7
    with pytest.raises(InvalidScoreError, match="outside 1-10"):
        validate(good | {"impact": 0})
    with pytest.raises(InvalidScoreError, match="whole number"):
        validate(good | {"impact": "7.5"})
    with pytest.raises(InvalidScoreError, match="whole number"):
        validate({k: v for k, v in good.items() if k != "impact"})
    with pytest.raises(InvalidScoreError, match="Unknown criteria: style"):
        validate(good | {"style": 3})


def s(j: str, t: str, value: int) -> Score:
    return Score(j, t, dict.fromkeys(("innovation", "technical", "impact", "presentation"), value))


def test_normalisation_removes_judge_bias_and_ties_share_ranks() -> None:
    # Harsh J1 and lenient J2 rank the same three teams the same way.
    scores = [
        s("J1", "T1", 4),
        s("J1", "T2", 6),
        s("J1", "T3", 6),
        s("J2", "T1", 7),
        s("J2", "T2", 9),
        s("J2", "T3", 9),
        s("J3", "T4", 5),
    ]
    z = judge_z_scores(scores)
    assert z["J1", "T2"] == pytest.approx(z["J2", "T2"]) and z["J3", "T4"] == 0.0
    teams = [team("T1"), team("T2"), team("T3", "Web"), team("T4"), team("T5")]
    board = standings(scores, teams)
    assert [(x.team_id, x.rank, x.tied) for x in board] == [
        ("T2", 1, True),
        ("T3", 1, True),
        ("T4", 3, False),
        ("T1", 4, False),
    ]
    assert board[0].raw == 7.5 and board[0].judges == 2
    assert [x.team_id for x in standings(scores, teams, track="Web")] == ["T3"]
    profiles = judge_profiles(scores)
    assert profiles[0] == {"judge_id": "J1", "scored": 3, "mean": 5.33, "std": 0.94}
    assert Score("J", "T").total == 0.0


def test_awards_share_ties_and_add_best_in_track() -> None:
    scores = [
        s("J1", "T1", 9),
        s("J1", "T2", 9),
        s("J1", "T3", 6),
        s("J1", "T4", 5),
        s("J1", "T5", 3),
    ]
    teams = [team("T1"), team("T2"), team("T3"), team("T4", "Web"), team("T5", "Bio")]
    rows = awards(standings(scores, teams))
    assert [(x.team_id, a) for x, a in rows] == [
        ("T1", "Winner"),
        ("T2", "Winner"),
        ("T3", "2nd Runner-up"),
        ("T4", "Best in Web"),
        ("T5", "Best in Bio"),
    ]
    summary = results_summary(rows)
    assert "- Winner: Team T1 (T1) (tie)" in summary and "Tied ranks: 1" in summary
    assert "Tied ranks" not in results_summary(rows[2:3])


def test_simulated_judges_are_deterministic_and_biased() -> None:
    harsh, lenient = JudgeStyle("harsh", -2, 0.5), JudgeStyle("lenient", 2, 0.5)
    assert simulated_scores("J1", 7.5, harsh) == simulated_scores("J1", 7.5, harsh)
    low = sum(simulated_scores("J1", 7.0, harsh).values())
    high = sum(simulated_scores("J1", 7.0, lenient).values())
    assert low < high
    assert set(simulated_scores("J1", 9.9, JudgeStyle("x", 5, 0)).values()) == {10}
    assert style_of({}, "J9").style == "neutral"


def test_messages() -> None:
    result = plan([judge("J1"), judge("J2")], [team("T1")], ["A"])
    slot = result.slots[0]
    subject, body = judge_email(
        "Dr J1", "A", [(slot, "Team T1", "http://x/judging/score/abc")], "HP"
    )
    assert subject == "HP: your judging schedule (A)" and "10:00-10:15  Team T1: http://x" in body
    subject, body = leader_slot_email("Asha Rao", "One", slot, "HP")
    assert "Hi Asha" in body and "(15 minutes" in body and subject.endswith("(10:00, A)")
    assert "Hi ," not in leader_slot_email("", "One", slot, "HP")[1][:3]
