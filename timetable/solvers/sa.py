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
from timetable.solvers.greedy import (
    _choose_placement, _fill, _prepare, _record, _result,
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
    initialization_end = min(deadline, started + min(1.0, seconds * 0.25))
    current = _initial_schedule(ctx, initialization_end, started, trace, hard_deadline=deadline)
    best = current.copy()
    initial_probability = min(0.99, max(0.02, float(kwargs.get("initial_acceptance", 0.70))))
    final_probability = min(initial_probability, max(0.0001, float(kwargs.get("final_acceptance", 0.01))))
    initial_temperature = -1.0 / math.log(initial_probability)
    final_temperature = -1.0 / math.log(final_probability)
    search_started = time.perf_counter()
    search_seconds = max(1e-9, deadline - search_started)
    iterations = accepted_better = accepted_equal = accepted_worse = rejected = 0
    proposal_counts = {"remove": 0, "relocate": 0, "destroy_repair": 0}
    stagnant = 0
    last_temperature = initial_temperature
    while time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        iterations += 1
        progress = min(1.0, max(0.0, (time.perf_counter() - search_started) / search_seconds))
        last_temperature = initial_temperature * (final_temperature / initial_temperature) ** progress
        candidate = current.copy()
        move = rng.random()
        if move < 0.15 and candidate.assignments:
            # A genuine downhill move lets the chain leave a maximal partial
            # timetable. Later repair can fill the released capacity differently.
            rid = rng.choice(list(candidate.assignments))
            candidate.remove(rid)
            proposal_counts["remove"] += 1
        elif move < 0.35 and candidate.assignments:
            rid = rng.choice(list(candidate.assignments))
            previous = candidate.remove(rid)
            choice = _choose_placement(candidate, rid, ctx, deadline,
                                       rng=rng, randomness=2.2)
            if choice is not None:
                candidate.place(rid, *choice)
            elif previous is not None:
                # The original placement remains feasible after removing only
                # this request. Restore it even if the deadline has expired.
                candidate.place(rid, previous.teacher, previous.start)
            _fill(candidate, ctx.valid_ids, ctx, deadline, strategy="randomized",
                  rng=rng, randomness=0.8,
                  on_count=lambda k: _record(trace, started, k, "sa_relocate_repair"))
            proposal_counts["relocate"] += 1
        else:
            size = min(18, max(1, 1 + stagnant // 12 + len(current.assignments) // 160))
            _, target, _ = _perturb(candidate, ctx, rng, size, iterations)
            _fill(candidate, ctx.valid_ids, ctx, deadline,
                  strategy="shortest" if iterations % 4 == 0 else "randomized",
                  rng=rng, randomness=0.8,
                  priority=() if target is None else (target,),
                  on_count=lambda k: _record(trace, started, k, "sa_destroy_repair"))
            proposal_counts["destroy_repair"] += 1
        delta = len(candidate.assignments) - len(current.assignments)
        if delta >= 0 or rng.random() < math.exp(delta / last_temperature):
            current = candidate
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
                    "final_acceptance_probability": final_probability,
                    "feasible_states_only": True,
                    "initialization_included_in_budget": True})
