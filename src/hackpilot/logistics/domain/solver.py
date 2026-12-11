"""Shared CP-SAT settings: deterministic (one worker, fixed seed) and time-boxed."""

from ortools.sat.python import cp_model

from hackpilot.logistics.domain.exceptions import NoPlanError


def solve(model: cp_model.CpModel, time_limit_seconds: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 7
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise NoPlanError(f"No plan found ({solver.status_name(status)})")
    return solver
