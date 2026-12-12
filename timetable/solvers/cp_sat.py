"""Optional-interval CP-SAT model and the restricted repair used by LNS.

A request is present at most once. Its one class interval and selected teacher
interval share the same start; absent alternatives consume no resource. Valid
per-block packing inequalities (e.g., at most one block of duration >= 4 per
6-period session) tighten the LP relaxation without cutting any feasible
timetable.
"""
from __future__ import annotations

from collections import defaultdict
import math
from time import perf_counter

from timetable.core import (
    Assignment, HORIZON, POLICIES, Instance, Schedule, Solution,
    cardinality_upper_bound, valid_starts,
)


def _hint_assignments(hint: Solution | dict | None) -> dict[int, Assignment]:
    if hint is None:
        return {}
    return dict(hint.assignments if isinstance(hint, Solution) else hint)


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
    """Solve the full problem, or repair an explicitly restricted neighborhood.

    Optional arguments:
      hint: a feasible Solution or assignment dictionary (a search hint only).
      warm_start: default True; an unrestricted solve without a provided hint
        first runs the whole Greedy portfolio (the standalone Greedy result);
        ``seed_portfolio_time`` (seconds) caps the orders after the first.
      movable: request IDs allowed to change. All hinted assignments outside
        this set are fixed; unassigned requests outside the set stay unassigned.
      fixed_assignments: additional assignments to keep fixed.
      workers: CP-SAT search workers, default 1 for comparable benchmarks.
      max_intervals: safety limit on optional teacher alternatives, default 200k.
      require_improvement: if True (for restricted LNS "+1" queries), enforces
        ``objective >= len(best) + 1`` so ``INFEASIBLE`` proves the neighborhood
        cannot improve the incumbent.
    """
    began = perf_counter()
    budget = max(0.0, float(time_limit))
    deadline = began + budget
    provided_hint = kwargs.get("hint")
    initialization = "provided" if provided_hint is not None else "cold"
    seed_wall_time = 0.0
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    if (provided_hint is None and kwargs.get("warm_start", True)
            and kwargs.get("movable") is None
            and not kwargs.get("fixed_assignments") and budget > 0):
        seed_began = perf_counter()
        from timetable.solvers.greedy import solve as greedy_solve
        # The hint is the standalone Greedy result (whole portfolio) unless
        # ``seed_portfolio_time`` caps the extra orders, so a warm-started
        # exact solver never starts below Greedy.
        if deadline - perf_counter() > 0:
            provided_hint = greedy_solve(instance, time_limit=max(0.0, deadline - perf_counter()),
                                         seed=seed, policy=policy,
                                         portfolio_time=kwargs.get("seed_portfolio_time"))
            initialization = "greedy_hint"
            _merge_seed_trace(trace, provided_hint, seed_began - began)
        seed_wall_time = perf_counter() - seed_began
    hint = _hint_assignments(provided_hint)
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
    if len(best) > trace[-1]["objective"]:
        trace.append({"time": perf_counter() - began, "objective": len(best), "phase": "initial"})
    require_improvement = bool(kwargs.get("require_improvement", False)) and not full_problem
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

    span = POLICIES[policy]
    blocks = HORIZON // span
    half = span // 2
    add_cuts = span < HORIZON and span % 2 == 0
    class_big_fixed: dict[int, int] = defaultdict(int)
    class_mix_fixed: dict[int, int] = defaultdict(int)
    teacher_big_fixed: dict[int, int] = defaultdict(int)
    teacher_mix_fixed: dict[int, int] = defaultdict(int)
    class_big_vars: dict[int, list] = defaultdict(list)
    class_mix_terms: dict[int, list] = defaultdict(list)
    teacher_big_vars: dict[int, list] = defaultdict(list)
    teacher_mix_terms: dict[int, list] = defaultdict(list)

    for rid, assignment in fixed.items():
        request = instance.requests[rid]
        interval = model.new_fixed_size_interval_var(
            assignment.start, request.duration, f"fixed_{rid}")
        class_intervals[request.class_id].append(interval)
        teacher_intervals[assignment.teacher].append(interval)
        if add_cuts:
            d = request.duration
            if d > half:
                class_big_fixed[request.class_id] += 1
                class_mix_fixed[request.class_id] += 2
                teacher_big_fixed[assignment.teacher] += 1
                teacher_mix_fixed[assignment.teacher] += 2
            elif d == half:
                class_mix_fixed[request.class_id] += 1
                teacher_mix_fixed[assignment.teacher] += 1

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
        if add_cuts:
            d = request.duration
            if d > half:
                class_big_vars[request.class_id].append(active)
                class_mix_terms[request.class_id].append(2 * active)
            elif d == half:
                class_mix_terms[request.class_id].append(active)
        request_choices = {}
        if len(request.eligible_teachers) == 1:
            teacher = request.eligible_teachers[0]
            request_choices[teacher] = active
            teacher_intervals[teacher].append(
                model.new_optional_fixed_size_interval_var(
                    start, request.duration, active, f"lesson_{rid}_{teacher}"))
            if add_cuts:
                d = request.duration
                if d > half:
                    teacher_big_vars[teacher].append(active)
                    teacher_mix_terms[teacher].append(2 * active)
                elif d == half:
                    teacher_mix_terms[teacher].append(active)
        else:
            for teacher in request.eligible_teachers:
                chosen = model.new_bool_var(f"teacher_{rid}_{teacher}")
                request_choices[teacher] = chosen
                teacher_intervals[teacher].append(
                    model.new_optional_fixed_size_interval_var(
                        start, request.duration, chosen, f"lesson_{rid}_{teacher}"))
                if add_cuts:
                    d = request.duration
                    if d > half:
                        teacher_big_vars[teacher].append(chosen)
                        teacher_mix_terms[teacher].append(2 * chosen)
                    elif d == half:
                        teacher_mix_terms[teacher].append(chosen)
            model.add(sum(request_choices.values()) == active)
        choices[rid] = request_choices

        assignment = best.get(rid)
        if kwargs.get("use_hint", True) and hint:
            model.add_hint(active, int(assignment is not None))
            if assignment is not None:
                model.add_hint(start, assignment.start)
            if len(request_choices) > 1:
                for teacher, chosen in request_choices.items():
                    model.add_hint(chosen, int(assignment is not None and assignment.teacher == teacher))

    for intervals in (*class_intervals.values(), *teacher_intervals.values()):
        if len(intervals) > 1:
            model.add_no_overlap(intervals)

    if add_cuts:
        for c, vs in class_big_vars.items():
            if len(vs) + class_big_fixed[c] > blocks:
                model.add(sum(vs) <= blocks - class_big_fixed[c])
        for c, terms in class_mix_terms.items():
            if class_mix_fixed[c] + 2 * len(terms) > 2 * blocks:
                model.add(sum(terms) <= 2 * blocks - class_mix_fixed[c])
        for t, vs in teacher_big_vars.items():
            if len(vs) + teacher_big_fixed[t] > blocks:
                model.add(sum(vs) <= blocks - teacher_big_fixed[t])
        for t, terms in teacher_mix_terms.items():
            if teacher_mix_fixed[t] + 2 * len(terms) > 2 * blocks:
                model.add(sum(terms) <= 2 * blocks - teacher_mix_fixed[t])

    objective = len(fixed) + sum(present.values())
    min_obj = len(best) + (1 if require_improvement else 0)
    model.add(objective >= min_obj)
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
    solver.parameters.relative_gap_limit = 0.0
    solver.parameters.absolute_gap_limit = 0.0

    class Progress(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self) -> None:
            objective_value = int(round(self.objective_value))
            if objective_value > trace[-1]["objective"]:
                trace.append({"time": perf_counter() - began,
                              "objective": objective_value, "phase": "cp_search"})

    solved = True
    try:
        status = solver.solve(model, Progress())
    except IndexError as exc:
        # OR-Tools 9.15 symmetry detection raises raw_hash_map::at on some LNS
        # sub-models whose intervals are mostly fixed (reproduced: C_size-XL_s0,
        # LNS max_requests=40, seed 1). The same model solves with symmetry off.
        info["solver_exception"] = f"{type(exc).__name__}: {exc}"
        solver.parameters.symmetry_level = 0
        solver.parameters.max_time_in_seconds = max(0.01, deadline - perf_counter())
        try:
            status = solver.solve(model, Progress())
        except IndexError:
            status, solved = cp_model.UNKNOWN, False
    if solved:
        raw_status = solver.status_name(status)
        info.update(solver_status=raw_status, branches=solver.num_branches,
                    conflicts=solver.num_conflicts, solver_wall_time=solver.wall_time)
    else:
        raw_status = "UNKNOWN"
        info.update(solver_status=raw_status)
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
            local_bound = max(len(best), min(global_upper, int(math.floor(raw_bound + 1e-6))))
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
        if require_improvement:
            info["neighborhood_exhausted"] = True
            return finish("FEASIBLE", bound=global_upper)
        info["error"] = "Unexpected infeasibility; an optional model has a known feasible incumbent"
        return finish("MODEL_ERROR", bound=global_upper)
    return finish(raw_status, bound=global_upper)
