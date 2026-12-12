"""Iterated local search with feasible ejection-chain and destroy/repair moves.

Recursive displacement is inspired by the published descriptions of FET and
GOAL.  This implementation adds teacher changes and optional requests for the
specific Topic 8 objective. It does not copy or require either application.
"""
from __future__ import annotations

import random
import time

from timetable.core import Assignment, HORIZON, Instance, Schedule, Solution
from timetable.solvers import _budget as budget
from timetable.solvers.greedy import (
    _Context, _augment_teacher_insert, _build_teacher_owners, _choose_placement,
    _construct, _dirty_pool, _fill, _order_ids, _prepare, _record, _result,
)


INITIAL_STRATEGIES = ("scarcity", "shortest", "longest", "demand")


def _initial_schedule(ctx: _Context, deadline: float, started: float,
                      trace: list[dict], hard_deadline: float | None = None) -> Schedule:
    """Best of the cheap greedy orders.

    ``deadline`` is the preferred initialization share. The first order may
    continue until ``hard_deadline`` (the solver's total deadline): before this
    guarantee, a 1 s share on a 3,500-request instance under parallel load left
    ILS/SA with a half-built schedule, and they finished BELOW plain greedy.
    """
    return _construct(ctx, deadline if hard_deadline is None else hard_deadline, started, trace,
                      soft_deadline=deadline, strategies=INITIAL_STRATEGIES,
                      phase_prefix="initial_")


class _EjectionEngine:
    """Transactional recursive repair with O(duration) blocker lookup.

    A failed insertion restores the exact input schedule, including after a
    deadline. Successful insertion increases the cardinality by one. Ancestor
    requests are protected to avoid recursive cycles.
    """

    def __init__(self, schedule: Schedule, ctx: _Context, deadline: float,
                 rng: random.Random, *, max_nodes: int = 80,
                 branch_width: int = 3, max_blockers: int = 2):
        self.schedule, self.ctx = schedule, ctx
        self.deadline, self.rng = deadline, rng
        self.max_nodes, self.branch_width = max_nodes, branch_width
        self.max_blockers = max_blockers
        self.classes = [[-1] * HORIZON for _ in range(ctx.instance.n_classes)]
        self.teachers = [[-1] * HORIZON for _ in range(ctx.instance.n_teachers)]
        self.undo: list[tuple[str, int, Assignment | None]] = []
        self.nodes = 0
        for rid, assignment in schedule.assignments.items():
            self._set_owners(rid, assignment, rid)

    def _set_owners(self, rid: int, assignment: Assignment, value: int) -> None:
        request = self.ctx.instance.requests[rid]
        for h in range(assignment.start, assignment.start + request.duration):
            self.classes[request.class_id][h] = value
            self.teachers[assignment.teacher][h] = value

    def _place(self, rid: int, teacher: int, start: int, *, log: bool = True) -> None:
        self.schedule.place(rid, teacher, start)
        assignment = self.schedule.assignments[rid]
        self._set_owners(rid, assignment, rid)
        if log:
            self.undo.append(("remove", rid, None))

    def _remove(self, rid: int, *, log: bool = True) -> None:
        assignment = self.schedule.remove(rid)
        if assignment is not None:
            self._set_owners(rid, assignment, -1)
            if log:
                self.undo.append(("place", rid, assignment))

    def _rollback(self, checkpoint: int) -> None:
        while len(self.undo) > checkpoint:
            action, rid, assignment = self.undo.pop()
            if action == "remove":
                self._remove(rid, log=False)
            else:
                assert assignment is not None
                self._place(rid, assignment.teacher, assignment.start, log=False)

    def _blockers(self, rid: int, teacher: int, start: int) -> set[int]:
        request = self.ctx.instance.requests[rid]
        result = set(self.classes[request.class_id][start:start + request.duration])
        result.update(self.teachers[teacher][start:start + request.duration])
        result.discard(-1)
        result.discard(rid)
        return result

    def _options(self, rid: int, protected: frozenset[int]) -> list[tuple[int, int, set[int]]]:
        request = self.ctx.instance.requests[rid]
        teachers = list(request.eligible_teachers)
        self.rng.shuffle(teachers)
        # A bounded neighborhood, not an exhaustive feasibility proof.
        teachers = teachers[:16]
        starts = list(self.ctx.starts[request.duration])
        self.rng.shuffle(starts)
        ranked = []
        evaluations = 0
        for teacher in teachers:
            for start in starts:
                blockers = self._blockers(rid, teacher, start)
                evaluations += 1
                if len(blockers) <= self.max_blockers and not blockers.intersection(protected):
                    blocked_duration = sum(self.ctx.instance.requests[b].duration for b in blockers)
                    ranked.append((len(blockers), blocked_duration, self.rng.random(),
                                   teacher, start, blockers))
                if evaluations >= 240 or time.perf_counter() >= self.deadline:
                    break
            if evaluations >= 240 or time.perf_counter() >= self.deadline:
                break
        ranked.sort(key=lambda option: option[:3])
        return [(t, s, blockers) for _, _, _, t, s, blockers
                in ranked[:self.branch_width]]

    def _try_insert(self, rid: int, depth: int, protected: frozenset[int]) -> bool:
        if rid in self.schedule.assignments:
            return True
        self.nodes += 1
        if self.nodes > self.max_nodes or time.perf_counter() >= self.deadline:
            return False
        choice = _choose_placement(self.schedule, rid, self.ctx, self.deadline,
                                   rng=self.rng, randomness=0.15)
        if choice is not None:
            self._place(rid, *choice)
            return True
        if depth <= 0:
            return False
        for teacher, start, blockers in self._options(rid, protected):
            if time.perf_counter() >= self.deadline:
                return False
            checkpoint = len(self.undo)
            for blocker in blockers:
                self._remove(blocker)
            self._place(rid, teacher, start)
            # More constrained blockers get the first chance to move. Their
            # replacement may choose a different qualified teacher.
            ordered = sorted(blockers, key=lambda b: (
                len(self.ctx.instance.requests[b].eligible_teachers),
                -self.ctx.instance.requests[b].duration, b))
            if all(self._try_insert(b, depth - 1, protected | {rid}) for b in ordered):
                return True
            self._rollback(checkpoint)
        return False

    def insert(self, rid: int, depth: int = 2) -> bool:
        if rid in self.schedule.assignments:
            return False
        self.undo.clear()
        self.nodes = 0
        success = self._try_insert(rid, depth, frozenset())
        if not success:
            self._rollback(0)
        self.undo.clear()
        return success


def _perturb(schedule: Schedule, ctx: _Context, rng: random.Random,
             size: int, iteration: int, *,
             dirty_classes: set[int] | None = None,
             dirty_teachers: set[int] | None = None) -> tuple[list[int], int | None, str]:
    """Remove a related subset, without ever introducing overlap violations."""
    assigned = list(schedule.assignments)
    if not assigned:
        return [], None, "empty"
    missing = [rid for rid in ctx.valid_ids if rid not in schedule.assignments]
    target = rng.choice(missing) if missing else None
    mode = ("random", "class", "teacher", "longest")[iteration % 4]
    size = max(1, min(int(size), len(assigned)))
    rng.shuffle(assigned)
    if mode == "class" and target is not None:
        class_id = ctx.instance.requests[target].class_id
        assigned.sort(key=lambda rid: ctx.instance.requests[rid].class_id != class_id)
    elif mode == "teacher" and target is not None:
        teachers = set(ctx.instance.requests[target].eligible_teachers)
        assigned.sort(key=lambda rid: schedule.assignments[rid].teacher not in teachers)
    elif mode == "longest":
        assigned.sort(key=lambda rid: -ctx.instance.requests[rid].duration)
        # Packing multiple short jobs into space occupied by one long job is
        # particularly relevant to an unweighted cardinality objective.
        target = None
    else:
        target = None
    removed = assigned[:size]
    for rid in removed:
        old = schedule.remove(rid)
        if old is not None:
            if dirty_classes is not None:
                dirty_classes.add(ctx.instance.requests[rid].class_id)
            if dirty_teachers is not None:
                dirty_teachers.add(old.teacher)
    return removed, target, mode


def _perturb_size(stagnant: int, scheduled: int, scale: float = 1.0) -> int:
    """ILS destroy size: grows with stagnation and with the schedule size."""
    return max(1, round(scale * min(35, max(1, 1 + stagnant // 4 + scheduled // 120))))


def _ils_accept(candidate: Schedule, current: Schedule, best: Schedule, stagnant: int,
                period: int = 24) -> tuple[Schedule, str]:
    """ILS acceptance on feasible states; ``stagnant`` counts steps since a new best.

    Every ``period``-th (24) stagnant step restarts from ``best``; otherwise an
    equal or better candidate is accepted, and every half period a worse one is
    (a restart centre; ``best`` is kept elsewhere). Returns (new current, kind).
    """
    k, kc = len(candidate.assignments), len(current.assignments)
    if stagnant and stagnant % period == 0:
        return best.copy(), "restart"
    if k >= kc:
        return candidate, "equal" if k == kc else "better"
    if stagnant and stagnant % max(1, period // 2) == 0:
        return candidate, "worse"
    return current, "rejected"


def _improve(schedule: Schedule, ctx: _Context, deadline: float,
             rng: random.Random, started: float, trace: list[dict],
             *, priority: tuple[int, ...] = (), depth: int = 2,
             randomized: bool = True, attempts: int = 24,
             dirty_classes: set[int] | None = None,
             dirty_teachers: set[int] | None = None) -> int:
    has_dirty = dirty_classes is not None or dirty_teachers is not None
    if has_dirty:
        pool = _dirty_pool(schedule, ctx, dirty_classes or (), dirty_teachers or (), priority)
    else:
        pool = list(ctx.valid_ids)
    _fill(schedule, pool, ctx, deadline,
          strategy="randomized" if randomized else "shortest", rng=rng,
          randomness=0.45 if randomized else 0.0, priority=priority,
          on_count=lambda k: _record(trace, started, k, "greedy_repair"))
    if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
        return 0

    # Prioritize dirty unscheduled requests first; top up from the rest only if needed.
    if has_dirty:
        dirty_missing = _dirty_pool(schedule, ctx, dirty_classes or (), dirty_teachers or (), priority)
        ordered_dirty = _order_ids(dirty_missing, ctx, "scarcity")
        chosen = list(dict.fromkeys([*(rid for rid in priority if rid not in schedule.assignments and rid in ctx.valid_set),
                                     *ordered_dirty[:attempts]]))
        if len(chosen) < attempts:
            chosen_set = set(chosen)
            rest = [rid for rid in ctx.valid_ids if rid not in schedule.assignments and rid not in chosen_set]
            chosen.extend(rng.sample(rest, min(attempts - len(chosen), len(rest))))
    else:
        missing = [rid for rid in ctx.valid_ids if rid not in schedule.assignments]
        ordered = _order_ids(missing, ctx, "scarcity")
        # Mix difficult requests with a random part so later requests cannot starve.
        first = ordered[:attempts // 2]
        rest = ordered[len(first):]
        chosen = list(dict.fromkeys([*(rid for rid in priority if rid not in schedule.assignments and rid in ctx.valid_set),
                                     *first, *rng.sample(rest, min(attempts - len(first), len(rest)))]))

    success_count = 0
    # 1) Bipartite teacher-only augmenting paths (fast, fixed start times, depth <= 5).
    if chosen and time.perf_counter() < deadline and len(schedule.assignments) < ctx.upper_bound:
        teacher_owners = _build_teacher_owners(schedule)
        for rid in chosen:
            if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
                break
            if rid in schedule.assignments:
                continue
            if _augment_teacher_insert(schedule, rid, ctx, max_depth=5,
                                       deadline=deadline, teacher_owners=teacher_owners):
                success_count += 1
                _record(trace, started, len(schedule.assignments), "augment_teacher")

    # 2) Bounded recursive ejection chains for remaining candidates.
    remaining_chosen = [rid for rid in chosen if rid not in schedule.assignments]
    if remaining_chosen and time.perf_counter() < deadline and len(schedule.assignments) < ctx.upper_bound:
        engine = _EjectionEngine(schedule, ctx, deadline, rng)
        for rid in remaining_chosen:
            if time.perf_counter() >= deadline or len(schedule.assignments) == ctx.upper_bound:
                break
            if engine.insert(rid, depth=depth):
                success_count += 1
                _record(trace, started, len(schedule.assignments), "ejection_chain")

    # 3) Optional full-pool sweep only when spare time remains after dirty repair.
    if (has_dirty and not randomized
            and len(schedule.assignments) < ctx.upper_bound
            and time.perf_counter() + 0.03 < deadline):
        sweep_end = min(deadline, time.perf_counter() + 0.03)
        _fill(schedule, ctx.valid_ids, ctx, sweep_end, strategy="shortest", rng=rng,
              randomness=0.0, on_count=lambda k: _record(trace, started, k, "greedy_repair"))
    return success_count


def solve(instance: Instance, time_limit: float = 5.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """ILS with bounded recursive repair, neutral moves and periodic restarts."""
    started = time.perf_counter()
    seconds = max(0.0, float(time_limit))
    deadline = started + seconds
    rng = random.Random(seed)
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    initialization_end = min(deadline, started + budget.share(seconds, budget.INIT))
    current = _initial_schedule(ctx, initialization_end, started, trace, hard_deadline=deadline)
    best = current.copy()
    depth = max(0, min(4, int(kwargs.get("ejection_depth", 2))))
    perturb_scale = float(kwargs.get("perturb_scale", 1.0))
    restart_period = max(2, int(kwargs.get("restart_period", 24)))
    iterations = restarts = ejections = accepted_equal = 0
    stagnant = 0
    if time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        # Preserve time for perturbations instead of spending the complete
        # allowance on one ejection-tree exploration.
        local_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.FIRST_LOCAL))
        ejections += _improve(current, ctx, local_end, rng, started, trace,
                             depth=depth, randomized=False)
        if len(current.assignments) > len(best.assignments):
            best = current.copy()
    while time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        iterations += 1
        candidate = current.copy()
        size = _perturb_size(stagnant, len(current.assignments), perturb_scale)
        dirty_c: set[int] = set()
        dirty_t: set[int] = set()
        _, target, _ = _perturb(candidate, ctx, rng, size, iterations,
                                dirty_classes=dirty_c, dirty_teachers=dirty_t)
        neighborhood_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.STEP))
        ejections += _improve(candidate, ctx, neighborhood_end, rng, started, trace,
                             priority=() if target is None else (target,), depth=depth,
                             randomized=iterations % 3 != 0, attempts=16,
                             dirty_classes=dirty_c, dirty_teachers=dirty_t)
        candidate_k = len(candidate.assignments)
        if candidate_k > len(best.assignments):
            best = candidate.copy()
            stagnant = 0
            _record(trace, started, candidate_k, "ils_incumbent")
        else:
            stagnant += 1
        current, kind = _ils_accept(candidate, current, best, stagnant, restart_period)
        accepted_equal += kind == "equal"
        restarts += kind == "worse"  # a perturbed feasible state becomes the restart centre
    return _result(best, ctx, "ils", started, seed, trace,
                   {"iterations": iterations, "successful_ejection_chains": ejections,
                    "equal_moves_accepted": accepted_equal, "restarts": restarts,
                    "ejection_depth": depth, "max_blockers_per_step": 2,
                    "perturb_scale": perturb_scale, "restart_period": restart_period,
                    "feasible_states_only": True,
                    "initialization_included_in_budget": True})
