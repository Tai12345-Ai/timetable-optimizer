"""Deterministic constructive portfolio for Topic 8.

The score is only a construction rule: the objective remains the number of
scheduled requests.  This is an original implementation, not FET source code.
The small private helpers are also used by ILS and simulated annealing.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
import time
from typing import Callable, Iterable

from timetable.core import (
    HORIZON, POLICIES, Instance, Schedule, Solution,
    cardinality_upper_bound, valid_starts,
)

_FULL = (1 << HORIZON) - 1


@dataclass
class _Context:
    instance: Instance
    policy: str
    start_masks: dict[int, int]
    starts: dict[int, tuple[int, ...]]
    boundaries: int
    valid_ids: tuple[int, ...]
    class_load: list[int]
    subject_count: list[int]
    teacher_pressure: list[float]
    upper_bound: int


def _prepare(instance: Instance, policy: str) -> _Context:
    """Precompute domains and remaining-demand proxies once per solver call."""
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy!r}")
    starts = {d: valid_starts(d, policy) for d in set(instance.durations)}
    start_masks = {d: sum(1 << s for s in values) for d, values in starts.items()}
    boundaries = sum(1 << s for s in range(0, HORIZON, POLICIES[policy]))
    class_load = [0] * instance.n_classes
    subject_count = [0] * instance.n_subjects
    valid = []
    for r in instance.requests:
        if r.eligible_teachers and starts[r.duration]:
            valid.append(r.id)
            class_load[r.class_id] += r.duration
            subject_count[r.subject_id] += 1
    pressure = [0.0] * instance.n_teachers
    for m, count in enumerate(subject_count):
        teachers = instance.eligible_teachers[m]
        if count and teachers:
            # A singleton-qualified lesson reserves more opportunity than one
            # with many alternative teachers. This is not a new objective.
            weight = count * instance.durations[m] / (len(teachers) ** 2)
            for teacher in teachers:
                pressure[teacher] += weight
    return _Context(instance, policy, start_masks, starts, boundaries, tuple(valid),
                    class_load, subject_count, pressure,
                    cardinality_upper_bound(instance, policy))


def _free_starts(busy: int, duration: int, allowed: int) -> int:
    """Bit s is set iff a duration-long interval can begin at s."""
    free = _FULL & ~busy
    result = free & allowed
    for offset in range(1, duration):
        result &= free >> offset
        if not result:
            break
    return result


def _runs(busy: int, boundaries: int) -> int:
    """Count free runs, treating session/day boundaries as separators."""
    free = _FULL & ~busy
    return (free & (~(free << 1) | boundaries)).bit_count()


def _choose_placement(
    schedule: Schedule, rid: int, ctx: _Context, deadline: float,
    *, pressure: list[float] | None = None, rng: random.Random | None = None,
    randomness: float = 0.0,
) -> tuple[int, int] | None:
    """Find a feasible placement preserving packing and scarce teacher time."""
    if rid in schedule.assignments or time.perf_counter() >= deadline:
        return None
    request = ctx.instance.requests[rid]
    allowed = ctx.start_masks[request.duration]
    if not allowed or not request.eligible_teachers:
        return None
    class_busy = schedule.class_busy[request.class_id]
    if HORIZON - class_busy.bit_count() < request.duration:
        return None
    class_runs = _runs(class_busy, ctx.boundaries)
    pressure = ctx.teacher_pressure if pressure is None else pressure
    span_mask = (1 << request.duration) - 1
    best = None
    best_score = float("inf")
    evaluated = 0
    feasible_teachers = []
    for index, teacher in enumerate(request.eligible_teachers):
        teacher_busy = schedule.teacher_busy[teacher]
        bits = _free_starts(class_busy | teacher_busy, request.duration, allowed)
        if not bits:
            continue
        free_teacher = HORIZON - teacher_busy.bit_count()
        base = pressure[teacher] / max(1, free_teacher)
        base += 0.12 * teacher_busy.bit_count() / HORIZON
        feasible_teachers.append((base, teacher, bits))
        if index % 16 == 15 and time.perf_counter() >= deadline:
            break
    # Screen every teacher for feasibility, but restrict the more expensive
    # placement scoring. This avoids T*60 scoring work on fully qualified,
    # 10,000-request instances; it does not discard a request that has an option.
    feasible_teachers.sort(key=lambda item: (item[0], item[1]))
    for base, teacher, bits in feasible_teachers[:12]:
        teacher_busy = schedule.teacher_busy[teacher]
        old_runs = class_runs + _runs(teacher_busy, ctx.boundaries)
        # The endpoints of a feasible-start run avoid splitting a common free
        # block. Include session/day boundaries explicitly (especially d=1).
        edges = bits & (~(bits << 1) | ~(bits >> 1))
        block_edges = ctx.boundaries | (ctx.boundaries << (POLICIES[ctx.policy] - request.duration))
        preferred = edges | (bits & block_edges)
        if rng is not None and randomness:
            # Random search also sees interior placements, preserving a wider
            # neighborhood than the deterministic packing construction.
            remaining = bits & ~preferred
            interior = []
            while remaining:
                bit = remaining & -remaining
                remaining ^= bit
                interior.append(bit)
            for bit in rng.sample(interior, min(6, len(interior))):
                preferred |= bit
        bits = preferred
        while bits:
            bit = bits & -bits
            bits ^= bit
            start = bit.bit_length() - 1
            mask = span_mask << start
            fragmentation = (_runs(class_busy | mask, ctx.boundaries)
                             + _runs(teacher_busy | mask, ctx.boundaries) - old_runs)
            score = (base + 2.0 * fragmentation
                     + 0.003 * (start % POLICIES[ctx.policy]) + 0.00001 * start)
            if rng is not None and randomness:
                score += rng.uniform(-randomness, randomness)
            # Stable iteration and strict comparison make the pure greedy
            # placement deterministic even if scores tie.
            if score < best_score:
                best_score, best = score, (teacher, start)
            evaluated += 1
            if evaluated % 64 == 0 and time.perf_counter() >= deadline:
                return best
    return best


def _option_count(schedule: Schedule, rid: int, ctx: _Context) -> int:
    request = ctx.instance.requests[rid]
    class_busy = schedule.class_busy[request.class_id]
    allowed = ctx.start_masks[request.duration]
    if not allowed or HORIZON - class_busy.bit_count() < request.duration:
        return 0
    return sum(_free_starts(class_busy | schedule.teacher_busy[t], request.duration,
                           allowed).bit_count() for t in request.eligible_teachers)


def _order_ids(ids: Iterable[int], ctx: _Context, strategy: str,
               rng: random.Random | None = None) -> list[int]:
    requests = ctx.instance.requests
    if strategy == "shortest":
        key = lambda rid: (requests[rid].duration, len(requests[rid].eligible_teachers),
                           -ctx.class_load[requests[rid].class_id], rid)
    elif strategy == "demand":
        key = lambda rid: (len(requests[rid].eligible_teachers)
                           / max(1, ctx.subject_count[requests[rid].subject_id]),
                           requests[rid].duration, rid)
    elif strategy == "longest":
        key = lambda rid: (len(requests[rid].eligible_teachers),
                           -requests[rid].duration, rid)
    elif strategy == "randomized" and rng is not None:
        # Randomized priorities rather than an arbitrary input-order shuffle:
        # short requests and scarce qualifications still tend to come first.
        weights = {rid: (requests[rid].duration
                         * len(requests[rid].eligible_teachers) ** 0.35
                         * rng.uniform(0.45, 1.55)) for rid in ids}
        return sorted(weights, key=lambda rid: (weights[rid], rid))
    else:
        key = lambda rid: (len(requests[rid].eligible_teachers), requests[rid].duration,
                           -ctx.class_load[requests[rid].class_id], rid)
    return sorted(ids, key=key)


def _fill(
    schedule: Schedule, ids: Iterable[int], ctx: _Context, deadline: float,
    *, strategy: str = "scarcity", rng: random.Random | None = None,
    randomness: float = 0.0, on_count: Callable[[int], None] | None = None,
    priority: Iterable[int] = (),
) -> int:
    """Monotonically insert requests; every intermediate schedule is feasible."""
    if time.perf_counter() >= deadline:
        return 0
    pool = [rid for rid in ids if rid not in schedule.assignments
            and ctx.start_masks[ctx.instance.requests[rid].duration]
            and ctx.instance.requests[rid].eligible_teachers]
    order = _order_ids(pool, ctx, strategy, rng)
    pool_set = set(pool)
    priority = [rid for rid in priority if rid in pool_set]
    if priority:
        chosen = set(priority)
        order = priority + [rid for rid in order if rid not in chosen]
    pressure = [0.0] * ctx.instance.n_teachers
    for rid in pool:
        r = ctx.instance.requests[rid]
        share = r.duration / (len(r.eligible_teachers) ** 2)
        for teacher in r.eligible_teachers:
            pressure[teacher] += share
    inserted = 0
    position = 0
    while position < len(order) and time.perf_counter() < deadline:
        if strategy == "mrv":
            # Windowed MRV avoids O(L^2) full rescoring on 10,000 requests.
            end = min(position + 12, len(order))
            selected = min(range(position, end), key=lambda index: (
                _option_count(schedule, order[index], ctx),
                ctx.instance.requests[order[index]].duration, order[index]))
            order[position], order[selected] = order[selected], order[position]
        rid = order[position]
        position += 1
        r = ctx.instance.requests[rid]
        choice = _choose_placement(schedule, rid, ctx, deadline, pressure=pressure,
                                   rng=rng, randomness=randomness)
        # The current request is no longer future demand, whether inserted or
        # skipped. A different portfolio pass can reconsider skipped requests.
        share = r.duration / (len(r.eligible_teachers) ** 2)
        for teacher in r.eligible_teachers:
            pressure[teacher] = max(0.0, pressure[teacher] - share)
        if choice is not None:
            schedule.place(rid, *choice)
            inserted += 1
            if on_count is not None:
                on_count(len(schedule.assignments))
    return inserted


def _record(trace: list[dict], started: float, objective: int, phase: str) -> None:
    """A compact, strictly improving incumbent trace.

    Dense bursts are thinned to buckets of at most 10 ms: the last point is
    replaced only while it lies within 10 ms of the point before it. (An
    earlier version compared with the last point itself, so a construction
    inserting a request every few milliseconds collapsed into ONE point at its
    very end, and anytime curves reported 0 for most of the construction.)
    A value is never moved to a time earlier than when it was reached.
    """
    if trace and objective <= trace[-1]["objective"]:
        return
    item = {"time": max(0.0, time.perf_counter() - started),
            "objective": objective, "phase": phase}
    if len(trace) > 2 and item["time"] - trace[-2]["time"] < 0.01:
        trace[-1] = item
    else:
        trace.append(item)


# Cheap orders first: on 3,500-request instances one pass costs about 0.85 s
# (``mrv`` about 2.3 s), and the best order differs between instances.
PORTFOLIO = ("scarcity", "shortest", "demand", "longest", "mrv")


def _construct(ctx: _Context, deadline: float, started: float, trace: list[dict], *,
               soft_deadline: float | None = None,
               strategies: tuple[str, ...] = PORTFOLIO, phase_prefix: str = "",
               counts: dict[str, int] | None = None) -> Schedule:
    """Best schedule of a constructive portfolio.

    The FIRST strategy always runs to completion unless the hard ``deadline``
    expires, so a caller never starts its search from a half-built schedule
    merely because its preferred initialization share was too small. Further
    strategies start only before ``soft_deadline`` and stop at it.
    """
    soft = deadline if soft_deadline is None else min(deadline, soft_deadline)
    best = Schedule(ctx.instance, ctx.policy)
    for index, strategy in enumerate(strategies):
        limit = deadline if index == 0 else soft
        if time.perf_counter() >= limit or len(best.assignments) == ctx.upper_bound:
            break
        candidate = Schedule(ctx.instance, ctx.policy)
        _fill(candidate, ctx.valid_ids, ctx, limit, strategy=strategy,
              on_count=lambda k, phase=phase_prefix + strategy: _record(trace, started, k, phase))
        if counts is not None:
            counts[strategy] = len(candidate.assignments)
        if len(candidate.assignments) > len(best.assignments):
            best = candidate
    return best


def _result(schedule: Schedule, ctx: _Context, method: str, started: float,
            seed: int, trace: list[dict], info: dict) -> Solution:
    objective = len(schedule.assignments)
    _record(trace, started, objective, "final")
    return Solution(schedule.assignments.copy(), method=method,
                    status="OPTIMAL" if objective == ctx.upper_bound else "FEASIBLE",
                    wall_time=time.perf_counter() - started, bound=float(ctx.upper_bound),
                    seed=seed, trace=trace,
                    info={**info, "bound_source": "shared capacity relaxation",
                          "optimality_reason": "incumbent meets upper bound"
                          if objective == ctx.upper_bound else None})


def solve(instance: Instance, time_limit: float = 2.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Take the best of fixed greedy orders within one shared time budget.

    No random choices are used here; ``seed`` is retained for a uniform API.
    If time expires during construction, its feasible partial result is kept.

    ``portfolio_time`` (optional, seconds) is used by warm starts: the first
    order still runs to completion within ``time_limit``, but further orders
    only run during the first ``portfolio_time`` seconds.
    """
    started = time.perf_counter()
    deadline = started + max(0.0, float(time_limit))
    portfolio_time = kwargs.get("portfolio_time")
    soft = None if portfolio_time is None else started + max(0.0, float(portfolio_time))
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    counts: dict[str, int] = {}
    best = _construct(ctx, deadline, started, trace, soft_deadline=soft, counts=counts)
    return _result(best, ctx, "greedy", started, seed, trace,
                   {"variants_completed_or_started": counts, "variant_order": list(PORTFOLIO),
                    "placement_rule": "packing plus future scarce-teacher demand",
                    "mrv_window": 12, "placement_teacher_candidates": 12,
                    "stochastic": False})
