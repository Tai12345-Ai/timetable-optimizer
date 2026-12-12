"""Adaptive Conflict-Cluster CP-LNS / Fix-and-Optimize for Topic 8.

Combines ALNS operator selection with structured Fix-and-Optimize neighborhoods
(Dorneles et al. 2014) and exhausted-neighborhood caching (Demirovic & Musliu
2017):
  * Fast O(duration) blocker lookup via period owner arrays (replacing O(K) scans).
  * VNS-style progressive neighborhood sizing: starts with compact conflict
    clusters around unscheduled requests (fast exact CP-SAT repair), expanding
    only when stalled.
  * Caches proven-exhausted neighborhoods (where CP-SAT proved no +1 gain
    exists given the fixed boundary masks) to avoid wasted re-solving.
  * Never leaks restricted subproblem bounds as global optimality certificates.
"""
from __future__ import annotations

from collections import Counter
import random
from time import perf_counter

from timetable.core import HORIZON, Instance, Schedule, Solution, cardinality_upper_bound, valid_starts
from timetable.solvers.cp_sat import solve as cp_repair


class _OwnerIndex:
    """O(duration) blocker lookup without scanning all schedule assignments."""

    def __init__(self, schedule: Schedule) -> None:
        inst = schedule.instance
        self.inst = inst
        self.classes = [[-1] * HORIZON for _ in range(inst.n_classes)]
        self.teachers = [[-1] * HORIZON for _ in range(inst.n_teachers)]
        for rid, a in schedule.assignments.items():
            req = inst.requests[rid]
            c_row = self.classes[req.class_id]
            t_row = self.teachers[a.teacher]
            for h in range(a.start, a.start + req.duration):
                c_row[h] = rid
                t_row[h] = rid

    def blockers(self, rid: int, teacher: int, start: int) -> set[int]:
        req = self.inst.requests[rid]
        end = start + req.duration
        res = set(self.classes[req.class_id][start:end])
        res.update(self.teachers[teacher][start:end])
        res.discard(-1)
        res.discard(rid)
        return res


def _merge_seed_trace(trace: list[dict], seed_solution: Solution | None, offset: float) -> None:
    if not isinstance(seed_solution, Solution) or not seed_solution.trace:
        return
    for item in seed_solution.trace:
        obj = int(item["objective"])
        if obj > trace[-1]["objective"]:
            trace.append({"time": max(trace[-1]["time"], offset + float(item["time"])),
                          "objective": obj, "phase": f"seed_{item.get('phase', 'greedy')}"})


def _neighborhood(instance: Instance, schedule: Schedule, owners: _OwnerIndex,
                  unscheduled: list[int], operator: str, rng: random.Random,
                  maximum: int, fraction: float) -> tuple[set[int], int]:
    assigned = list(schedule.assignments)
    ranked = sorted(unscheduled, key=lambda rid: (
        len(instance.requests[rid].eligible_teachers),
        instance.requests[rid].duration, rid))
    pool = ranked[:max(1, len(ranked) // 3)] if rng.random() < 0.7 else ranked
    target = rng.choice(pool)
    request = instance.requests[target]
    target_teachers = set(request.eligible_teachers)
    destroy_count = min(len(assigned), max(2, int(maximum * 0.65)),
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
        starts = valid_starts(request.duration, schedule.policy)
        teachers = list(request.eligible_teachers)
        if len(teachers) > 12:
            teachers = rng.sample(teachers, 12)
        scored = []
        for t in teachers:
            for s in starts:
                b = owners.blockers(target, t, s)
                scored.append((len(b), b))
        scored.sort(key=lambda item: item[0])
        # Take blockers of the tightest few candidate slots plus 1-hop class/teacher neighbors.
        involved_classes = {request.class_id}
        involved_teachers = set(teachers[:4])
        for _, b in scored[:6]:
            if len(destroy) + len(b) <= destroy_count:
                destroy.update(b)
                for bid in b:
                    involved_classes.add(instance.requests[bid].class_id)
                    involved_teachers.add(schedule.assignments[bid].teacher)
            if len(destroy) >= destroy_count:
                break
        if len(destroy) < destroy_count:
            hop = [rid for rid in assigned if rid not in destroy and (
                instance.requests[rid].class_id in involved_classes
                or schedule.assignments[rid].teacher in involved_teachers)]
            rng.shuffle(hop)
            destroy.update(hop[:destroy_count - len(destroy)])
        focus = [rid for rid in unscheduled
                 if instance.requests[rid].class_id in involved_classes
                 or involved_teachers.intersection(instance.requests[rid].eligible_teachers)]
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
    return destroy | set(candidates[:maximum - len(destroy)]), target


def _neighborhood_signature(instance: Instance, schedule: Schedule, movable: set[int]) -> tuple:
    """Signature of movable IDs plus the fixed boundary masks of their touched resources."""
    classes = sorted({instance.requests[rid].class_id for rid in movable})
    teachers = sorted({t for rid in movable for t in instance.requests[rid].eligible_teachers})
    c_masks = []
    t_masks = []
    # Compute fixed masks by XORing out movable assignments from schedule masks.
    c_rem = {}
    t_rem = {}
    for rid in movable:
        a = schedule.assignments.get(rid)
        if a is not None:
            r = instance.requests[rid]
            mask = ((1 << r.duration) - 1) << a.start
            c_rem[r.class_id] = c_rem.get(r.class_id, 0) | mask
            t_rem[a.teacher] = t_rem.get(a.teacher, 0) | mask
    for c in classes:
        c_masks.append(schedule.class_busy[c] & ~c_rem.get(c, 0))
    for t in teachers:
        t_masks.append(schedule.teacher_busy[t] & ~t_rem.get(t, 0))
    return (frozenset(movable), tuple(c_masks), tuple(t_masks))


def solve(instance: Instance, time_limit: float = 10.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Greedy seed + adaptive Conflict-Cluster / Fix-and-Optimize CP-LNS."""
    began = perf_counter()
    budget = max(0.0, float(time_limit))
    deadline = began + budget
    rng = random.Random(seed)
    initial = kwargs.get("initial", kwargs.get("hint"))
    initial_supplied = initial is not None
    trace = [{"time": 0.0, "objective": 0, "phase": "initial"}]
    upper = cardinality_upper_bound(instance, policy)
    if initial is None and budget > 0:
        seed_began = perf_counter()
        from timetable.solvers.greedy import solve as greedy_solve
        # Whole Greedy portfolio by default (see cp_sat.py).
        initial = greedy_solve(instance, time_limit=max(0.0, deadline - perf_counter()),
                               seed=seed, policy=policy,
                               portfolio_time=kwargs.get("seed_portfolio_time"))
        _merge_seed_trace(trace, initial, seed_began - began)
    initial_assignments = dict(initial.assignments if isinstance(initial, Solution) else initial or {})
    current = Schedule(instance, policy, initial_assignments)
    best = current.assignments.copy()
    if len(best) > trace[-1]["objective"]:
        trace.append({"time": perf_counter() - began, "objective": len(best),
                      "phase": "initial_hint" if initial_supplied else "greedy_seed"})
    viable = [r.id for r in instance.requests
              if r.eligible_teachers and valid_starts(r.duration, policy)]
    operators = ["conflict", "class", "teacher", "random"]
    weights = {"conflict": 1.4, "class": 1.1, "teacher": 1.1, "random": 0.8}
    attempts, improvements, statuses = Counter(), Counter(), Counter()
    iterations = stalled = cache_skips = 0
    max_cap = max(2, int(kwargs.get("max_requests", 80)))
    max_iterations = int(kwargs.get("max_iterations", 10_000))
    base_fraction = min(0.8, max(0.01, float(kwargs.get("destroy_fraction", 0.12))))
    # CP repair time limit: 9 % of the budget (0.45 s at 5 s) unless given.
    repair_budget = max(0.01, float(kwargs.get("repair_time", 0.09 * budget)))
    exhausted_cache: set[tuple] = set()
    owners = _OwnerIndex(current)
    termination = "time_limit"
    # Largest seen excess of a repair's wall time over its CP time limit (model
    # building is outside that limit); no repair starts unless it fits.
    overhead = 0.0

    while iterations < max_iterations and len(best) < upper:
        remaining = deadline - perf_counter()
        if remaining < 0.02 + overhead:
            break
        unscheduled = [rid for rid in viable if rid not in current.assignments]
        if not unscheduled:
            termination = "no schedulable unassigned requests"
            break
        operator = rng.choices(operators, weights=[weights[x] for x in operators], k=1)[0]
        # VNS-style progressive neighborhood growth: compact clusters first, wider when stalled.
        if max_cap <= 24 or len(viable) <= max_cap:
            cur_max = max_cap
        else:
            scale = min(1.0, 0.35 + 0.06 * stalled)
            cur_max = max(20, min(max_cap, int(round(max_cap * scale))))
        fraction = min(0.65, base_fraction * (1.0 + stalled / 10.0))
        movable, _ = _neighborhood(instance, current, owners, unscheduled, operator,
                                   rng, cur_max, fraction)
        sig = _neighborhood_signature(instance, current, movable)
        if sig in exhausted_cache:
            cache_skips += 1
            stalled += 1
            continue
        remaining = deadline - perf_counter() - overhead
        if remaining <= 0:
            break
        allowance = min(repair_budget * (0.55 if cur_max < max_cap * 0.6 else 1.0), remaining)
        repair_began = perf_counter()
        use_diversify = (iterations % 4 == 3)
        candidate = cp_repair(
            instance, time_limit=allowance, seed=rng.randrange(2_147_483_647),
            policy=policy, hint=current.assignments, movable=movable,
            workers=1, use_hint=not use_diversify,
            require_improvement=not use_diversify and len(movable) < len(viable),
            max_intervals=int(kwargs.get("max_intervals", 200_000)),
        )
        overhead = max(overhead, perf_counter() - repair_began - allowance)
        iterations += 1
        attempts[operator] += 1
        statuses[candidate.status] += 1
        if candidate.info.get("full_problem") and candidate.bound is not None:
            upper = min(upper, int(candidate.bound))
        reward = 1.0
        if candidate.objective > len(best):
            current = Schedule(instance, policy, candidate.assignments)
            best = current.assignments.copy()
            owners = _OwnerIndex(current)
            improvements[operator] += 1
            stalled = 0
            reward = 6.0
            trace.append({"time": perf_counter() - began, "objective": len(best),
                          "phase": f"lns_{operator}"})
        else:
            stalled += 1
            if (candidate.info.get("neighborhood_exhausted")
                    or (candidate.info.get("solver_status") == "OPTIMAL"
                        and candidate.objective == len(current.assignments))):
                if len(exhausted_cache) < 2048:
                    exhausted_cache.add(sig)
            if (candidate.objective == len(current.assignments)
                    and candidate.assignments != current.assignments
                    and rng.random() < 0.5):
                current = Schedule(instance, policy, candidate.assignments)
                owners = _OwnerIndex(current)
                reward = 2.0
        weights[operator] = max(0.2, 0.8 * weights[operator] + 0.2 * reward)

    if len(best) == upper:
        termination = "matched_global_upper_bound"
    elif iterations >= max_iterations:
        termination = "iteration_limit"
    info = {
        "time_limit": budget, "iterations": iterations,
        "max_requests": max_cap, "repair_time": repair_budget,
        "operator_attempts": dict(attempts), "operator_improvements": dict(improvements),
        "operator_weights": weights, "repair_statuses": dict(statuses),
        "exhausted_cache_size": len(exhausted_cache), "cache_skips": cache_skips,
        "termination": termination,
        "bound_source": "global cardinality relaxation or unrestricted CP solve; never a restricted repair bound",
    }
    if isinstance(initial, Solution):
        info.update(seed_objective=initial.objective, seed_wall_time=initial.wall_time)
    return Solution(best, "lns", "OPTIMAL" if len(best) == upper else "FEASIBLE",
                    perf_counter() - began, upper, seed, trace, info)
