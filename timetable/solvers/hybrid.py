"""HYB: ILS + SA acceptance + exact special cases (+ optional Kempe / window repair).

A hybrid for Topic 8 assembled from the literature review and kept only where
ablation on this project showed it does not hurt:

* exact special cases first: if every schedulable lesson lasts 1 period, or
  every one fills a whole policy block, the instance is solved to optimality by
  max flow + Konig edge colouring (timetable.bounds.exact_uniform);
* core: the project's ILS (ejection chains, FET/KHE style, destroy/repair);
* acceptance: simulated-annealing rule on the cardinality (GOAL combines SA and
  ILS; default ``acceptance="sa"``, ``"ils"`` restores the plain ILS rule);
* optional operators (``operators=``), all feasible-by-construction:
  - "kempe": session Kempe chains (GOAL; Lu & Hao 2010). Pick two sessions
    and a seed resource; the connected component of blocks in those sessions
    sharing a class or a teacher swaps sessions. Always feasible, K-neutral;
  - "mirror": reflect a connected component inside one session;
  - "window": exact CP-SAT re-packing of a resource-pair week or a session
    window (fix-and-optimize, Dorneles et al. 2014; Demirovic & Musliu 2017);
  - adaptive (ALNS-style) weights choose among the active operators;
* optional ``breakout=True``: requests that stay unscheduled get priority;
* optional ``bound_share>0``: spend that share of the budget on the
  configuration relaxation (timetable.bounds) and stop at the proven bound.

Ablation (6 large instances, 3-4 seeds, 5 s and 20 s) found Kempe, mirror and
window repair did NOT improve on plain ILS, so they are off by default.
Only feasible partial schedules are ever stored; the best one is returned.
"""
from __future__ import annotations

from collections import defaultdict
import math
import random
import time

from timetable.core import HORIZON, POLICIES, Instance, Schedule, Solution, valid_starts
from timetable.solvers.greedy import _prepare, _record, _result
from timetable.solvers.ils import _improve, _initial_schedule, _perturb


def _unit(policy: str) -> int | None:
    """Window length closed under every block (no block crosses it)."""
    return None if policy == "week" else POLICIES[policy]


def _component(schedule: Schedule, windows: set[int], unit: int, seed_class: int | None,
               seed_teacher: int | None) -> list[int]:
    inst = schedule.instance
    by_class, by_teacher = defaultdict(list), defaultdict(list)
    for rid, a in schedule.assignments.items():
        if a.start // unit in windows:
            by_class[inst.requests[rid].class_id].append(rid)
            by_teacher[a.teacher].append(rid)
    seen_c, seen_t, blocks = set(), set(), set()
    stack = []
    if seed_class is not None:
        stack.append(("c", seed_class))
    if seed_teacher is not None:
        stack.append(("t", seed_teacher))
    while stack:
        kind, node = stack.pop()
        if kind == "c":
            if node in seen_c:
                continue
            seen_c.add(node)
            items = by_class.get(node, ())
        else:
            if node in seen_t:
                continue
            seen_t.add(node)
            items = by_teacher.get(node, ())
        for rid in items:
            if rid in blocks:
                continue
            blocks.add(rid)
            stack.append(("c", inst.requests[rid].class_id))
            stack.append(("t", schedule.assignments[rid].teacher))
    return list(blocks)


def _relocate(schedule: Schedule, blocks: list[int], new_start) -> None:
    moved = [(rid, schedule.assignments[rid]) for rid in blocks]
    for rid, _ in moved:
        schedule.remove(rid)
    for rid, a in moved:
        schedule.place(rid, a.teacher, new_start(rid, a))


def kempe_swap(schedule: Schedule, rng: random.Random, unit: int, target: int | None) -> int:
    windows = HORIZON // unit
    s1, s2 = rng.sample(range(windows), 2)
    inst = schedule.instance
    if target is not None and rng.random() < 0.7:
        seed_class, seed_teacher = inst.requests[target].class_id, None
    elif schedule.assignments:
        rid = rng.choice(list(schedule.assignments))
        seed_class, seed_teacher = None, schedule.assignments[rid].teacher
    else:
        return 0
    blocks = _component(schedule, {s1, s2}, unit, seed_class, seed_teacher)
    if not blocks:
        return 0
    shift = (s2 - s1) * unit
    _relocate(schedule, blocks, lambda rid, a: a.start + shift if a.start // unit == s1 else a.start - shift)
    return len(blocks)


def mirror(schedule: Schedule, rng: random.Random, unit: int, target: int | None) -> int:
    windows = HORIZON // unit
    s = rng.randrange(windows)
    inst = schedule.instance
    seed_class = inst.requests[target].class_id if target is not None else rng.randrange(inst.n_classes)
    blocks = _component(schedule, {s}, unit, seed_class, None)
    if not blocks:
        return 0
    base = s * unit
    _relocate(schedule, blocks, lambda rid, a: base + unit - (a.start - base) - inst.requests[rid].duration)
    return len(blocks)


def window_repair(schedule: Schedule, rng: random.Random, unit: int, target: int,
                  missing: list[int], time_limit: float, max_free: int = 60) -> int:
    """Exact re-packing of a small session window with CP-SAT. Returns gain."""
    from ortools.sat.python import cp_model

    inst = schedule.instance
    req = inst.requests[target]
    windows = HORIZON // unit
    if rng.random() < 0.6:
        # Resource-pair neighbourhood (Demirovic & Musliu 2017): the whole week
        # of the target's class plus one or two classes that currently use a
        # teacher qualified for the target.
        chosen = set(range(windows))
        teachers = set()
        partners = sorted({inst.requests[rid].class_id for rid, a in schedule.assignments.items()
                           if a.teacher in req.eligible_teachers} - {req.class_id})
        classes = {req.class_id, *rng.sample(partners, min(len(partners), 1 + rng.randrange(2)))}
        free = [rid for rid in schedule.assignments if inst.requests[rid].class_id in classes]
    else:
        chosen = {rng.randrange(windows)}
        if rng.random() < 0.6:
            chosen.add(rng.randrange(windows))
        teachers = set(rng.sample(req.eligible_teachers, min(3, len(req.eligible_teachers))))
        classes = {req.class_id}
        free = [rid for rid, a in schedule.assignments.items()
                if a.start // unit in chosen and (inst.requests[rid].class_id in classes or a.teacher in teachers)]
        for rid in list(free):
            classes.add(inst.requests[rid].class_id)
        free = [rid for rid, a in schedule.assignments.items()
                if a.start // unit in chosen and (inst.requests[rid].class_id in classes or a.teacher in teachers)]
    if len(free) > max_free:
        return 0
    free_set = set(free)
    extra = [rid for rid in missing if rid != target and
             (inst.requests[rid].class_id in classes or teachers.intersection(inst.requests[rid].eligible_teachers))]
    rng.shuffle(extra)
    candidates = [target] + extra[:15] + free
    allowed = [s for s in range(HORIZON) if s // unit in chosen]
    work = schedule.copy()
    for rid in free:
        work.remove(rid)
    model = cp_model.CpModel()
    class_iv, teacher_iv = defaultdict(list), defaultdict(list)
    present, starts, picks = {}, {}, {}
    involved_c, involved_t = set(), set()
    for rid in candidates:
        r = inst.requests[rid]
        domain = [s for s in valid_starts(r.duration, schedule.policy) if s in set(allowed)]
        # Keep only starts free for the class (teacher checked through intervals).
        domain = [s for s in domain if not (work.class_busy[r.class_id] >> s) & ((1 << r.duration) - 1)]
        teachers_r = [t for t in r.eligible_teachers if any(
            not (work.teacher_busy[t] >> s) & ((1 << r.duration) - 1) for s in domain)]
        if not domain or not teachers_r:
            if rid in free_set:
                return 0          # would lose a block; skip this neighbourhood
            continue
        st = model.new_int_var_from_domain(cp_model.Domain.from_values(domain), "")
        on = model.new_bool_var("")
        present[rid], starts[rid] = on, st
        class_iv[r.class_id].append(model.new_optional_fixed_size_interval_var(st, r.duration, on, ""))
        involved_c.add(r.class_id)
        ch = {}
        for t in teachers_r:
            b = model.new_bool_var("")
            ch[t] = b
            teacher_iv[t].append(model.new_optional_fixed_size_interval_var(st, r.duration, b, ""))
            involved_t.add(t)
        picks[rid] = ch
        model.add(sum(ch.values()) == on)
        old = schedule.assignments.get(rid)
        model.add_hint(on, int(old is not None))
        if old is not None:
            model.add_hint(st, old.start)
            for t, b in ch.items():
                model.add_hint(b, int(t == old.teacher))
    lo, hi = min(allowed), max(allowed) + 1

    def fixed_runs(mask: int):
        s = lo
        while s < hi:
            if (mask >> s) & 1:
                e = s
                while e < hi and (mask >> e) & 1:
                    e += 1
                yield s, e - s
                s = e
            else:
                s += 1
    for c in involved_c:
        for s, length in fixed_runs(work.class_busy[c]):
            class_iv[c].append(model.new_fixed_size_interval_var(s, length, ""))
    for t in involved_t:
        for s, length in fixed_runs(work.teacher_busy[t]):
            teacher_iv[t].append(model.new_fixed_size_interval_var(s, length, ""))
    for ivs in (*class_iv.values(), *teacher_iv.values()):
        if len(ivs) > 1:
            model.add_no_overlap(ivs)
    model.add(sum(present.values()) >= len(free) + 1)
    model.maximize(sum(present.values()))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.02, time_limit)
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = rng.randrange(1 << 30)
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return 0
    for rid, on in present.items():
        if solver.boolean_value(on):
            t = next(t for t, b in picks[rid].items() if solver.boolean_value(b))
            work.place(rid, t, solver.value(starts[rid]))
    gain = len(work.assignments) - len(schedule.assignments)
    if gain > 0:
        schedule.assignments, schedule.class_busy, schedule.teacher_busy = (
            work.assignments, work.class_busy, work.teacher_busy)
    return max(0, gain)


def solve(instance: Instance, time_limit: float = 5.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    started = time.perf_counter()
    seconds = max(0.0, float(time_limit))
    deadline = started + seconds
    rng = random.Random(seed)
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    info = {"operators": {}, "bound_source": "shared capacity relaxation"}
    # 1) proven bound (small share of the budget, single worker)
    from timetable.bounds import exact_uniform, relaxation_bound
    if kwargs.get("exact_special_cases", True):
        exact = exact_uniform(instance, policy)
        if exact is not None:
            info.update(bound_source="exact max-flow (uniform durations)")
            ctx.upper_bound = exact.objective
            return _result(Schedule(instance, policy, exact.assignments), ctx, "hybrid", started, seed,
                           trace, info)
    bound_share = float(kwargs.get("bound_share", 0.0))
    if bound_share > 0 and seconds > 0.3 and ctx.upper_bound > 0:
        rb = relaxation_bound(instance, policy, time_limit=min(2.0, seconds * bound_share), workers=1, seed=seed)
        if rb["bound"] < ctx.upper_bound:
            ctx.upper_bound = rb["bound"]
            info.update(bound_source="configuration relaxation (timetable.bounds)", relaxation_status=rb["status"])
    # 2) construction + first ejection pass, as in ILS
    init_end = min(deadline, time.perf_counter() + min(1.0, seconds * 0.2))
    current = _initial_schedule(ctx, init_end, started, trace, hard_deadline=deadline)
    if time.perf_counter() < deadline and len(current.assignments) < ctx.upper_bound:
        local_end = min(deadline, time.perf_counter() + min(0.35, seconds * 0.15))
        _improve(current, ctx, local_end, rng, started, trace, depth=2, randomized=False)
    best = current.copy()
    unit = _unit(policy)
    operators = list(kwargs.get("operators", ("ils",)))
    if not unit:
        operators = ["ils"]
    weights = {op: 1.0 for op in operators}
    stats = {op: {"tried": 0, "improved": 0} for op in operators}
    iterations = stagnant = 0
    acceptance = kwargs.get("acceptance", "sa")
    breakout = bool(kwargs.get("breakout", False))
    fails = defaultdict(int)
    search_start = time.perf_counter()
    t_hot, t_cold = -1.0 / math.log(0.3), -1.0 / math.log(0.01)
    while time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        iterations += 1
        op = rng.choices(operators, weights=[weights[o] for o in operators])[0]
        stats[op]["tried"] += 1
        candidate = current.copy()
        missing = [rid for rid in ctx.valid_ids if rid not in candidate.assignments]
        if breakout and missing:
            target = rng.choices(missing, weights=[1 + fails[r] for r in missing])[0]
        else:
            target = rng.choice(missing) if missing else None
        nb_end = min(deadline, time.perf_counter() + min(0.25, max(0.015, seconds * 0.06)))
        if op == "ils":
            size = min(35, max(1, 1 + stagnant // 4 + len(candidate.assignments) // 120))
            _, perturb_target, _ = _perturb(candidate, ctx, rng, size, iterations)
            if not breakout or target is None:
                target = perturb_target
        elif op == "kempe":
            for _ in range(1 + rng.randrange(3)):
                kempe_swap(candidate, rng, unit, target)
        elif op == "mirror":
            mirror(candidate, rng, unit, target)
        elif op == "window" and target is not None:
            remaining = deadline - time.perf_counter()
            if remaining > 0.05:
                window_repair(candidate, rng, unit, target, missing, min(0.3, remaining * 0.5))
        _improve(candidate, ctx, nb_end, rng, started, trace,
                 priority=() if target is None else (target,), depth=2,
                 randomized=iterations % 3 != 0, attempts=16)
        k, kc = len(candidate.assignments), len(current.assignments)
        if breakout:
            for rid in ctx.valid_ids:
                if rid not in candidate.assignments:
                    fails[rid] += 1
        reward = 0.3
        if k > len(best.assignments):
            best = candidate.copy()
            stagnant = 0
            stats[op]["improved"] += 1
            reward = 6.0
            _record(trace, started, k, f"hybrid_{op}")
        else:
            stagnant += 1
        if k >= kc:
            current = candidate
            reward = max(reward, 1.5 if k > kc else 1.0)
        elif acceptance == "sa":
            progress = min(1.0, (time.perf_counter() - search_start) / max(1e-9, deadline - search_start))
            temperature = t_hot * (t_cold / t_hot) ** progress
            if rng.random() < math.exp((k - kc) / temperature):
                current = candidate
        elif stagnant and stagnant % 12 == 0:
            current = candidate
        if acceptance != "sa" and stagnant and stagnant % 30 == 0:
            current = best.copy()
        weights[op] = max(0.15, 0.85 * weights[op] + 0.15 * reward)
    info.update(iterations=iterations, operators=stats, weights=weights,
                upper_bound_used=ctx.upper_bound, feasible_states_only=True)
    return _result(best, ctx, "hybrid", started, seed, trace, info)
