"""Time-indexed binary MILP solver using an OR-Tools SCIP/CBC backend.

Default formulation (``formulation="decomposed"``) exploits the exact Topic 8
subject-level symmetry: duration and teacher eligibility depend only on the
subject ``m``, not the class ``c``. Separating class starts ``u[c, m, s]`` and
teacher starts ``v[t, m, s]`` linked by ``sum_c u[c, m, s] == sum_t v[t, m, s]``
is 100% mathematically equivalent to the expanded ``x[r, t, s]`` model while
reducing the variable count by up to 14x and removing class-teacher pairing
symmetry. Pass ``formulation="expanded"`` to run the original ``x[r, t, s]``
model for comparison.
"""
from __future__ import annotations

from collections import defaultdict
import math
from time import perf_counter

from timetable.core import (
    Assignment, HORIZON, POLICIES, Instance, Schedule, Solution,
    cardinality_upper_bound, valid_starts,
)


def _merge_seed_trace(trace: list[dict], seed_solution: Solution | None, offset: float) -> None:
    if not isinstance(seed_solution, Solution) or not seed_solution.trace:
        return
    for item in seed_solution.trace:
        obj = int(item["objective"])
        if obj > trace[-1]["objective"]:
            trace.append({"time": max(trace[-1]["time"], offset + float(item["time"])),
                          "objective": obj, "phase": f"seed_{item.get('phase', 'greedy')}"})


def solve(instance: Instance, time_limit: float = 10.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Solve Topic 8 via binary 0-1 ILP (SCIP preferred, CBC fallback).

    Options:
      formulation: ``"decomposed"`` (default, exact ``u[c,m,s]/v[t,m,s]``) or
        ``"expanded"`` (classic ``x[r,t,s]``).
      max_variables: safety guard on binary variables (default 250k).
      hint: feasible Solution or assignment dict.
      warm_start: default True; starts from the whole Greedy portfolio
        (``seed_portfolio_time`` caps the orders after the first).
      backend: explicit MPSolver backend name (e.g. ``"SCIP"``, ``"CBC"``).
    """
    began = perf_counter()
    budget = max(0.0, float(time_limit))
    deadline = began + budget
    formulation = str(kwargs.get("formulation", "decomposed"))
    if formulation not in ("decomposed", "expanded"):
        raise ValueError(f"Unknown MILP formulation {formulation!r}")
    hint = kwargs.get("hint")
    initialization = "provided" if hint is not None else "cold"
    seed_wall_time = 0.0
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    if hint is None and kwargs.get("warm_start", True) and budget > 0:
        seed_began = perf_counter()
        from timetable.solvers.greedy import solve as greedy_solve
        # Whole Greedy portfolio by default (see cp_sat.py).
        if deadline - perf_counter() > 0:
            hint = greedy_solve(instance, time_limit=max(0.0, deadline - perf_counter()),
                                seed=seed, policy=policy,
                                portfolio_time=kwargs.get("seed_portfolio_time"))
            initialization = "greedy_hint"
            _merge_seed_trace(trace, hint, seed_began - began)
        seed_wall_time = perf_counter() - seed_began
    best = dict(hint.assignments if isinstance(hint, Solution) else hint or {})
    Schedule(instance, policy, best)
    upper_bound = cardinality_upper_bound(instance, policy)
    if len(best) > trace[-1]["objective"]:
        trace.append({"time": perf_counter() - began, "objective": len(best), "phase": "initial"})
    info = {"time_limit": budget, "workers": 1, "solved": False,
            "formulation": formulation,
            "initialization": initialization, "seed_objective": len(best),
            "seed_wall_time": seed_wall_time}

    def finish(status: str, bound: int | float | None = None) -> Solution:
        return Solution(best.copy(), "mip", status, perf_counter() - began,
                        upper_bound if bound is None else bound, seed, trace, info)

    if len(best) == upper_bound:
        info.update(solved=True, proof="feasible objective matches global cardinality upper bound")
        return finish("OPTIMAL", upper_bound)
    if budget == 0 or perf_counter() >= deadline:
        info["termination"] = "time budget exhausted before model construction"
        return finish("NOT_SOLVED")

    candidate_requests = [r for r in instance.requests
                          if r.eligible_teachers and valid_starts(r.duration, policy)]
    active_subjects = {r.subject_id for r in candidate_requests}
    if formulation == "decomposed":
        u_count = sum(len(valid_starts(r.duration, policy)) for r in candidate_requests)
        v_count = sum(len(valid_starts(instance.durations[m], policy))
                      for row in instance.teacher_subjects for m in row if m in active_subjects)
        variable_count = u_count + v_count
    else:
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
    backend = ""
    for candidate_backend in backends:
        solver = pywraplp.Solver.CreateSolver(candidate_backend)
        if solver is not None:
            backend = candidate_backend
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
    hint_variables, hint_values = [], []
    count = 0

    span = POLICIES[policy]
    blocks = HORIZON // span
    half = span // 2
    add_cuts = span < HORIZON and span % 2 == 0
    class_big = [solver.Constraint(0.0, float(blocks)) for _ in range(instance.n_classes)] if add_cuts else []
    class_mix = [solver.Constraint(0.0, float(2 * blocks)) for _ in range(instance.n_classes)] if add_cuts else []
    teacher_big = [solver.Constraint(0.0, float(blocks)) for _ in range(instance.n_teachers)] if add_cuts else []
    teacher_mix = [solver.Constraint(0.0, float(2 * blocks)) for _ in range(instance.n_teachers)] if add_cuts else []

    u_vars: list[tuple[int, int, int, object]] = []
    v_vars: list[tuple[int, int, int, object]] = []
    x_vars: list[tuple[int, int, int, object]] = []

    if formulation == "decomposed":
        u_ones = {(instance.requests[rid].class_id, instance.requests[rid].subject_id, a.start)
                  for rid, a in best.items()}
        v_ones = {(a.teacher, instance.requests[rid].subject_id, a.start)
                  for rid, a in best.items()}
        couple: dict[tuple[int, int], object] = {}
        bound_row = solver.Constraint(float(len(best)), float(upper_bound))
        for request in candidate_requests:
            request_row = solver.Constraint(0.0, 1.0)
            d = request.duration
            c = request.class_id
            m = request.subject_id
            for start in valid_starts(d, policy):
                if count % 1024 == 0 and perf_counter() >= deadline:
                    info["termination"] = "time budget exhausted during model construction"
                    info["constructed_variables"] = count
                    return finish("BUILD_TIMEOUT")
                var = solver.BoolVar(f"u_{c}_{m}_{start}")
                u_vars.append((c, m, start, var))
                request_row.SetCoefficient(var, 1.0)
                objective.SetCoefficient(var, 1.0)
                bound_row.SetCoefficient(var, 1.0)
                for period in range(start, start + d):
                    class_rows[c][period].SetCoefficient(var, 1.0)
                if add_cuts:
                    if d > half:
                        class_big[c].SetCoefficient(var, 1.0)
                        class_mix[c].SetCoefficient(var, 2.0)
                    elif d == half:
                        class_mix[c].SetCoefficient(var, 1.0)
                c_row = couple.get((m, start))
                if c_row is None:
                    c_row = solver.Constraint(0.0, 0.0)
                    couple[m, start] = c_row
                c_row.SetCoefficient(var, 1.0)
                if best:
                    hint_variables.append(var)
                    hint_values.append(float((c, m, start) in u_ones))
                count += 1
        for teacher, subjects in enumerate(instance.teacher_subjects):
            for m in subjects:
                if m not in active_subjects:
                    continue
                d = instance.durations[m]
                for start in valid_starts(d, policy):
                    c_row = couple.get((m, start))
                    if c_row is None:
                        continue
                    if count % 1024 == 0 and perf_counter() >= deadline:
                        info["termination"] = "time budget exhausted during model construction"
                        info["constructed_variables"] = count
                        return finish("BUILD_TIMEOUT")
                    var = solver.BoolVar(f"v_{teacher}_{m}_{start}")
                    v_vars.append((teacher, m, start, var))
                    for period in range(start, start + d):
                        teacher_rows[teacher][period].SetCoefficient(var, 1.0)
                    if add_cuts:
                        if d > half:
                            teacher_big[teacher].SetCoefficient(var, 1.0)
                            teacher_mix[teacher].SetCoefficient(var, 2.0)
                        elif d == half:
                            teacher_mix[teacher].SetCoefficient(var, 1.0)
                    c_row.SetCoefficient(var, -1.0)
                    if best:
                        hint_variables.append(var)
                        hint_values.append(float((teacher, m, start) in v_ones))
                    count += 1
    else:
        bound_row = solver.Constraint(float(len(best)), float(upper_bound))
        for request in candidate_requests:
            request_row = solver.Constraint(0.0, 1.0)
            d = request.duration
            for teacher in request.eligible_teachers:
                for start in valid_starts(d, policy):
                    if count % 1024 == 0 and perf_counter() >= deadline:
                        info["termination"] = "time budget exhausted during model construction"
                        info["constructed_variables"] = count
                        return finish("BUILD_TIMEOUT")
                    variable = solver.BoolVar(f"x_{request.id}_{teacher}_{start}")
                    x_vars.append((request.id, teacher, start, variable))
                    request_row.SetCoefficient(variable, 1.0)
                    objective.SetCoefficient(variable, 1.0)
                    bound_row.SetCoefficient(variable, 1.0)
                    for period in range(start, start + d):
                        class_rows[request.class_id][period].SetCoefficient(variable, 1.0)
                        teacher_rows[teacher][period].SetCoefficient(variable, 1.0)
                    if best:
                        hint_variables.append(variable)
                        hint_values.append(float(best.get(request.id) == Assignment(teacher, start)))
                    count += 1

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
    params = pywraplp.MPSolverParameters()
    params.SetDoubleParam(pywraplp.MPSolverParameters.RELATIVE_MIP_GAP, 0.0)
    result = solver.Solve(params)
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

    if formulation == "decomposed":
        by_ms_c: dict[tuple[int, int], list[int]] = defaultdict(list)
        by_ms_t: dict[tuple[int, int], list[int]] = defaultdict(list)
        for c, m, start, var in u_vars:
            if var.solution_value() > 0.5:
                by_ms_c[m, start].append(c)
        for teacher, m, start, var in v_vars:
            if var.solution_value() > 0.5:
                by_ms_t[m, start].append(teacher)
        candidate = {}
        for (m, start), cs in by_ms_c.items():
            ts = by_ms_t.get((m, start), [])
            if len(cs) != len(ts):
                info["error"] = "Coupling mismatch during decomposed MILP reconstruction"
                return finish("MODEL_ERROR")
            for c, teacher in zip(cs, ts):
                candidate[instance.pair_to_id[c, m]] = Assignment(teacher, start)
    else:
        candidate = {rid: Assignment(teacher, start)
                     for rid, teacher, start, variable in x_vars
                     if variable.solution_value() > 0.5}

    Schedule(instance, policy, candidate)
    if len(candidate) >= len(best):
        best = candidate
    info["solved"] = True
    raw_bound = objective.BestBound()
    bound = upper_bound
    if math.isfinite(raw_bound):
        bound = max(len(best), min(upper_bound, int(math.floor(raw_bound + 1e-6))))
    if len(best) > trace[-1]["objective"]:
        trace.append({"time": perf_counter() - began, "objective": len(best), "phase": "mip_search"})
    if result == pywraplp.Solver.OPTIMAL or len(best) == bound:
        return finish("OPTIMAL", len(best))
    return finish("FEASIBLE", bound)
