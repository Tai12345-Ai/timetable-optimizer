"""Time-indexed binary MILP baseline using an OR-Tools SCIP/CBC backend."""
from __future__ import annotations

import math
from time import perf_counter

from timetable.core import (
    Assignment, HORIZON, Instance, Schedule, Solution,
    cardinality_upper_bound, valid_starts,
)


def solve(instance: Instance, time_limit: float = 10.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Build x[request, teacher, start] only for eligible valid combinations.

    max_variables (default 250k) bounds time-indexed model memory. A skipped or
    unfinished build is explicitly marked, not presented as a solved MILP run.
    ``hint`` may be a feasible Solution or assignment dict. SCIP is preferred;
    CBC is tried if SCIP is not present in the installed OR-Tools package.
    Without a provided hint, warm_start=True (default) completes one greedy
    order and runs further orders only within min(1 s, 20% of the allowance).
    Set warm_start=False for a cold-start ablation; all setup stays in-budget.
    """
    began = perf_counter()
    budget = max(0.0, float(time_limit))
    deadline = began + budget
    hint = kwargs.get("hint")
    initialization = "provided" if hint is not None else "cold"
    seed_wall_time = 0.0
    if hint is None and kwargs.get("warm_start", True) and budget > 0:
        seed_began = perf_counter()
        from timetable.solvers.greedy import solve as greedy_solve
        # Same warm-start rule as CP-SAT: one complete greedy order, further
        # orders only within min(1 s, 20 % of the budget).
        seed_budget = min(1.0, 0.2 * budget, max(0.0, deadline - perf_counter()))
        if seed_budget > 0:
            hint = greedy_solve(instance, time_limit=max(0.0, deadline - perf_counter()),
                                seed=seed, policy=policy, portfolio_time=seed_budget)
            initialization = "greedy_hint"
        seed_wall_time = perf_counter() - seed_began
    best = dict(hint.assignments if isinstance(hint, Solution) else hint or {})
    Schedule(instance, policy, best)
    upper_bound = cardinality_upper_bound(instance, policy)
    trace = [{"time": perf_counter() - began, "objective": len(best), "phase": "initial"}]
    info = {"time_limit": budget, "workers": 1, "solved": False,
            "initialization": initialization, "seed_objective": len(best),
            "seed_wall_time": seed_wall_time}

    def finish(status: str, bound: int | float | None = None) -> Solution:
        return Solution(best.copy(), "mip", status, perf_counter() - began,
                        upper_bound if bound is None else bound, seed, trace, info)

    if len(best) == upper_bound:
        info.update(solved=True, proof="feasible objective matches global cardinality upper bound")
        return finish("OPTIMAL", upper_bound)
    if budget == 0:
        info["termination"] = "time budget exhausted before model construction"
        return finish("NOT_SOLVED")
    candidate_requests = [r for r in instance.requests
                          if r.eligible_teachers and valid_starts(r.duration, policy)]
    variable_count = sum(len(r.eligible_teachers) * len(valid_starts(r.duration, policy))
                         for r in candidate_requests)
    maximum = int(kwargs.get("max_variables", 250_000))
    info.update(model_variables=variable_count, max_variables=maximum)
    if variable_count > maximum:
        info["termination"] = "time-indexed model exceeds configured variable limit"
        return finish("SKIPPED_MODEL_LIMIT")
    try:
        from ortools.linear_solver import pywraplp
    except ImportError:
        info["error"] = "Install the pinned ortools dependency to run MILP"
        return finish("DEPENDENCY_MISSING")
    requested = kwargs.get("backend")
    backends = [requested] if requested else ["SCIP", "CBC"]
    solver = None
    for backend in backends:
        solver = pywraplp.Solver.CreateSolver(backend)
        if solver is not None:
            break
    if solver is None:
        info["error"] = "No requested integer programming backend is available"
        return finish("BACKEND_UNAVAILABLE")
    if not solver.IsMip():
        info["error"] = "A continuous LP backend cannot solve this binary MILP model"
        return finish("BACKEND_UNAVAILABLE")
    info.update(backend=backend, solver_version=solver.SolverVersion())
    solver.SetNumThreads(1)
    if str(backend).upper().startswith("SCIP"):
        solver.SetSolverSpecificParametersAsString(
            f"randomization/randomseedshift = {int(seed) % 2_147_483_647}\n"
            "limits/gap = 0\nlimits/absgap = 0")
    class_rows = [[solver.Constraint(0.0, 1.0) for _ in range(HORIZON)]
                  for _ in range(instance.n_classes)]
    teacher_rows = [[solver.Constraint(0.0, 1.0) for _ in range(HORIZON)]
                    for _ in range(instance.n_teachers)]
    objective = solver.Objective()
    objective.SetMaximization()
    variables = []
    hint_variables, hint_values = [], []
    count = 0
    for request in candidate_requests:
        request_row = solver.Constraint(0.0, 1.0)
        for teacher in request.eligible_teachers:
            for start in valid_starts(request.duration, policy):
                if count % 1024 == 0 and perf_counter() >= deadline:
                    info["termination"] = "time budget exhausted during model construction"
                    info["constructed_variables"] = count
                    return finish("BUILD_TIMEOUT")
                variable = solver.BoolVar(f"x_{request.id}_{teacher}_{start}")
                variables.append((request.id, teacher, start, variable))
                request_row.SetCoefficient(variable, 1.0)
                objective.SetCoefficient(variable, 1.0)
                for period in range(start, start + request.duration):
                    class_rows[request.class_id][period].SetCoefficient(variable, 1.0)
                    teacher_rows[teacher][period].SetCoefficient(variable, 1.0)
                if best:
                    hint_variables.append(variable)
                    hint_values.append(float(best.get(request.id) == Assignment(teacher, start)))
                count += 1
    bound_row = solver.Constraint(float(len(best)), float(upper_bound))
    for _, _, _, variable in variables:
        bound_row.SetCoefficient(variable, 1.0)
    if hint_variables:
        solver.SetHint(hint_variables, hint_values)
    remaining = deadline - perf_counter()
    info["model_build_time"] = perf_counter() - began
    if remaining <= 0:
        info["termination"] = "time budget exhausted during model construction"
        return finish("BUILD_TIMEOUT")
    solver.SetTimeLimit(max(1, int(remaining * 1000)))
    if kwargs.get("log", False):
        solver.EnableOutput()
    result = solver.Solve()
    names = {
        pywraplp.Solver.OPTIMAL: "OPTIMAL", pywraplp.Solver.FEASIBLE: "FEASIBLE",
        pywraplp.Solver.INFEASIBLE: "INFEASIBLE", pywraplp.Solver.UNBOUNDED: "UNBOUNDED",
        pywraplp.Solver.ABNORMAL: "ABNORMAL", pywraplp.Solver.NOT_SOLVED: "NOT_SOLVED",
    }
    raw_status = names.get(result, f"STATUS_{result}")
    info["solver_status"] = raw_status
    if result not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        if result == pywraplp.Solver.INFEASIBLE:
            info["error"] = "Unexpected infeasibility: the model has a known feasible incumbent"
            return finish("MODEL_ERROR")
        return finish(raw_status)
    candidate = {rid: Assignment(teacher, start)
                 for rid, teacher, start, variable in variables
                 if variable.solution_value() > 0.5}
    # Catch a backend/extraction issue before exposing a purported feasible run.
    Schedule(instance, policy, candidate)
    if len(candidate) >= len(best):
        best = candidate
    info["solved"] = True
    raw_bound = objective.BestBound()
    bound = upper_bound
    if math.isfinite(raw_bound):
        bound = max(len(best), min(upper_bound, math.ceil(raw_bound)))
    if len(best) > trace[-1]["objective"]:
        trace.append({"time": perf_counter() - began, "objective": len(best), "phase": "mip_search"})
    if result == pywraplp.Solver.OPTIMAL or len(best) == bound:
        return finish("OPTIMAL", len(best))
    return finish("FEASIBLE", bound)
