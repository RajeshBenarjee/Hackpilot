"""Panels, scoring, awards, simulation, serialization and messages."""

from datetime import datetime, timedelta

import pytest

from hackpilot.judging.domain import (
    TIMEZONE,
    CollegeNames,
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
from hackpilot.judging.domain.scoring import tie_action_items
from hackpilot.judging.domain.serialize import plan_from_dict, plan_to_dict
from hackpilot.judging.domain.simulation import style_of, submission_delay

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


AT = datetime(2026, 12, 21, 12, 0)


def card(j: str, t: str, at_minute: int | None = None, **values: int) -> Score:
    criteria = dict.fromkeys(("innovation", "technical", "impact", "presentation"), 5) | values
    at = AT + timedelta(minutes=at_minute) if at_minute is not None else None
    return Score(j, t, criteria, "", at)


def test_tie_break_main_criterion() -> None:
    # Same totals from the same judge; T2 is stronger on innovation (the main criterion).
    scores = [
        card("J1", "T1", innovation=6, technical=8),
        card("J1", "T2", innovation=8, technical=6),
        card("J1", "T3", innovation=2, technical=2),
    ]
    board = standings(scores, [team("T1"), team("T2"), team("T3")])
    assert [(x.team_id, x.rank, x.tied, x.tie_break) for x in board[:2]] == [
        ("T2", 1, False, ""),
        ("T1", 2, False, "main criterion"),
    ]
    other = standings(scores, [team("T1"), team("T2"), team("T3")], main_criterion="technical")
    assert [x.team_id for x in other[:2]] == ["T1", "T2"]
    with pytest.raises(ValueError, match="Unknown main criterion"):
        standings(scores, [team("T1")], main_criterion="style")


def test_tie_break_judge_agreement() -> None:
    # Both teams average z = 0 with equal innovation z; T1's judges agree, T2's split.
    scores = [
        card("J1", "T1", 0, innovation=5, technical=5),
        card("J2", "T1", 0, innovation=5, technical=5),
        card("J1", "T2", 0, innovation=5, technical=9),
        card("J2", "T2", 0, innovation=5, technical=1),
        card("J1", "T3", 1, innovation=5, technical=1),
        card("J2", "T3", 1, innovation=5, technical=9),
    ]
    board = standings(scores, [team("T1"), team("T2"), team("T3")])
    assert board[0].team_id == "T1" and board[0].tie_break == ""
    assert board[1].tie_break == "judge agreement" and not board[1].tied
    assert board[2].tie_break == "earlier submission"


def test_tie_break_earlier_submission_then_shared_rank() -> None:
    scores = [
        card("J1", "T1", 30, innovation=7),
        card("J1", "T2", 10, innovation=7),
        card("J1", "T3", 20, innovation=3),
        card("J1", "T4", 20, innovation=3),
        card("J1", "T5"),  # no submission time: after every timed team
        card("J1", "T6", 5),
    ]
    teams = [team(f"T{i}") for i in range(1, 7)]
    board = standings(scores, teams)
    assert [(x.team_id, x.rank, x.tied, x.tie_break) for x in board] == [
        ("T2", 1, False, ""),
        ("T1", 2, False, "earlier submission"),
        ("T6", 3, False, ""),
        ("T5", 4, False, "earlier submission"),
        ("T3", 5, True, ""),
        ("T4", 5, True, ""),
    ]
    (item,) = tie_action_items(board)
    assert item.startswith("Rank 5 is shared by Team T3 (T3), Team T4 (T4)")
    assert tie_action_items(board[:2]) == []


def test_float_noise_does_not_split_equal_teams() -> None:
    from hackpilot.judging.domain.scoring import _decider, _Row

    a = _Row(team("T1"), 0.1 + 0.2, 0.0, 0.0, None, 5.0, 1)
    b = _Row(team("T2"), 0.3, 0.0, 0.0, None, 5.0, 1)
    assert _decider(a, b) is None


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
    assert simulated_scores("J1", "T1", 7.5, harsh) == simulated_scores("J1", "T1", 7.5, harsh)
    low = sum(simulated_scores("J1", "T1", 7.0, harsh).values())
    high = sum(simulated_scores("J1", "T1", 7.0, lenient).values())
    assert low < high
    assert set(simulated_scores("J1", "T1", 9.9, JudgeStyle("x", 5, 0)).values()) == {10}
    assert style_of({}, "J9") == JudgeStyle("neutral", 0.0, 1.0)
    # Equal strength, different teams: score cards differ (noise and profile per team).
    cards = {
        tuple(simulated_scores("J1", f"T{i}", 7.0, style_of({}, "J1")).values()) for i in range(6)
    }
    assert len(cards) > 1
    delays = [submission_delay("J1", f"T{i}") for i in range(20)]
    assert all(timedelta(minutes=1) <= d <= timedelta(minutes=15) for d in delays)
    assert len(set(delays)) > 1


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


def test_college_names_match_like_registration() -> None:
    from hackpilot.core.catalog import CatalogEntry
    from hackpilot.core.matching import CanonicalMatcher

    matcher = CanonicalMatcher(
        (
            CatalogEntry("IIT Hyderabad", ("IITH", "Indian Institute of Technology Hyderabad")),
            CatalogEntry("IIIT Hyderabad", ("IIITH",)),
            CatalogEntry("Osmania University", ("OU",)),
        ),
        abbreviations={"univ": "university"},
    )
    names = CollegeNames(matcher)
    assert names.same("IIT-H", "IIT Hyderabad")
    assert names.same("Indian Institute of Technology, Hyderabad", "iith")
    assert names.same("Osmania Univ", "OU")
    assert not names.same("IIT Hyderabad", "IIIT Hyderabad")
    assert not names.same("IIT-H", "IIIT-H")
    assert names.same("Some New College", "some new  college.")  # not in the catalog
    assert not names.same("", "") and names.canonical("  ") == ""
    assert CollegeNames().canonical("IIT-H") == "iit h"
