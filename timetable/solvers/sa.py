"""Simulated annealing over feasible partial timetables.

Neighbors change teachers/times or destroy and greedily repair part of a
schedule.  Occasionally leaving a request unassigned makes real downhill
cardinality moves possible.  The best feasible state is always preserved.
"""
from __future__ import annotations

import math
import random
import time

from timetable.core import Instance, Schedule, Solution
from timetable.solvers import _budget as budget
from timetable.solvers.greedy import (
    _choose_placement, _dirty_pool, _fill, _prepare, _record, _result,
)
from timetable.solvers.ils import _initial_schedule, _perturb


def solve(instance: Instance, time_limit: float = 5.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Anneal the number of unassigned requests, including plateau moves.

    The default initial temperature gives probability 0.70 of accepting a
    loss of one scheduled request; the final temperature gives probability
    0.01. Cooling follows elapsed search time, not machine-dependent iteration
    counts. Initialization is part of the total wall-time allowance.
    """
    started = time.perf_counter()
    seconds = max(0.0, float(time_limit))
    deadline = started + seconds
    rng = random.Random(seed)
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    initialization_end = min(deadline, started + budget.share(seconds, budget.INIT))
    current = _initial_schedule(ctx, initialization_end, started, trace, hard_deadline=deadline)
    best = current.copy()
    initial_probability = min(0.99, max(0.02, float(kwargs.get("initial_acceptance", 0.70))))
    final_probability = min(initial_probability, max(0.0001, float(kwargs.get("final_acceptance", 0.01))))
    # Move mix: ``remove_share`` pure removals, 20 % relocations, rest destroy/repair.
    remove_share = min(0.6, max(0.0, float(kwargs.get("remove_share", 0.15))))
    initial_temperature = -1.0 / math.log(initial_probability)
    final_temperature = -1.0 / math.log(final_probability)
    search_started = time.perf_counter()
    search_seconds = max(1e-9, deadline - search_started)
    iterations = accepted_better = accepted_equal = accepted_worse = rejected = 0
    proposal_counts = {"remove": 0, "relocate": 0, "destroy_repair": 0}
    stagnant = 0
    last_temperature = initial_temperature
    open_classes: set[int] = set()
    open_teachers: set[int] = set()
    while time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        iterations += 1
        now = time.perf_counter()
        progress = min(1.0, max(0.0, (now - search_started) / search_seconds))
        last_temperature = initial_temperature * (final_temperature / initial_temperature) ** progress
        candidate = current.copy()
        move = rng.random()
        move_kind = "destroy_repair"
        removed_c: int | None = None
        removed_t: int | None = None
        step_deadline = min(deadline, now + budget.share(seconds, budget.MOVE))
        if move < remove_share and candidate.assignments:
            # A genuine downhill move lets the chain leave a maximal partial
            # timetable. Later repair can fill the released capacity differently.
            move_kind = "remove"
            rid = rng.choice(list(candidate.assignments))
            prev = candidate.remove(rid)
            removed_c = ctx.instance.requests[rid].class_id
            removed_t = prev.teacher if prev is not None else None
            proposal_counts["remove"] += 1
        elif move < remove_share + 0.20 and candidate.assignments:
            move_kind = "relocate"
            rid = rng.choice(list(candidate.assignments))
            previous = candidate.remove(rid)
            choice = _choose_placement(candidate, rid, ctx, step_deadline,
                                       rng=rng, randomness=2.2)
            dirty_c = set(open_classes)
            dirty_t = set(open_teachers)
            dirty_c.add(ctx.instance.requests[rid].class_id)
            if previous is not None:
                dirty_t.add(previous.teacher)
            if choice is not None:
                candidate.place(rid, *choice)
                dirty_t.add(choice[0])
            elif previous is not None:
                # The original placement remains feasible after removing only
                # this request. Restore it even if the deadline has expired.
                candidate.place(rid, previous.teacher, previous.start)
            pool = _dirty_pool(candidate, ctx, dirty_c, dirty_t)
            _fill(candidate, pool, ctx, step_deadline, strategy="randomized",
                  rng=rng, randomness=0.8,
                  on_count=lambda k: _record(trace, started, k, "sa_relocate_repair"))
            proposal_counts["relocate"] += 1
        else:
            size = min(18, max(1, 1 + stagnant // 12 + len(current.assignments) // 160))
            dirty_c = set(open_classes)
            dirty_t = set(open_teachers)
            _, target, _ = _perturb(candidate, ctx, rng, size, iterations,
                                    dirty_classes=dirty_c, dirty_teachers=dirty_t)
            extra = () if target is None else (target,)
            pool = _dirty_pool(candidate, ctx, dirty_c, dirty_t, extra)
            _fill(candidate, pool, ctx, step_deadline,
                  strategy="shortest" if iterations % 4 == 0 else "randomized",
                  rng=rng, randomness=0.8,
                  priority=extra,
                  on_count=lambda k: _record(trace, started, k, "sa_destroy_repair"))
            proposal_counts["destroy_repair"] += 1
        delta = len(candidate.assignments) - len(current.assignments)
        if delta >= 0 or rng.random() < math.exp(delta / last_temperature):
            current = candidate
            if move_kind == "remove":
                if removed_c is not None:
                    open_classes.add(removed_c)
                if removed_t is not None:
                    open_teachers.add(removed_t)
            elif time.perf_counter() < step_deadline:
                open_classes.clear()
                open_teachers.clear()
            if delta > 0:
                accepted_better += 1
            elif delta == 0:
                accepted_equal += 1
            else:
                accepted_worse += 1
        else:
            rejected += 1
        if len(candidate.assignments) > len(best.assignments):
            # Any candidate above the global incumbent also improves current,
            # so it is necessarily accepted by the Metropolis rule.
            best = candidate.copy()
            stagnant = 0
            _record(trace, started, len(best.assignments), "sa_incumbent")
        else:
            stagnant += 1
    return _result(best, ctx, "sa", started, seed, trace,
                   {"iterations": iterations, "accepted_better": accepted_better,
                    "accepted_equal": accepted_equal, "accepted_worse": accepted_worse,
                    "rejected": rejected, "proposals": proposal_counts,
                    "initial_temperature": initial_temperature,
                    "target_final_temperature": final_temperature,
                    "last_temperature": last_temperature,
                    "temperature_calibration_loss": 1,
                    "initial_acceptance_probability": initial_probability,
                    "remove_share": remove_share,
                    "final_acceptance_probability": final_probability,
                    "feasible_states_only": True,
                    "initialization_included_in_budget": True})
