"""Optional-interval CP-SAT model and the restricted repair used by LNS.

A request is present at most once. Its one class interval and selected teacher
interval share the same start; absent alternatives consume no resource. This
module does not preassign teachers or split a request into separate lessons.
"""
from __future__ import annotations

from collections import defaultdict
import math
from time import perf_counter

from timetable.core import (
    Assignment, Instance, Schedule, Solution, cardinality_upper_bound, valid_starts,
)


def _hint_assignments(hint: Solution | dict | None) -> dict[int, Assignment]:
    if hint is None:
        return {}
    return dict(hint.assignments if isinstance(hint, Solution) else hint)


def solve(instance: Instance, time_limit: float = 10.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Solve the full problem, or repair a explicitly restricted neighborhood.

    Optional arguments:
      hint: a feasible Solution or assignment dictionary (a search hint only).
      warm_start: default True; an unrestricted solve without a provided hint
        first completes one greedy order (within the total budget) and runs
        further greedy orders only within min(1 s, 20% of the budget).
        Set False for a cold-start ablation with the same total time budget.
      movable: request IDs allowed to change. All hinted assignments outside
        this set are fixed; unassigned requests outside the set stay unassigned.
      fixed_assignments: additional assignments to keep fixed.
      workers: CP-SAT search workers, default 1 for comparable benchmarks.
      max_intervals: safety limit on optional teacher alternatives, default 200k.

    A restricted solve NEVER exposes its local bound as Solution.bound or its
    local proof as global OPTIMAL. Both remain available in ``info`` instead.
    Wall time includes model construction, so the solver gets only the remaining
    budget. A valid incumbent is returned if construction/search times out.
    """
    began = perf_counter()
    budget = max(0.0, float(time_limit))
    deadline = began + budget
    provided_hint = kwargs.get("hint")
    initialization = "provided" if provided_hint is not None else "cold"
    seed_wall_time = 0.0
    if (provided_hint is None and kwargs.get("warm_start", True)
            and kwargs.get("movable") is None
            and not kwargs.get("fixed_assignments") and budget > 0):
        seed_began = perf_counter()
        from timetable.solvers.greedy import solve as greedy_solve
        # One complete greedy order (bounded by the total budget), further
        # orders only within min(1 s, 20 %). The former hard cap of 0.1 s cut
        # the first pass on large instances (e.g. 87 of 3,500 requests).
        seed_budget = min(1.0, 0.2 * budget, max(0.0, deadline - perf_counter()))
        if seed_budget > 0:
            provided_hint = greedy_solve(instance, time_limit=max(0.0, deadline - perf_counter()),
                                         seed=seed, policy=policy, portfolio_time=seed_budget)
            initialization = "greedy_hint"
        seed_wall_time = perf_counter() - seed_began
    hint = _hint_assignments(provided_hint)
    # Fail clearly on invalid warm starts rather than weakening constraints.
    Schedule(instance, policy, hint)
    all_ids = set(range(instance.n_requests))
    movable_arg = kwargs.get("movable")
    movable = all_ids.copy() if movable_arg is None else set(movable_arg)
    if not movable <= all_ids:
        raise ValueError("movable contains an unknown request ID")
    fixed = {rid: a for rid, a in hint.items() if rid not in movable}
    for rid, assignment in (kwargs.get("fixed_assignments") or {}).items():
        if rid in fixed and fixed[rid] != assignment:
            raise ValueError("Conflicting fixed assignments")
        fixed[rid] = assignment
    fixed_schedule = Schedule(instance, policy, fixed)
    movable -= fixed.keys()
    full_problem = not fixed and movable == all_ids
    incumbent = fixed_schedule.copy()
    for rid, assignment in hint.items():
        if rid in movable and incumbent.can_place(rid, assignment.teacher, assignment.start):
            incumbent.place(rid, assignment.teacher, assignment.start)
    best = incumbent.assignments.copy()
    global_upper = cardinality_upper_bound(instance, policy)
    trace = [{"time": perf_counter() - began, "objective": len(best), "phase": "initial"}]
    info = {
        "full_problem": full_problem,
        "fixed_requests": len(fixed),
        "movable_requests": len(movable),
        "workers": max(1, int(kwargs.get("workers", 1))),
        "time_limit": budget,
        "initialization": initialization,
        "seed_objective": len(best),
        "seed_wall_time": seed_wall_time,
    }

    def finish(status: str, assignments: dict | None = None,
               bound: int | float | None = None) -> Solution:
        final = best if assignments is None else assignments
        return Solution(dict(final), "cp_sat", status, perf_counter() - began,
                        bound if full_problem else None, seed, trace, info)

    if full_problem and len(best) == global_upper:
        info["proof"] = "feasible objective matches global cardinality upper bound"
        return finish("OPTIMAL", bound=global_upper)
    if budget == 0 or perf_counter() >= deadline:
        info["termination"] = "time budget exhausted before model construction"
        return finish("UNKNOWN", bound=global_upper)

    try:
        from ortools.sat.python import cp_model
    except ImportError:
        info["error"] = "Install the pinned ortools dependency to run CP-SAT"
        return finish("DEPENDENCY_MISSING", bound=global_upper)

    candidate_ids = [rid for rid in sorted(movable)
                     if instance.requests[rid].eligible_teachers
                     and valid_starts(instance.requests[rid].duration, policy)]
    alternatives = sum(len(instance.requests[rid].eligible_teachers) for rid in candidate_ids)
    info["teacher_alternatives"] = alternatives
    max_intervals = int(kwargs.get("max_intervals", 200_000))
    if alternatives > max_intervals:
        info.update(termination="model size limit", max_intervals=max_intervals)
        return finish("SKIPPED_MODEL_LIMIT", bound=global_upper)

    model = cp_model.CpModel()
    class_intervals = defaultdict(list)
    teacher_intervals = defaultdict(list)
    for rid, assignment in fixed.items():
        request = instance.requests[rid]
        interval = model.new_fixed_size_interval_var(
            assignment.start, request.duration, f"fixed_{rid}")
        class_intervals[request.class_id].append(interval)
        teacher_intervals[assignment.teacher].append(interval)
    starts, present, choices = {}, {}, {}
    for index, rid in enumerate(candidate_ids):
        if index % 32 == 0 and perf_counter() >= deadline:
            info["termination"] = "time budget exhausted during model construction"
            return finish("BUILD_TIMEOUT", bound=global_upper)
        request = instance.requests[rid]
        start = model.new_int_var_from_domain(
            cp_model.Domain.from_values(valid_starts(request.duration, policy)),
            f"start_{rid}")
        active = model.new_bool_var(f"present_{rid}")
        starts[rid], present[rid] = start, active
        class_intervals[request.class_id].append(
            model.new_optional_fixed_size_interval_var(
                start, request.duration, active, f"class_{rid}"))
        request_choices = {}
        for teacher in request.eligible_teachers:
            chosen = model.new_bool_var(f"teacher_{rid}_{teacher}")
            request_choices[teacher] = chosen
            teacher_intervals[teacher].append(
                model.new_optional_fixed_size_interval_var(
                    start, request.duration, chosen, f"lesson_{rid}_{teacher}"))
        choices[rid] = request_choices
        model.add(sum(request_choices.values()) == active)

        assignment = best.get(rid)
        # A complete presence hint helps CP-SAT repair the incumbent quickly.
        if kwargs.get("use_hint", True) and hint:
            model.add_hint(active, int(assignment is not None))
            if assignment is not None:
                model.add_hint(start, assignment.start)
            for teacher, chosen in request_choices.items():
                model.add_hint(chosen, int(assignment is not None and assignment.teacher == teacher))
    for intervals in (*class_intervals.values(), *teacher_intervals.values()):
        model.add_no_overlap(intervals)
    objective = len(fixed) + sum(present.values())
    model.add(objective >= len(best))
    model.add(objective <= global_upper)
    model.maximize(objective)
    remaining = deadline - perf_counter()
    info["model_build_time"] = perf_counter() - began
    if remaining <= 0:
        info["termination"] = "time budget exhausted during model construction"
        return finish("BUILD_TIMEOUT", bound=global_upper)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = remaining
    solver.parameters.num_search_workers = info["workers"]
    solver.parameters.random_seed = int(seed) % 2_147_483_647
    solver.parameters.log_search_progress = bool(kwargs.get("log", False))
    # Keep both at zero: OPTIMAL must mean a proof for this integer objective.
    solver.parameters.relative_gap_limit = 0.0
    solver.parameters.absolute_gap_limit = 0.0

    class Progress(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self) -> None:
            objective_value = int(round(self.objective_value))
            if objective_value > trace[-1]["objective"]:
                trace.append({"time": perf_counter() - began,
                              "objective": objective_value, "phase": "cp_search"})

    status = solver.solve(model, Progress())
    raw_status = solver.status_name(status)
    info.update(solver_status=raw_status, branches=solver.num_branches,
                conflicts=solver.num_conflicts, solver_wall_time=solver.wall_time)
    bound = global_upper
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        candidate = dict(fixed)
        for rid, active in present.items():
            if solver.boolean_value(active):
                teacher = next(t for t, chosen in choices[rid].items()
                               if solver.boolean_value(chosen))
                candidate[rid] = Assignment(teacher, solver.value(starts[rid]))
        if len(candidate) >= len(best):
            best = candidate
        raw_bound = solver.best_objective_bound
        if math.isfinite(raw_bound):
            local_bound = max(len(best), min(global_upper, math.ceil(raw_bound)))
            info["subproblem_upper_bound"] = local_bound
            if full_problem:
                bound = local_bound
        if len(best) > trace[-1]["objective"]:
            trace.append({"time": perf_counter() - began,
                          "objective": len(best), "phase": "cp_search"})
        if full_problem and (status == cp_model.OPTIMAL or len(best) == bound):
            return finish("OPTIMAL", bound=len(best))
        return finish("FEASIBLE", bound=bound)
    if status == cp_model.INFEASIBLE:
        # Dropping every movable request always leaves the feasible fixed part.
        info["error"] = "Unexpected infeasibility; an optional model has a known feasible incumbent"
        return finish("MODEL_ERROR", bound=global_upper)
    return finish(raw_status, bound=global_upper)
