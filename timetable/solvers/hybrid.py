"""HYB v2: Exact uniform flow + adaptive Tabu-GLS Strategic Oscillation + Dirty-ILS/SA.

Three-phase hybrid for Topic 8:
  * Phase 0 (Exact Special Cases): if all schedulable requests share any uniform
    duration ``d`` under ``session``, ``day``, or ``week``, solve to proven
    optimality via max flow + Konig edge colouring (``timetable.bounds.exact_uniform``).
  * Phase 1 (Constructive + Bipartite Augmentation): greedy portfolio (first
    order always completes), followed by bipartite teacher augmenting paths
    (``_augment_teacher_insert``) and an initial bounded ejection-chain pass.
  * Phase 2 (Adaptive Two-Engine Search): adaptively combines
      (a) ``tabu_gls``: Strategic Oscillation + Guided Tabu Search engine
          borrowed from ``timetable.solvers.tabu_gls`` to resolve long conflict
          chains and lift ``K -> K + 1`` on tight instances;
      (b) ``ils``: Dirty-pool ILS with SA acceptance (``p_0 = 0.30 -> p_f = 0.01``)
          to escape overload/packing basins.

Backward-compatible optional parameters (``operators``, ``acceptance``,
``breakout``, ``bound_share``, ``exact_special_cases``) and helpers
(``kempe_swap``, ``mirror``, ``window_repair``) are preserved.
Only 100% feasible schedules are ever stored in ``best`` or returned.
"""
from __future__ import annotations

from collections import defaultdict
import math
import random
import time

from timetable.core import HORIZON, POLICIES, Instance, Schedule, Solution, valid_starts
from timetable.solvers.greedy import (
    _augment_teacher_insert, _build_teacher_owners, _dirty_pool, _fill,
    _order_ids, _prepare, _record, _result,
)
from timetable.solvers.ils import _improve, _initial_schedule, _perturb
from timetable.solvers.tabu_gls import (
    _ConflictState, _oscillation_episode, _sync_state_to_schedule,
)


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

    # Phase 0: Exact special case for any uniform duration d, plus optional relaxation bound.
    from timetable.bounds import exact_uniform, relaxation_bound
    if seconds > 0 and kwargs.get("exact_special_cases", True):
        exact = exact_uniform(instance, policy)
        if exact is not None:
            info.update(
                bound_source="exact max-flow (uniform durations)",
                slot_length=exact.info.get("slot_length"),
                proof=exact.info.get("proof"),
            )
            ctx.upper_bound = exact.objective
            return _result(Schedule(instance, policy, exact.assignments), ctx, "hybrid", started, seed,
                           trace, info)
    bound_share = float(kwargs.get("bound_share", 0.0))
    if bound_share > 0 and seconds > 0.3 and ctx.upper_bound > 0:
        rb = relaxation_bound(instance, policy, time_limit=min(2.0, seconds * bound_share), workers=1, seed=seed)
        if rb["bound"] < ctx.upper_bound:
            ctx.upper_bound = rb["bound"]
            info.update(bound_source="configuration relaxation (timetable.bounds)", relaxation_status=rb["status"])

    # Phase 1: Greedy portfolio + bipartite teacher augmentation + first ejection pass.
    init_end = min(deadline, time.perf_counter() + min(1.0, seconds * 0.2))
    current = _initial_schedule(ctx, init_end, started, trace, hard_deadline=deadline)
    if time.perf_counter() < deadline and len(current.assignments) < ctx.upper_bound:
        local_end = min(deadline, time.perf_counter() + min(0.35, seconds * 0.15))
        _improve(current, ctx, local_end, rng, started, trace, depth=2, randomized=False)
    best = current.copy()

    # Phase 2: Adaptive combination of Tabu-GLS Strategic Oscillation and Dirty-ILS/SA.
    unit = _unit(policy)
    operators = list(kwargs.get("operators", ("tabu_gls", "ils")))
    if not unit:
        operators = [op for op in operators if op not in ("kempe", "mirror", "window")]
        if not operators:
            operators = ["ils"]
    weights = {op: (1.2 if op == "tabu_gls" and len(operators) > 1 else 1.0) for op in operators}
    stats = {op: {"tried": 0, "improved": 0} for op in operators}
    iterations = stagnant = 0
    acceptance = kwargs.get("acceptance", "sa")
    breakout = bool(kwargs.get("breakout", False))
    fails = defaultdict(int)
    req_pen = [0] * instance.n_requests
    tabu_state: _ConflictState | None = None
    search_start = time.perf_counter()
    t_hot, t_cold = -1.0 / math.log(0.3), -1.0 / math.log(0.01)

    while time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        iterations += 1
        op = rng.choices(operators, weights=[weights[o] for o in operators])[0]
        stats[op]["tried"] += 1
        nb_end = min(deadline, time.perf_counter() + min(0.25, max(0.015, seconds * 0.06)))

        if op == "tabu_gls":
            # Intensify on best when current drifted far below, otherwise on current.
            base_sched = (
                best if len(current.assignments) < len(best.assignments) and rng.random() < 0.65
                else current
            )
            if tabu_state is None:
                tabu_state = _ConflictState.from_schedule(base_sched)
            else:
                _sync_state_to_schedule(tabu_state, base_sched)
            requests = instance.requests
            burst_gain = 0
            burst_traded = False
            for _ in range(3):
                if time.perf_counter() >= nb_end or len(tabu_state.assignments) == ctx.upper_bound:
                    break
                missing = [rid for rid in ctx.valid_ids if rid not in tabu_state.assignments]
                if not missing:
                    break
                if len(missing) <= 24:
                    cand_m = missing
                else:
                    by_scarcity = _order_ids(missing, ctx, "scarcity")[:10]
                    by_short = _order_ids(missing, ctx, "shortest")[:10]
                    top = list(dict.fromkeys([*by_short, *by_scarcity]))
                    top_set = set(top)
                    rest = [rid for rid in missing if rid not in top_set]
                    cand_m = top + rng.sample(rest, min(8, len(rest)))
                w_m = [
                    (1.0 + 0.5 * fails[rid]) / ((requests[rid].duration ** 1.5) * (len(requests[rid].eligible_teachers) ** 0.5))
                    for rid in cand_m
                ]
                r_target = rng.choices(cand_m, weights=w_m, k=1)[0]
                outcome, _, dirty_c, dirty_t = _oscillation_episode(
                    tabu_state, ctx, r_target, rng, nb_end,
                    max_steps=180, req_pen=req_pen,
                )
                if outcome == "improved":
                    burst_gain += 1
                elif outcome == "traded":
                    burst_traded = True
                    rep_end = min(nb_end, time.perf_counter() + 0.04)
                    if rep_end > time.perf_counter():
                        tmp = tabu_state.to_schedule()
                        added = _fill(tmp, _dirty_pool(tmp, ctx, dirty_c, dirty_t), ctx, rep_end,
                                      strategy="shortest")
                        if time.perf_counter() < rep_end and len(tmp.assignments) < ctx.upper_bound:
                            left = _order_ids(_dirty_pool(tmp, ctx, dirty_c, dirty_t), ctx, "shortest")[:6]
                            if left:
                                owners = _build_teacher_owners(tmp)
                                for q in left:
                                    if time.perf_counter() >= rep_end:
                                        break
                                    if _augment_teacher_insert(tmp, q, ctx, max_depth=5,
                                                               deadline=rep_end, teacher_owners=owners):
                                        added += 1
                        if added > 0:
                            _sync_state_to_schedule(tabu_state, tmp)
                            burst_gain += added
                else:
                    fails[r_target] += 1
                    # Fail fast on overloaded instances instead of burning 3 episodes.
                    break
            candidate = tabu_state.to_schedule()
            k, kc = len(candidate.assignments), len(current.assignments)
            reward = 0.25
            if k > len(best.assignments):
                best = candidate.copy()
                current = candidate
                stagnant = 0
                stats[op]["improved"] += 1
                reward = 6.5
                _record(trace, started, k, "hybrid_tabu_gls")
            else:
                stagnant += 1
                if burst_gain > 0 and k >= kc:
                    current = candidate
                    reward = 2.2
                elif burst_traded and k >= kc:
                    current = candidate
                    reward = 1.4
            weights[op] = max(0.12, 0.85 * weights[op] + 0.15 * reward)
            continue

        candidate = current.copy()
        missing = [rid for rid in ctx.valid_ids if rid not in candidate.assignments]
        if breakout and missing:
            target = rng.choices(missing, weights=[1 + fails[r] for r in missing])[0]
        else:
            target = rng.choice(missing) if missing else None
        dirty_c: set[int] | None = None
        dirty_t: set[int] | None = None
        if op == "ils":
            size = min(35, max(1, 1 + stagnant // 4 + len(candidate.assignments) // 120))
            dirty_c, dirty_t = set(), set()
            _, perturb_target, _ = _perturb(candidate, ctx, rng, size, iterations,
                                            dirty_classes=dirty_c, dirty_teachers=dirty_t)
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
                 randomized=iterations % 3 != 0, attempts=16,
                 dirty_classes=dirty_c, dirty_teachers=dirty_t)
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
        if acceptance != "sa" and stagnant and stagnant % 30 == 0:
            current = best.copy()
        elif k >= kc:
            current = candidate
            reward = max(reward, 1.5 if k > kc else 1.0)
        elif acceptance == "sa":
            progress = min(1.0, (time.perf_counter() - search_start) / max(1e-9, deadline - search_start))
            temperature = t_hot * (t_cold / t_hot) ** progress
            if rng.random() < math.exp((k - kc) / temperature):
                current = candidate
        elif stagnant and stagnant % 12 == 0:
            current = candidate
        weights[op] = max(0.12, 0.85 * weights[op] + 0.15 * reward)

    info.update(iterations=iterations, operators=stats, weights=weights,
                upper_bound_used=ctx.upper_bound, feasible_states_only=True)
    return _result(best, ctx, "hybrid", started, seed, trace, info)
