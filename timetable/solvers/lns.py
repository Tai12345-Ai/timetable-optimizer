"""Adaptive destroy/CP-SAT-repair search for the exact Topic 8 objective.

Every neighborhood includes unassigned requests. Moving only assigned requests
would never increase the objective. Outside assignments stay fixed during each
repair; the best feasible solution is retained across equal-score moves.
"""
from __future__ import annotations

from collections import Counter
import random
from time import perf_counter

from timetable.core import Instance, Schedule, Solution, cardinality_upper_bound, valid_starts
from timetable.solvers.cp_sat import solve as cp_repair


def _neighborhood(instance: Instance, schedule: Schedule, unscheduled: list[int],
                  operator: str, rng: random.Random, maximum: int,
                  fraction: float) -> set[int]:
    assigned = list(schedule.assignments)
    # Use scarcity to focus the seed without excluding other unscheduled jobs.
    ranked = sorted(unscheduled, key=lambda rid: (
        len(instance.requests[rid].eligible_teachers),
        instance.requests[rid].duration, rid))
    pool = ranked[:max(1, len(ranked) // 3)] if rng.random() < 0.7 else ranked
    target = rng.choice(pool)
    request = instance.requests[target]
    target_teachers = set(request.eligible_teachers)
    destroy_count = min(len(assigned), max(1, maximum // 2),
                        max(2, round(len(assigned) * fraction)))
    destroy: set[int] = set()
    focus: list[int] = []
    if operator == "class":
        matching = [rid for rid in assigned
                    if instance.requests[rid].class_id == request.class_id]
        rng.shuffle(matching)
        destroy.update(matching[:destroy_count])
        focus = [rid for rid in unscheduled
                 if instance.requests[rid].class_id == request.class_id]
    elif operator == "teacher":
        teacher = rng.choice(request.eligible_teachers)
        matching = [rid for rid in assigned
                    if schedule.assignments[rid].teacher == teacher]
        rng.shuffle(matching)
        destroy.update(matching[:destroy_count])
        focus = [rid for rid in unscheduled
                 if teacher in instance.requests[rid].eligible_teachers]
    elif operator == "conflict":
        positions = [(t, s) for t in request.eligible_teachers
                     for s in valid_starts(request.duration, schedule.policy)]
        sample = rng.sample(positions, min(64, len(positions)))
        blockers = [schedule.blockers(target, t, s) for t, s in sample]
        minimum = min(map(len, blockers), default=0)
        good = [b for b in blockers if len(b) == minimum]
        if good:
            destroy.update(rng.choice(good))
        focus = [rid for rid in unscheduled
                 if instance.requests[rid].class_id == request.class_id
                 or target_teachers.intersection(instance.requests[rid].eligible_teachers)]
    # Random fill also lets focused operators change the wider configuration.
    if len(destroy) < destroy_count:
        remaining = [rid for rid in assigned if rid not in destroy]
        destroy.update(rng.sample(remaining, min(destroy_count - len(destroy), len(remaining))))
    if len(destroy) >= maximum:
        destroy = set(rng.sample(sorted(destroy), maximum - 1))
    candidates = [target]
    rng.shuffle(focus)
    candidates.extend(rid for rid in focus if rid != target)
    candidate_set = set(candidates)
    remainder = [rid for rid in unscheduled if rid not in candidate_set]
    rng.shuffle(remainder)
    candidates.extend(remainder)
    return destroy | set(candidates[:maximum - len(destroy)])


def solve(instance: Instance, time_limit: float = 10.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Greedy seed + adaptive random/class/teacher/conflict CP neighborhoods.

    repair_time defaults to 0.5s (including its model build); max_requests=80.
    The total budget includes the greedy seed and all repairs. A supplied
    initial/hint Solution skips greedy construction. No local CP upper bound is
    reported as a bound for the global problem.
    """
    began = perf_counter()
    budget = max(0.0, float(time_limit))
    deadline = began + budget
    rng = random.Random(seed)
    initial = kwargs.get("initial", kwargs.get("hint"))
    initial_supplied = initial is not None
    trace = [{"time": 0.0, "objective": 0, "phase": "initial"}]
    upper = cardinality_upper_bound(instance, policy)
    if initial is None and budget > 0:
        from timetable.solvers.greedy import solve as greedy_solve
        # The first greedy order completes within the total budget; further
        # orders only within the 15 % share (a cut-off first pass previously
        # left LNS repairing a ~1/3-built schedule on 3,500-request instances).
        seed_budget = min(max(0.03, budget * 0.15), max(0.0, deadline - perf_counter()))
        initial = greedy_solve(instance, time_limit=max(0.0, deadline - perf_counter()),
                               seed=seed, policy=policy, portfolio_time=seed_budget)
    initial_assignments = dict(initial.assignments if isinstance(initial, Solution) else initial or {})
    current = Schedule(instance, policy, initial_assignments)
    best = current.assignments.copy()
    if best:
        trace.append({"time": perf_counter() - began, "objective": len(best),
                      "phase": "initial_hint" if initial_supplied else "greedy_seed"})
    viable = [r.id for r in instance.requests
              if r.eligible_teachers and valid_starts(r.duration, policy)]
    operators = ["random", "class", "teacher", "conflict"]
    weights = {operator: 1.0 for operator in operators}
    attempts, improvements, statuses = Counter(), Counter(), Counter()
    iterations = stalled = 0
    maximum = max(2, int(kwargs.get("max_requests", 80)))
    max_iterations = int(kwargs.get("max_iterations", 10_000))
    base_fraction = min(0.8, max(0.01, float(kwargs.get("destroy_fraction", 0.15))))
    repair_budget = max(0.01, float(kwargs.get("repair_time", 0.5)))
    termination = "time_limit"
    while iterations < max_iterations and len(best) < upper:
        remaining = deadline - perf_counter()
        if remaining < 0.02:
            break
        unscheduled = [rid for rid in viable if rid not in current.assignments]
        if not unscheduled:
            termination = "no schedulable unassigned requests"
            break
        operator = rng.choices(operators, weights=[weights[x] for x in operators], k=1)[0]
        fraction = min(0.65, base_fraction * (1.0 + stalled / 12.0))
        movable = _neighborhood(instance, current, unscheduled, operator,
                                rng, maximum, fraction)
        remaining = deadline - perf_counter()
        if remaining <= 0:
            break
        # Near the deadline use the available fraction; ordinary repairs are
        # deliberately short so the algorithm explores multiple neighborhoods.
        allowance = min(repair_budget, remaining)
        candidate = cp_repair(
            instance, time_limit=allowance, seed=rng.randrange(2_147_483_647),
            policy=policy, hint=current.assignments, movable=movable,
            workers=1, use_hint=bool(iterations % 3 != 2),
            max_intervals=int(kwargs.get("max_intervals", 200_000)),
        )
        iterations += 1
        attempts[operator] += 1
        statuses[candidate.status] += 1
        # Only a repair which actually covered the unrestricted full problem
        # can supply a tighter global bound; ordinarily this branch is unused.
        if candidate.info.get("full_problem") and candidate.bound is not None:
            upper = min(upper, int(candidate.bound))
        reward = 1.0
        if candidate.objective > len(best):
            current = Schedule(instance, policy, candidate.assignments)
            best = current.assignments.copy()
            improvements[operator] += 1
            stalled = 0
            reward = 6.0
            trace.append({"time": perf_counter() - began, "objective": len(best),
                          "phase": f"lns_{operator}"})
        else:
            stalled += 1
            if (candidate.objective == len(current.assignments)
                    and candidate.assignments != current.assignments
                    and rng.random() < 0.5):
                current = Schedule(instance, policy, candidate.assignments)
                reward = 2.0
        weights[operator] = 0.8 * weights[operator] + 0.2 * reward
    if len(best) == upper:
        termination = "matched_global_upper_bound"
    elif iterations >= max_iterations:
        termination = "iteration_limit"
    info = {
        "time_limit": budget, "iterations": iterations,
        "max_requests": maximum, "repair_time": repair_budget,
        "operator_attempts": dict(attempts), "operator_improvements": dict(improvements),
        "operator_weights": weights, "repair_statuses": dict(statuses),
        "termination": termination,
        "bound_source": "global cardinality relaxation or unrestricted CP solve; never a restricted repair bound",
    }
    if isinstance(initial, Solution):
        info.update(seed_objective=initial.objective, seed_wall_time=initial.wall_time)
    return Solution(best, "lns", "OPTIMAL" if len(best) == upper else "FEASIBLE",
                    perf_counter() - began, upper, seed, trace, info)
