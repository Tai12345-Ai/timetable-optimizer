"""Deterministic constructive portfolio for Topic 8.

The score is only a construction rule: the objective remains the number of
scheduled requests.  This is an original implementation, not FET source code.
The small private helpers are also used by ILS and simulated annealing.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import random
import time
from typing import Callable, Iterable

from timetable.core import (
    HORIZON, POLICIES, Assignment, Instance, Schedule, Solution,
    cardinality_upper_bound, mask_for, valid_starts,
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
    valid_set: frozenset[int]
    by_class: tuple[tuple[int, ...], ...]
    by_subject: tuple[tuple[int, ...], ...]


def _prepare(instance: Instance, policy: str) -> _Context:
    """Precompute domains and remaining-demand proxies once per solver call."""
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy!r}")
    starts = {d: valid_starts(d, policy) for d in set(instance.durations)}
    start_masks = {d: sum(1 << s for s in values) for d, values in starts.items()}
    boundaries = sum(1 << s for s in range(0, HORIZON, POLICIES[policy]))
    class_load = [0] * instance.n_classes
    subject_count = [0] * instance.n_subjects
    by_class_lists: list[list[int]] = [[] for _ in range(instance.n_classes)]
    by_subject_lists: list[list[int]] = [[] for _ in range(instance.n_subjects)]
    valid = []
    for r in instance.requests:
        if r.eligible_teachers and starts[r.duration]:
            valid.append(r.id)
            class_load[r.class_id] += r.duration
            subject_count[r.subject_id] += 1
            by_class_lists[r.class_id].append(r.id)
            by_subject_lists[r.subject_id].append(r.id)
    pressure = [0.0] * instance.n_teachers
    for m, count in enumerate(subject_count):
        teachers = instance.eligible_teachers[m]
        if count and teachers:
            # A singleton-qualified lesson reserves more opportunity than one
            # with many alternative teachers. This is not a new objective.
            weight = count * instance.durations[m] / (len(teachers) ** 2)
            for teacher in teachers:
                pressure[teacher] += weight
    valid_tuple = tuple(valid)
    return _Context(instance, policy, start_masks, starts, boundaries, valid_tuple,
                    class_load, subject_count, pressure,
                    cardinality_upper_bound(instance, policy),
                    frozenset(valid_tuple),
                    tuple(tuple(row) for row in by_class_lists),
                    tuple(tuple(row) for row in by_subject_lists))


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


def _dirty_pool(
    schedule: Schedule,
    ctx: _Context,
    dirty_classes: Iterable[int] = (),
    dirty_teachers: Iterable[int] = (),
    extra_ids: Iterable[int] = (),
) -> list[int]:
    """Return unscheduled valid requests touched by dirty resources or extra_ids."""
    assigned = schedule.assignments
    valid_set = ctx.valid_set
    seen: set[int] = set()
    pool: list[int] = []
    for rid in extra_ids:
        if rid not in seen and rid not in assigned and rid in valid_set:
            seen.add(rid)
            pool.append(rid)
    for c in sorted(set(dirty_classes)):
        if 0 <= c < len(ctx.by_class):
            for rid in ctx.by_class[c]:
                if rid not in seen and rid not in assigned:
                    seen.add(rid)
                    pool.append(rid)
    dirty_subjects: set[int] = set()
    teacher_subjects = ctx.instance.teacher_subjects
    for t in dirty_teachers:
        if 0 <= t < len(teacher_subjects):
            dirty_subjects.update(teacher_subjects[t])
    for m in sorted(dirty_subjects):
        for rid in ctx.by_subject[m]:
            if rid not in seen and rid not in assigned:
                seen.add(rid)
                pool.append(rid)
    return pool


def _build_teacher_owners(schedule: Schedule) -> list[list[int]]:
    """Build [teacher][period] -> assigned request id (-1 if free)."""
    inst = schedule.instance
    owners = [[-1] * HORIZON for _ in range(inst.n_teachers)]
    requests = inst.requests
    for rid, assignment in schedule.assignments.items():
        d = requests[rid].duration
        row = owners[assignment.teacher]
        for h in range(assignment.start, assignment.start + d):
            row[h] = rid
    return owners


def _set_teacher_owner(owners: list[list[int]], teacher: int, start: int, duration: int, value: int) -> None:
    row = owners[teacher]
    for h in range(start, start + duration):
        row[h] = value


def _augment_teacher_insert(
    schedule: Schedule,
    rid: int,
    ctx: _Context,
    max_depth: int = 5,
    *,
    deadline: float | None = None,
    teacher_owners: list[list[int]] | None = None,
) -> bool:
    """Insert ``rid`` at a class-free start by augmenting teacher assignments only.

    Displaced blocks keep their exact start times and classes; only their assigned
    teacher changes along a bipartite augmenting path/tree of depth <= ``max_depth``.
    Atomic: commits only if the entire augmentation succeeds with 100% feasibility.
    """
    if rid in schedule.assignments or rid not in ctx.valid_set:
        return False
    if deadline is not None and time.perf_counter() >= deadline:
        return False
    requests = ctx.instance.requests
    req = requests[rid]
    d = req.duration
    allowed = ctx.start_masks[d]
    if not allowed or not req.eligible_teachers:
        return False
    class_busy = schedule.class_busy[req.class_id]
    class_free = _free_starts(class_busy, d, allowed)
    if not class_free:
        return False

    # Depth 0: direct feasible placement without moving any existing block.
    best_direct: tuple[float, int, int] | None = None
    for t in req.eligible_teachers:
        bits = class_free & _free_starts(schedule.teacher_busy[t], d, allowed)
        if bits:
            bit = bits & -bits
            start = bit.bit_length() - 1
            score = ctx.teacher_pressure[t] / max(1, HORIZON - schedule.teacher_busy[t].bit_count())
            if best_direct is None or score < best_direct[0]:
                best_direct = (score, t, start)
    if best_direct is not None:
        _, t, s = best_direct
        schedule.place(rid, t, s)
        if teacher_owners is not None:
            _set_teacher_owner(teacher_owners, t, s, d, rid)
        return True

    if max_depth <= 0:
        return False

    owners = _build_teacher_owners(schedule) if teacher_owners is None else teacher_owners

    # Extract class-free start positions.
    starts: list[int] = []
    bits = class_free
    while bits:
        bit = bits & -bits
        bits ^= bit
        starts.append(bit.bit_length() - 1)

    # Phase 1: Multi-source BFS over single-blocker teacher augmenting chains.
    # parent[b] = (prev_rid_or_None, target_teacher, root_start_if_root)
    parent: dict[int, tuple[int | None, int, int]] = {}
    queue: deque[tuple[int, int]] = deque()
    multi_roots: list[tuple[int, int, int, int, tuple[int, ...]]] = []

    eligible = req.eligible_teachers
    teacher_cap = eligible[:24] if len(eligible) > 24 else eligible
    for s in starts:
        end = s + d
        for t in teacher_cap:
            row = owners[t]
            blockers = {row[h] for h in range(s, end) if row[h] != -1}
            n_b = len(blockers)
            if n_b == 1:
                b = next(iter(blockers))
                if b not in parent:
                    parent[b] = (None, t, s)
                    queue.append((b, 1))
            elif 2 <= n_b <= 3 and len(multi_roots) < 24:
                b_tuple = tuple(sorted(blockers))
                b_dur = sum(requests[b].duration for b in b_tuple)
                multi_roots.append((n_b, b_dur, t, s, b_tuple))

    def _try_commit_chain(leaf_b: int, leaf_t: int) -> bool:
        chain: list[tuple[int, int]] = []
        cur: int | None = leaf_b
        next_t = leaf_t
        root_t = -1
        root_s = -1
        while cur is not None:
            chain.append((cur, next_t))
            prev_b, prev_t, prev_s = parent[cur]
            if prev_b is None:
                root_t, root_s = prev_t, prev_s
                break
            next_t = prev_t
            cur = prev_b
        old_assigns = [(b, schedule.assignments[b]) for b, _ in chain]
        for b, _ in old_assigns:
            schedule.remove(b)
        placed: list[tuple[int, int, int]] = []
        ok = schedule.can_place(rid, root_t, root_s)
        if ok:
            schedule.place(rid, root_t, root_s)
            placed.append((rid, root_t, root_s))
            for (b, new_t), (_, old_a) in zip(chain, old_assigns):
                if schedule.can_place(b, new_t, old_a.start):
                    schedule.place(b, new_t, old_a.start)
                    placed.append((b, new_t, old_a.start))
                else:
                    ok = False
                    break
        if ok:
            if teacher_owners is not None:
                for b, old_a in old_assigns:
                    _set_teacher_owner(teacher_owners, old_a.teacher, old_a.start,
                                       requests[b].duration, -1)
                for p_id, p_t, p_s in placed:
                    _set_teacher_owner(teacher_owners, p_t, p_s, requests[p_id].duration, p_id)
            return True
        # Atomic rollback
        for p_id, _, _ in placed:
            schedule.remove(p_id)
        for b, old_a in old_assigns:
            schedule.place(b, old_a.teacher, old_a.start)
        return False

    visited_nodes = 0
    max_bfs_nodes = 400
    while queue and visited_nodes < max_bfs_nodes:
        if deadline is not None and visited_nodes % 32 == 0 and time.perf_counter() >= deadline:
            return False
        b, depth = queue.popleft()
        visited_nodes += 1
        r_b = requests[b]
        a_b = schedule.assignments[b]
        s_b = a_b.start
        d_b = r_b.duration
        mask_b = mask_for(s_b, d_b)
        b_teachers = r_b.eligible_teachers
        if len(b_teachers) > 24:
            b_teachers = b_teachers[:24]
        for t_next in b_teachers:
            if t_next == a_b.teacher:
                continue
            if not (schedule.teacher_busy[t_next] & mask_b):
                if _try_commit_chain(b, t_next):
                    return True
            elif depth < max_depth:
                row = owners[t_next]
                blockers = {row[h] for h in range(s_b, s_b + d_b) if row[h] != -1}
                if len(blockers) == 1:
                    b_next = next(iter(blockers))
                    if b_next not in parent:
                        parent[b_next] = (b, t_next, -1)
                        queue.append((b_next, depth + 1))

    # Phase 2: Bounded transactional multi-blocker DFS (handles 2-3 blockers on teacher).
    if not multi_roots or max_depth < 1:
        return False
    if deadline is not None and time.perf_counter() >= deadline:
        return False

    multi_roots.sort(key=lambda item: (item[0], item[1]))
    undo: list[tuple[str, int, Assignment | None]] = []
    dfs_nodes = 0
    max_dfs_nodes = 120
    dfs_depth_limit = min(max_depth, 3)

    def _tx_place(q_id: int, q_t: int, q_s: int) -> None:
        schedule.place(q_id, q_t, q_s)
        _set_teacher_owner(owners, q_t, q_s, requests[q_id].duration, q_id)
        undo.append(("remove", q_id, None))

    def _tx_remove(q_id: int) -> Assignment:
        old_a = schedule.remove(q_id)
        assert old_a is not None
        _set_teacher_owner(owners, old_a.teacher, old_a.start, requests[q_id].duration, -1)
        undo.append(("place", q_id, old_a))
        return old_a

    def _tx_rollback(checkpoint: int) -> None:
        while len(undo) > checkpoint:
            action, q_id, old_a = undo.pop()
            if action == "remove":
                removed = schedule.remove(q_id)
                if removed is not None:
                    _set_teacher_owner(owners, removed.teacher, removed.start,
                                       requests[q_id].duration, -1)
            else:
                assert old_a is not None
                schedule.place(q_id, old_a.teacher, old_a.start)
                _set_teacher_owner(owners, old_a.teacher, old_a.start,
                                   requests[q_id].duration, q_id)

    def _dfs_reassign(q_id: int, old_t: int, old_s: int, depth_left: int,
                      locked: frozenset[int]) -> bool:
        nonlocal dfs_nodes
        dfs_nodes += 1
        if dfs_nodes > max_dfs_nodes:
            return False
        if deadline is not None and dfs_nodes % 16 == 0 and time.perf_counter() >= deadline:
            return False
        r_q = requests[q_id]
        d_q = r_q.duration
        mask_q = mask_for(old_s, d_q)
        q_teachers = r_q.eligible_teachers
        if len(q_teachers) > 20:
            q_teachers = q_teachers[:20]
        # Direct free teacher first.
        for t_new in q_teachers:
            if t_new == old_t:
                continue
            if not (schedule.teacher_busy[t_new] & mask_q):
                _tx_place(q_id, t_new, old_s)
                return True
        if depth_left <= 1:
            return False
        # Recursive displacement of 1-2 blockers on another teacher.
        for t_new in q_teachers:
            if t_new == old_t:
                continue
            row = owners[t_new]
            b_set = {row[h] for h in range(old_s, old_s + d_q) if row[h] != -1}
            if not b_set or len(b_set) > 2 or not b_set.isdisjoint(locked):
                continue
            cp = len(undo)
            removed_info = [(b_id, _tx_remove(b_id)) for b_id in sorted(b_set)]
            _tx_place(q_id, t_new, old_s)
            next_locked = locked | {q_id} | b_set
            if all(_dfs_reassign(b_id, oa.teacher, oa.start, depth_left - 1, next_locked)
                   for b_id, oa in removed_info):
                return True
            _tx_rollback(cp)
        return False

    for _, _, t, s, b_tuple in multi_roots[:12]:
        if dfs_nodes >= max_dfs_nodes or (deadline is not None and time.perf_counter() >= deadline):
            break
        cp = len(undo)
        removed_info = [(b_id, _tx_remove(b_id)) for b_id in b_tuple]
        _tx_place(rid, t, s)
        locked = frozenset({rid, *b_tuple})
        if all(_dfs_reassign(b_id, oa.teacher, oa.start, dfs_depth_limit, locked)
               for b_id, oa in removed_info):
            undo.clear()
            return True
        _tx_rollback(cp)

    return False


def _result(schedule: Schedule, ctx: _Context, method: str, started: float,
            seed: int, trace: list[dict], info: dict) -> Solution:
    objective = len(schedule.assignments)
    _record(trace, started, objective, "final")
    merged = {"bound_source": "shared capacity relaxation", **info}
    merged.setdefault(
        "optimality_reason",
        "incumbent meets upper bound" if objective == ctx.upper_bound else None,
    )
    return Solution(schedule.assignments.copy(), method=method,
                    status="OPTIMAL" if objective == ctx.upper_bound else "FEASIBLE",
                    wall_time=time.perf_counter() - started, bound=float(ctx.upper_bound),
                    seed=seed, trace=trace, info=merged)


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
