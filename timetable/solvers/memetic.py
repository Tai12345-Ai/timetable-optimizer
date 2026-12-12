"""Memetic Algorithm with Structure-Preserving Crossovers & Path Relinking.

Maintains a diverse elite population (``pop_size = 4..8``, as many greedy
constructions as the initialization share affords) of feasible partial
timetables evolved via:
  1. Binary tournament selection of distinct parents.
  2. Three structure-preserving, feasible-by-construction crossovers:
       * Class-Block Crossover
       * Session/Day-Block Crossover (when ``policy != "week"``)
       * Backbone + Greedy Union Crossover
  3. Periodic Path Relinking (25-30% of generations) moving step-by-step from
     an initiating schedule toward a guiding elite schedule with dirty repair.
  4. Local intensification via dirty repair, bipartite teacher augmentation
     (``_augment_teacher_insert``), and bounded ejection chains.
  5. Diversity-preserving replacement using assignment-set Jaccard distance
     and population diversification when diversity collapses.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import random
import time

from timetable.core import HORIZON, POLICIES, Assignment, Instance, Schedule, Solution
from timetable.solvers.greedy import (
    _Context, _augment_teacher_insert, _build_teacher_owners, _dirty_pool,
    _fill, _order_ids, _prepare, _record, _result,
)
from timetable.solvers import _budget as budget
from timetable.solvers.ils import _EjectionEngine, _perturb


@dataclass
class _Individual:
    schedule: Schedule
    k: int


def _distance(a: Schedule, b: Schedule) -> float:
    """Jaccard distance between two assignment sets {(rid, teacher, start)}."""
    aa = a.assignments
    bb = b.assignments
    if not aa and not bb:
        return 0.0
    if len(aa) > len(bb):
        aa, bb = bb, aa
    same = sum(1 for rid, val in aa.items() if bb.get(rid) == val)
    union = len(aa) + len(bb) - same
    return 0.0 if union == 0 else 1.0 - same / union


def _local_intensify(
    schedule: Schedule,
    ctx: _Context,
    deadline: float,
    rng: random.Random,
    started: float,
    trace: list[dict],
    *,
    dirty_classes: set[int] | None = None,
    dirty_teachers: set[int] | None = None,
    ejection_attempts: int = 10,
    phase: str = "memetic_local",
) -> None:
    """Polish a feasible offspring with dirty repair, teacher augmentation, and short ejection."""
    if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
        return
    has_dirty = dirty_classes is not None or dirty_teachers is not None
    if has_dirty:
        pool = _dirty_pool(schedule, ctx, dirty_classes or (), dirty_teachers or ())
    else:
        pool = list(ctx.valid_ids)
    _fill(schedule, pool, ctx, deadline, strategy="shortest" if rng.random() < 0.5 else "randomized",
          rng=rng, randomness=0.35,
          on_count=lambda k: _record(trace, started, k, phase))
    if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
        return

    # If the child still has unscheduled requests outside dirty resources and time remains,
    # run a bounded sweep on shortest/scarcest missing requests.
    if has_dirty and time.perf_counter() + 0.025 < deadline:
        sweep_end = min(deadline, time.perf_counter() + 0.025)
        _fill(schedule, ctx.valid_ids, ctx, sweep_end, strategy="shortest",
              on_count=lambda k: _record(trace, started, k, phase))
    if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
        return

    missing = _dirty_pool(schedule, ctx, dirty_classes or (), dirty_teachers or ()) if has_dirty else [
        rid for rid in ctx.valid_ids if rid not in schedule.assignments
    ]
    if len(missing) < ejection_attempts:
        mset = set(missing)
        extra = [rid for rid in ctx.valid_ids if rid not in schedule.assignments and rid not in mset]
        missing.extend(rng.sample(extra, min(ejection_attempts - len(missing), len(extra))))
    ordered = _order_ids(missing, ctx, "scarcity")
    candidates = ordered[:max(ejection_attempts, 14)]

    # Bipartite teacher augmentation first.
    if candidates and time.perf_counter() < deadline:
        owners = _build_teacher_owners(schedule)
        for rid in candidates:
            if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
                break
            if rid not in schedule.assignments:
                if _augment_teacher_insert(schedule, rid, ctx, max_depth=5,
                                           deadline=deadline, teacher_owners=owners):
                    _record(trace, started, len(schedule.assignments), "memetic_augment")

    # Short bounded ejection chain on remaining candidates.
    rem = [rid for rid in candidates[:ejection_attempts] if rid not in schedule.assignments]
    if rem and time.perf_counter() < deadline and len(schedule.assignments) < ctx.upper_bound:
        engine = _EjectionEngine(schedule, ctx, deadline, rng, max_nodes=60)
        for rid in rem:
            if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
                break
            if engine.insert(rid, depth=2):
                _record(trace, started, len(schedule.assignments), "memetic_ejection")


def _crossover_class_block(
    p1: Schedule, p2: Schedule, ctx: _Context, rng: random.Random,
) -> tuple[Schedule, set[int], set[int]]:
    """Class-Block Crossover: per class pick the stronger parent while limiting clash seams."""
    inst = ctx.instance
    requests = inst.requests
    # Orient so p1 is the stronger (or equal) base parent.
    if len(p2.assignments) > len(p1.assignments):
        p1, p2 = p2, p1
    c1: list[list[int]] = [[] for _ in range(inst.n_classes)]
    c2: list[list[int]] = [[] for _ in range(inst.n_classes)]
    for rid in p1.assignments:
        c1[requests[rid].class_id].append(rid)
    for rid in p2.assignments:
        c2[requests[rid].class_id].append(rid)

    # Select donor classes from p2: all classes where p2 has strictly more lessons,
    # plus a random 15-30% subset for diversity, preserving p1's teacher structure elsewhere.
    better_in_p2 = [c for c in range(inst.n_classes) if len(c2[c]) > len(c1[c])]
    equal_classes = [c for c in range(inst.n_classes) if len(c2[c]) == len(c1[c])]
    donor_quota = max(1, int(inst.n_classes * rng.uniform(0.15, 0.35)))
    donor_classes = set(better_in_p2[:donor_quota])
    if len(donor_classes) < donor_quota and equal_classes:
        donor_classes.update(rng.sample(equal_classes, min(donor_quota - len(donor_classes), len(equal_classes))))

    child = Schedule(inst, ctx.policy)
    dirty_c: set[int] = set()
    dirty_t: set[int] = set()
    secondary: list[tuple[int, Assignment]] = []

    # Place donor classes from p2 first (strictly better / chosen), then base classes from p1.
    for c in sorted(donor_classes):
        for rid in c2[c]:
            a = p2.assignments[rid]
            if child.can_place(rid, a.teacher, a.start):
                child.place(rid, a.teacher, a.start)
            else:
                dirty_c.add(c)
                dirty_t.add(a.teacher)
        for rid in c1[c]:
            secondary.append((rid, p1.assignments[rid]))
    for c in range(inst.n_classes):
        if c in donor_classes:
            continue
        for rid in c1[c]:
            a = p1.assignments[rid]
            if child.can_place(rid, a.teacher, a.start):
                child.place(rid, a.teacher, a.start)
            else:
                dirty_c.add(c)
                dirty_t.add(a.teacher)
        for rid in c2[c]:
            secondary.append((rid, p2.assignments[rid]))

    # Opportunistically place non-conflicting lessons from the secondary parent.
    secondary.sort(key=lambda item: (requests[item[0]].duration, len(requests[item[0]].eligible_teachers), rng.random()))
    for rid, a in secondary:
        if rid not in child.assignments and child.can_place(rid, a.teacher, a.start):
            child.place(rid, a.teacher, a.start)
    return child, dirty_c, dirty_t


def _crossover_session_block(
    p1: Schedule, p2: Schedule, ctx: _Context, rng: random.Random,
) -> tuple[Schedule, set[int], set[int]]:
    """Session/Day-Block Crossover: implant stronger sessions/days from donor into base."""
    inst = ctx.instance
    requests = inst.requests
    if len(p2.assignments) > len(p1.assignments):
        p1, p2 = p2, p1
    span = POLICIES[ctx.policy]
    n_blocks = HORIZON // span
    b1: list[list[int]] = [[] for _ in range(n_blocks)]
    b2: list[list[int]] = [[] for _ in range(n_blocks)]
    for rid, a in p1.assignments.items():
        b1[a.start // span].append(rid)
    for rid, a in p2.assignments.items():
        b2[a.start // span].append(rid)

    better_b2 = [b for b in range(n_blocks) if len(b2[b]) > len(b1[b])]
    other_b = [b for b in range(n_blocks) if b not in set(better_b2)]
    quota = max(1, min(n_blocks - 1, rng.randint(1, max(1, n_blocks // 2))))
    donor_blocks = set(better_b2[:quota])
    if len(donor_blocks) < quota and other_b:
        donor_blocks.update(rng.sample(other_b, min(quota - len(donor_blocks), len(other_b))))

    child = Schedule(inst, ctx.policy)
    dirty_c: set[int] = set()
    dirty_t: set[int] = set()
    secondary: list[tuple[int, Assignment]] = []

    # Place donor blocks first, then base blocks; within any single block all placements
    # come from one feasible parent so internal resource overlaps are impossible.
    for b in sorted(donor_blocks):
        for rid in b2[b]:
            a = p2.assignments[rid]
            if rid not in child.assignments and child.can_place(rid, a.teacher, a.start):
                child.place(rid, a.teacher, a.start)
            else:
                dirty_c.add(requests[rid].class_id)
                dirty_t.add(a.teacher)
        for rid in b1[b]:
            secondary.append((rid, p1.assignments[rid]))
    for b in range(n_blocks):
        if b in donor_blocks:
            continue
        for rid in b1[b]:
            a = p1.assignments[rid]
            if rid not in child.assignments and child.can_place(rid, a.teacher, a.start):
                child.place(rid, a.teacher, a.start)
            else:
                dirty_c.add(requests[rid].class_id)
                dirty_t.add(a.teacher)
        for rid in b2[b]:
            secondary.append((rid, p2.assignments[rid]))

    secondary.sort(key=lambda item: (requests[item[0]].duration, len(requests[item[0]].eligible_teachers), rng.random()))
    for rid, a in secondary:
        if rid not in child.assignments and child.can_place(rid, a.teacher, a.start):
            child.place(rid, a.teacher, a.start)
    return child, dirty_c, dirty_t


def _crossover_backbone_union(
    p1: Schedule, p2: Schedule, ctx: _Context, rng: random.Random,
) -> tuple[Schedule, set[int], set[int]]:
    """Backbone + Greedy Union Crossover: preserve shared assignments, union differences."""
    inst = ctx.instance
    requests = inst.requests
    child = Schedule(inst, ctx.policy)
    diff: list[tuple[int, Assignment]] = []
    dirty_c: set[int] = set()
    dirty_t: set[int] = set()

    for rid, a1 in p1.assignments.items():
        a2 = p2.assignments.get(rid)
        if a2 == a1:
            child.place(rid, a1.teacher, a1.start)
        else:
            diff.append((rid, a1))
            if a2 is not None:
                diff.append((rid, a2))
    for rid, a2 in p2.assignments.items():
        if rid not in p1.assignments:
            diff.append((rid, a2))

    # Prefer shorter, scarcer requests when adding differing assignments.
    diff.sort(key=lambda item: (
        requests[item[0]].duration,
        len(requests[item[0]].eligible_teachers),
        rng.random(),
    ))
    for rid, a in diff:
        if rid in child.assignments:
            continue
        if child.can_place(rid, a.teacher, a.start):
            child.place(rid, a.teacher, a.start)
        else:
            dirty_c.add(requests[rid].class_id)
            dirty_t.add(a.teacher)
    return child, dirty_c, dirty_t


def _path_relinking(
    src: Schedule,
    guide: Schedule,
    ctx: _Context,
    deadline: float,
    rng: random.Random,
    started: float,
    trace: list[dict],
) -> tuple[Schedule, set[int], set[int]] | None:
    """Step from ``src`` toward ``guide`` by grafting ``guide \\ src`` with dirty repair."""
    inst = ctx.instance
    requests = inst.requests
    diff = [rid for rid, a in guide.assignments.items() if src.assignments.get(rid) != a]
    if len(diff) < 2:
        return None
    # Prioritize requests present in guide but absent in src, then shorter/scarcer.
    diff.sort(key=lambda rid: (
        rid in src.assignments,
        requests[rid].duration,
        len(requests[rid].eligible_teachers),
        rng.random(),
    ))
    cur = src.copy()
    class_own = [[-1] * HORIZON for _ in range(inst.n_classes)]
    teacher_own = [[-1] * HORIZON for _ in range(inst.n_teachers)]

    def set_own(q: int, a: Assignment, val: int) -> None:
        r = requests[q]
        cr = class_own[r.class_id]
        tr = teacher_own[a.teacher]
        for h in range(a.start, a.start + r.duration):
            cr[h] = val
            tr[h] = val

    for q, a in cur.assignments.items():
        set_own(q, a, q)

    best_sched: Schedule | None = None
    best_k = -1
    best_dirty_c: set[int] = set()
    best_dirty_t: set[int] = set()
    max_steps = min(len(diff), 32)
    step_dirty_c: set[int] = set()
    step_dirty_t: set[int] = set()

    for rid in diff[:max_steps]:
        if time.perf_counter() >= deadline:
            break
        target_a = guide.assignments[rid]
        if cur.assignments.get(rid) == target_a:
            continue
        r = requests[rid]
        end = target_a.start + r.duration
        blockers = set(class_own[r.class_id][target_a.start:end])
        blockers.update(teacher_own[target_a.teacher][target_a.start:end])
        blockers.discard(-1)
        if rid in cur.assignments:
            blockers.add(rid)

        dirty_c = {r.class_id}
        dirty_t = {target_a.teacher}
        removed_ids: list[int] = []
        for b in blockers:
            old_b = cur.remove(b)
            if old_b is not None:
                set_own(b, old_b, -1)
                dirty_c.add(requests[b].class_id)
                dirty_t.add(old_b.teacher)
                if b != rid:
                    removed_ids.append(b)
        cur.place(rid, target_a.teacher, target_a.start)
        set_own(rid, target_a, rid)

        # Fast dirty repair on intermediate solution.
        repair_end = min(deadline, time.perf_counter() + 0.015)
        before_ids = set(cur.assignments)
        pool = _dirty_pool(cur, ctx, dirty_c, dirty_t, removed_ids)
        _fill(cur, pool, ctx, repair_end, strategy="shortest",
              on_count=lambda k: _record(trace, started, k, "memetic_path_relink"))
        for q in cur.assignments:
            if q not in before_ids:
                set_own(q, cur.assignments[q], q)

        step_dirty_c.update(dirty_c)
        step_dirty_t.update(dirty_t)
        cur_k = len(cur.assignments)
        # Prefer intermediate points that differ from guide and score highest.
        if cur_k > best_k and cur.assignments != guide.assignments and cur.assignments != src.assignments:
            best_k = cur_k
            best_sched = cur.copy()
            best_dirty_c = set(dirty_c)
            best_dirty_t = set(dirty_t)

    if best_sched is None:
        return cur, step_dirty_c, step_dirty_t
    return best_sched, best_dirty_c, best_dirty_t


def _tournament_select(pop: list[_Individual], rng: random.Random) -> tuple[_Individual, _Individual]:
    n = len(pop)
    if n == 1:
        return pop[0], pop[0]
    if n == 2:
        return pop[0], pop[1]

    def pick(exclude: int = -1) -> int:
        cands = [i for i in range(n) if i != exclude]
        sample = rng.sample(cands, min(2, len(cands)))
        return max(sample, key=lambda i: (pop[i].k, rng.random()))

    i1 = pick()
    i2 = pick(i1)
    return pop[i1], pop[i2]


def _replace_with_diversity(pop: list[_Individual], child: _Individual, pop_size: int) -> bool:
    """Diversity-preserving replacement using assignment-set Jaccard distance."""
    if len(pop) < pop_size:
        pop.append(child)
        return True
    dists = [_distance(child.schedule, ind.schedule) for ind in pop]
    closest_idx = min(range(len(pop)), key=lambda i: dists[i])
    min_dist = dists[closest_idx]
    worst_idx = min(range(len(pop)), key=lambda i: (pop[i].k, dists[i]))

    if min_dist < 0.02:
        if child.k > pop[closest_idx].k:
            pop[closest_idx] = child
            return True
        return False
    if child.k > pop[worst_idx].k or (child.k == pop[worst_idx].k and min_dist >= 0.05):
        pop[worst_idx] = child
        return True
    if min_dist < 0.12 and child.k >= pop[closest_idx].k:
        pop[closest_idx] = child
        return True
    return False


def _mean_diversity(pop: list[_Individual]) -> float:
    if len(pop) < 2:
        return 1.0
    total = 0.0
    pairs = 0
    for i in range(len(pop)):
        for j in range(i + 1, len(pop)):
            total += _distance(pop[i].schedule, pop[j].schedule)
            pairs += 1
    return total / pairs if pairs else 0.0


def solve(instance: Instance, time_limit: float = 5.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Memetic Algorithm with structure-preserving crossovers and path relinking."""
    started = time.perf_counter()
    seconds = max(0.0, float(time_limit))
    deadline = started + seconds
    rng = random.Random(seed)
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]

    use_crossover = bool(kwargs.get("crossover", True))
    relink_every = max(2, int(kwargs.get("relink_every", 4)))  # path relinking every n-th generation

    # 1) Diverse elite population initialization (first Greedy order always completes).
    init_soft = min(deadline, started + budget.share(seconds, budget.POP_INIT))
    population: list[_Individual] = []
    det_orders = ("scarcity", "longest", "shortest", "demand")
    first_cost = None
    for idx, strat in enumerate(det_orders):
        limit = deadline if idx == 0 else init_soft
        if time.perf_counter() >= limit:
            break
        sched = Schedule(instance, policy)
        built = time.perf_counter()
        _fill(sched, ctx.valid_ids, ctx, limit, strategy=strat,
              on_count=lambda k, s=strat: _record(trace, started, k, f"init_{s}"))
        if first_cost is None:
            first_cost = time.perf_counter() - built
        population.append(_Individual(sched, len(sched.assignments)))
        if len(sched.assignments) == ctx.upper_bound:
            break
    # Population size: as many constructions as the initialization share
    # affords (4..8), measured on this instance and machine; this replaces the
    # former fixed rule "8 if at most 800 requests else 6".
    if "pop_size" in kwargs:
        pop_size = max(4, min(12, int(kwargs["pop_size"])))
    else:
        affordable = budget.share(seconds, budget.POP_INIT) / max(first_cost or 0.0, 1e-6)
        pop_size = max(4, min(8, int(affordable)))

    # Add randomized Greedy members while init budget allows.
    while (len(population) < pop_size and time.perf_counter() < init_soft
           and (not population or max(ind.k for ind in population) < ctx.upper_bound)):
        sched = Schedule(instance, policy)
        _fill(sched, ctx.valid_ids, ctx, init_soft, strategy="randomized",
              rng=rng, randomness=0.55,
              on_count=lambda k: _record(trace, started, k, "init_randomized"))
        population.append(_Individual(sched, len(sched.assignments)))

    # If budget is tight on huge instances, top up population quickly via perturb + dirty repair.
    topup_iter = 0
    while (population and len(population) < pop_size and time.perf_counter() < deadline
           and max(ind.k for ind in population) < ctx.upper_bound):
        topup_iter += 1
        base = population[(topup_iter - 1) % len(population)]
        cand = base.schedule.copy()
        dc: set[int] = set()
        dt: set[int] = set()
        size = min(30, max(3, len(cand.assignments) // 50))
        _, target, _ = _perturb(cand, ctx, rng, size, topup_iter, dirty_classes=dc, dirty_teachers=dt)
        rep_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.REFILL))
        extra = () if target is None else (target,)
        _fill(cand, _dirty_pool(cand, ctx, dc, dt, extra), ctx, rep_end,
              strategy="randomized", rng=rng, randomness=0.5, priority=extra,
              on_count=lambda k: _record(trace, started, k, "init_perturb"))
        population.append(_Individual(cand, len(cand.assignments)))

    if not population:
        return _result(Schedule(instance, policy), ctx, "memetic", started, seed, trace, {
            "pop_size": 0, "generations": 0, "crossovers": {}, "path_relinkings": 0,
            "diversifications": 0, "feasible_states_only": True,
        })

    # Short local polish on the best 2 initial individuals.
    population.sort(key=lambda ind: -ind.k)
    best_sched = population[0].schedule.copy()
    if time.perf_counter() < deadline and len(best_sched.assignments) < ctx.upper_bound:
        for ind in population[:2]:
            if time.perf_counter() >= deadline or len(best_sched.assignments) == ctx.upper_bound:
                break
            polish_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.POLISH))
            _local_intensify(ind.schedule, ctx, polish_end, rng, started, trace,
                             ejection_attempts=12, phase="init_polish")
            ind.k = len(ind.schedule.assignments)
            if ind.k > len(best_sched.assignments):
                best_sched = ind.schedule.copy()

    # 2) Evolutionary main loop.
    crossover_ops = (
        ("class_block", "session_block", "backbone_union")
        if policy != "week"
        else ("class_block", "backbone_union")
    )
    crossover_counts = defaultdict(int)
    generations = path_relinkings = replacements = diversifications = 0
    stagnant_gens = 0

    while time.perf_counter() < deadline and len(best_sched.assignments) < ctx.upper_bound:
        generations += 1
        p1, p2 = _tournament_select(population, rng)
        now = time.perf_counter()
        gen_deadline = min(deadline, now + budget.share(seconds, budget.STEP))

        if not use_crossover:
            # Ablation: mutation only (ILS-style destroy of one parent), no recombination.
            child_sched = p1.schedule.copy()
            dirty_c, dirty_t = set(), set()
            m_size = min(20, max(2, 2 + stagnant_gens // 2 + len(child_sched.assignments) // 150))
            _perturb(child_sched, ctx, rng, m_size, generations,
                     dirty_classes=dirty_c, dirty_teachers=dirty_t)
        # Periodically run Path Relinking (25-30% of generations) toward an elite guide.
        elif generations % relink_every == 0 and len(population) >= 2:
            path_relinkings += 1
            population.sort(key=lambda ind: -ind.k)
            guide = population[0].schedule
            src = p2.schedule if p1.schedule is guide else p1.schedule
            pr = _path_relinking(src, guide, ctx, gen_deadline, rng, started, trace)
            if pr is not None:
                child_sched, dirty_c, dirty_t = pr
            else:
                op_name = crossover_ops[generations % len(crossover_ops)]
                crossover_counts[op_name] += 1
                child_sched, dirty_c, dirty_t = _crossover_backbone_union(p1.schedule, p2.schedule, ctx, rng)
        else:
            op_name = crossover_ops[generations % len(crossover_ops)]
            crossover_counts[op_name] += 1
            if op_name == "class_block":
                child_sched, dirty_c, dirty_t = _crossover_class_block(p1.schedule, p2.schedule, ctx, rng)
            elif op_name == "session_block":
                child_sched, dirty_c, dirty_t = _crossover_session_block(p1.schedule, p2.schedule, ctx, rng)
            else:
                child_sched, dirty_c, dirty_t = _crossover_backbone_union(p1.schedule, p2.schedule, ctx, rng)

            # Mild mutation if parents are very close so offspring explores fresh territory.
            if _distance(p1.schedule, p2.schedule) < 0.05 and child_sched.assignments:
                m_size = min(20, max(2, 2 + stagnant_gens // 2 + len(child_sched.assignments) // 150))
                _perturb(child_sched, ctx, rng, m_size, generations,
                         dirty_classes=dirty_c, dirty_teachers=dirty_t)

        # Local intensification on offspring.
        _local_intensify(
            child_sched, ctx, gen_deadline, rng, started, trace,
            dirty_classes=dirty_c, dirty_teachers=dirty_t,
            ejection_attempts=10, phase="memetic_intensify",
        )
        child = _Individual(child_sched, len(child_sched.assignments))

        if child.k > len(best_sched.assignments):
            best_sched = child.schedule.copy()
            stagnant_gens = 0
            _record(trace, started, child.k, "memetic_incumbent")
        else:
            stagnant_gens += 1

        if _replace_with_diversity(population, child, pop_size):
            replacements += 1

        # Re-diversify population if diversity collapses or search stagnates.
        if (stagnant_gens >= 8 or (generations % 6 == 0 and _mean_diversity(population) < 0.03)) and time.perf_counter() < deadline:
            diversifications += 1
            stagnant_gens = 0
            population.sort(key=lambda ind: -ind.k)
            keep = max(2, pop_size // 3)
            for idx in range(keep, len(population)):
                if time.perf_counter() >= deadline:
                    break
                mut = population[idx % keep].schedule.copy()
                dc: set[int] = set()
                dt: set[int] = set()
                p_size = min(40, max(4, 6 + idx * 3 + len(mut.assignments) // 80))
                _, target, _ = _perturb(mut, ctx, rng, p_size, generations + idx,
                                        dirty_classes=dc, dirty_teachers=dt)
                rep_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.REFILL))
                extra = () if target is None else (target,)
                _fill(mut, _dirty_pool(mut, ctx, dc, dt, extra), ctx, rep_end,
                      strategy="randomized", rng=rng, randomness=0.65, priority=extra,
                      on_count=lambda k: _record(trace, started, k, "memetic_diversify"))
                population[idx] = _Individual(mut, len(mut.assignments))
                if len(mut.assignments) > len(best_sched.assignments):
                    best_sched = mut.copy()
                    _record(trace, started, len(best_sched.assignments), "memetic_incumbent")

    return _result(best_sched, ctx, "memetic", started, seed, trace, {
        "pop_size": len(population),
        "pop_size_target": pop_size,
        "crossover": use_crossover,
        "generations": generations,
        "crossovers": dict(crossover_counts),
        "path_relinkings": path_relinkings,
        "replacements": replacements,
        "diversifications": diversifications,
        "final_mean_diversity": round(_mean_diversity(population), 4),
        "feasible_states_only": True,
        "initialization_included_in_budget": True,
    })
