"""Judge panels as a CP-SAT model, then presentation slots.

Each room gets ``judges_per_room`` judges and a share of the teams. Hard rules: every
team is judged in exactly one room; no judge sits in a room with a team from their own
college (conflict of interest); a room never holds more teams than any of its judges'
``max_teams``; rooms are balanced (sizes differ by at most one). Objective: as many
track experts per team as possible, then each track in as few rooms as possible (so
teams of one track are compared by the same judges).
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from ortools.sat.python import cp_model

from hackpilot.judging.domain.entities import Judge, JudgingPlan, JudgingTeam, Panel, Slot
from hackpilot.judging.domain.exceptions import NoPanelPlanError

EXPERT = 10
TRACK_SPLIT = 40  # keeping a track in one room beats one extra expert for 4 teams


def conflicted(judge: Judge, team: JudgingTeam) -> bool:
    return bool(judge.college) and judge.college.strip().lower() == team.college.strip().lower()


def plan_panels(
    judges: Sequence[Judge],
    teams: Sequence[JudgingTeam],
    rooms: Sequence[str],
    *,
    judges_per_room: int,
    start: datetime,
    slot_minutes: int,
    buffer_minutes: int,
    time_limit_seconds: float = 10.0,
) -> JudgingPlan:
    judges = sorted(judges, key=lambda j: j.judge_id)
    teams = sorted(teams, key=lambda t: t.team_id)
    if not rooms or len(judges) < judges_per_room * len(rooms):
        raise NoPanelPlanError(
            f"{len(judges)} judges cannot fill {len(rooms)} rooms x {judges_per_room}"
        )
    model = cp_model.CpModel()
    room_range = range(len(rooms))
    sit = {(j, r): model.new_bool_var(f"s_{j}_{r}") for j in range(len(judges)) for r in room_range}
    hear = {(t, r): model.new_bool_var(f"h_{t}_{r}") for t in range(len(teams)) for r in room_range}
    for j in range(len(judges)):
        model.add(sum(sit[j, r] for r in room_range) <= 1)
        # Rooms are interchangeable: judge j may only open rooms up to j (symmetry breaking).
        for r in room_range:
            if r > j:
                model.add(sit[j, r] == 0)
    for r in room_range:
        model.add(sum(sit[j, r] for j in range(len(judges))) == judges_per_room)
    for t in range(len(teams)):
        model.add(sum(hear[t, r] for r in room_range) == 1)
    low, high = len(teams) // len(rooms), -(-len(teams) // len(rooms))
    size = {}
    for r in room_range:
        size[r] = sum(hear[t, r] for t in range(len(teams)))
        model.add(size[r] >= low)
        model.add(size[r] <= high)
    for j, judge in enumerate(judges):
        for r in room_range:
            model.add(size[r] <= judge.max_teams).only_enforce_if(sit[j, r])
            for t, team in enumerate(teams):
                if conflicted(judge, team):
                    model.add(sit[j, r] + hear[t, r] <= 1)
    tracks = sorted({t.track for t in teams})
    experts = {
        (k, r): sum(sit[j, r] for j, judge in enumerate(judges) if track in judge.tracks)
        for k, track in enumerate(tracks)
        for r in room_range
    }
    coverage = []
    present = []
    for k, track in enumerate(tracks):
        members = [t for t, team in enumerate(teams) if team.track == track]
        for r in room_range:
            count = model.new_int_var(0, len(members), f"n_{k}_{r}")
            model.add(count == sum(hear[t, r] for t in members))
            expert_count = model.new_int_var(0, judges_per_room, f"e_{k}_{r}")
            model.add(expert_count == experts[k, r])
            product = model.new_int_var(0, judges_per_room * len(members), f"c_{k}_{r}")
            model.add_multiplication_equality(product, [count, expert_count])
            coverage.append(product)
            here = model.new_bool_var(f"p_{k}_{r}")
            model.add(count <= len(members) * here)
            present.append(here)
    model.maximize(EXPERT * sum(coverage) - TRACK_SPLIT * sum(present))

    solver = cp_model.CpSolver()
    # Deterministic time (not wall-clock): the same input gives the same plan everywhere.
    solver.parameters.max_deterministic_time = time_limit_seconds
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 7
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise NoPanelPlanError(
            "No panel plan satisfies conflicts of interest and judge loads "
            f"({solver.status_name(status)}): add judges or rooms"
        )
    panels = []
    slots = []
    step = timedelta(minutes=slot_minutes + buffer_minutes)
    for r in room_range:
        seated = tuple(judges[j].judge_id for j in range(len(judges)) if solver.value(sit[j, r]))
        heard = sorted(
            (teams[t] for t in range(len(teams)) if solver.value(hear[t, r])),
            key=lambda x: (x.track, x.team_id),
        )
        panels.append(Panel(rooms[r], seated, tuple(x.team_id for x in heard)))
        for i, team in enumerate(heard):
            begin = start + i * step
            slots.append(
                Slot(team.team_id, rooms[r], begin, begin + timedelta(minutes=slot_minutes))
            )
    avoided = tuple(
        (judge.judge_id, team.team_id)
        for judge in judges
        for team in teams
        if conflicted(judge, team)
    )
    return JudgingPlan(tuple(panels), tuple(slots), avoided)
