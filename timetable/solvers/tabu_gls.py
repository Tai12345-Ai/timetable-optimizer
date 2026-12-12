"""Guided Tabu Search with Strategic Oscillation for Topic 8.

Maintains a fast conflict-allowing state (``_ConflictState``) with exact
incremental clash tracking and 60-bit occupancy masks so each Strategic
Oscillation episode can force-insert an unscheduled request (reaching K + 1
with temporary overlaps) and resolve conflicts via:
  * Tabu moves (relocate with bitmask zero-clash fast path, teacher switch,
    two-block swap) with randomized tenure (5-12) and aspiration.
  * Guided Local Search (Voudouris & Tsang) utility-based feature penalties
    ``u_i = clash_i / (1 + penalty_i)`` when trapped in a conflict minimum.
  * Duration-shrinking trade: if dropping a strictly longer conflicting block
    eliminates all clashes, accept the K-preserving volume reduction to open
    room for shorter requests.

Only 100% feasible schedules (``total_clashes == 0``) are ever committed to
``best`` or returned.
"""
from __future__ import annotations

import random
import time

from timetable.core import (
    HORIZON, Assignment, Instance, Schedule, Solution,
)
from timetable.solvers.greedy import (
    _Context, _augment_teacher_insert, _build_teacher_owners, _dirty_pool,
    _fill, _free_starts, _order_ids, _prepare, _record, _result,
)
from timetable.solvers import _budget as budget
from timetable.solvers.ils import _initial_schedule


class _ConflictState:
    """Mutable timetable state allowing temporary resource overlaps in O(d)."""

    def __init__(self, instance: Instance, policy: str,
                 assignments: dict[int, Assignment] | None = None) -> None:
        self.instance = instance
        self.policy = policy
        self.requests = instance.requests
        self.assignments: dict[int, Assignment] = {}
        self.class_occ: list[list[list[int]]] = [
            [[] for _ in range(HORIZON)] for _ in range(instance.n_classes)
        ]
        self.teacher_occ: list[list[list[int]]] = [
            [[] for _ in range(HORIZON)] for _ in range(instance.n_teachers)
        ]
        self.class_busy: list[int] = [0] * instance.n_classes
        self.teacher_busy: list[int] = [0] * instance.n_teachers
        self.req_clash_count: list[int] = [0] * instance.n_requests
        self.conflicting_rids: set[int] = set()
        self.total_clashes: int = 0
        if assignments:
            for rid, a in assignments.items():
                self.place(rid, a.teacher, a.start)

    @classmethod
    def from_schedule(cls, schedule: Schedule) -> _ConflictState:
        return cls(schedule.instance, schedule.policy, schedule.assignments)

    def to_schedule(self) -> Schedule:
        if self.total_clashes != 0:
            raise ValueError("Cannot convert a conflicting state to a feasible Schedule")
        return Schedule(self.instance, self.policy, self.assignments)

    def place(self, rid: int, teacher: int, start: int) -> None:
        r = self.requests[rid]
        c = r.class_id
        d = r.duration
        self.assignments[rid] = Assignment(teacher, start)
        c_occ = self.class_occ[c]
        t_occ = self.teacher_occ[teacher]
        c_busy = self.class_busy[c]
        t_busy = self.teacher_busy[teacher]
        clash_cnt = self.req_clash_count
        conflicting = self.conflicting_rids
        added_total = 0
        added_self = 0
        for h in range(start, start + d):
            cb = c_occ[h]
            n = len(cb)
            if n == 0:
                c_busy |= 1 << h
            else:
                added_total += 1
                added_self += 1
                if n == 1:
                    other = cb[0]
                    clash_cnt[other] += 1
                    conflicting.add(other)
            cb.append(rid)

            tb = t_occ[h]
            m = len(tb)
            if m == 0:
                t_busy |= 1 << h
            else:
                added_total += 1
                added_self += 1
                if m == 1:
                    other = tb[0]
                    clash_cnt[other] += 1
                    conflicting.add(other)
            tb.append(rid)

        self.class_busy[c] = c_busy
        self.teacher_busy[teacher] = t_busy
        if added_total:
            self.total_clashes += added_total
        if added_self:
            clash_cnt[rid] += added_self
            conflicting.add(rid)

    def remove(self, rid: int) -> Assignment | None:
        a = self.assignments.pop(rid, None)
        if a is None:
            return None
        r = self.requests[rid]
        c = r.class_id
        d = r.duration
        c_occ = self.class_occ[c]
        t_occ = self.teacher_occ[a.teacher]
        c_busy = self.class_busy[c]
        t_busy = self.teacher_busy[a.teacher]
        clash_cnt = self.req_clash_count
        conflicting = self.conflicting_rids
        removed_total = 0
        removed_self = 0
        for h in range(a.start, a.start + d):
            cb = c_occ[h]
            cb.remove(rid)
            n = len(cb)
            if n == 0:
                c_busy &= ~(1 << h)
            else:
                removed_total += 1
                removed_self += 1
                if n == 1:
                    other = cb[0]
                    clash_cnt[other] -= 1
                    if clash_cnt[other] == 0:
                        conflicting.discard(other)

            tb = t_occ[h]
            tb.remove(rid)
            m = len(tb)
            if m == 0:
                t_busy &= ~(1 << h)
            else:
                removed_total += 1
                removed_self += 1
                if m == 1:
                    other = tb[0]
                    clash_cnt[other] -= 1
                    if clash_cnt[other] == 0:
                        conflicting.discard(other)

        self.class_busy[c] = c_busy
        self.teacher_busy[a.teacher] = t_busy
        if removed_total:
            self.total_clashes -= removed_total
        if removed_self:
            clash_cnt[rid] -= removed_self
            if clash_cnt[rid] == 0:
                conflicting.discard(rid)
        return a

    def slot_clash_and_pen(
        self, c: int, teacher: int, start: int, duration: int,
        class_pen: list[list[int]], teacher_pen: list[list[int]],
    ) -> tuple[int, int]:
        """Clashes and GLS penalty added by placing a (c, teacher, start, d) block."""
        c_occ = self.class_occ[c]
        t_occ = self.teacher_occ[teacher]
        c_pen = class_pen[c]
        t_pen = teacher_pen[teacher]
        clashes = 0
        pen = 0
        for h in range(start, start + duration):
            if c_occ[h]:
                clashes += 1
                pen += c_pen[h]
            if t_occ[h]:
                clashes += 1
                pen += t_pen[h]
        return clashes, pen


def _choose_force_slot(
    state: _ConflictState, rid: int, ctx: _Context, rng: random.Random,
    class_pen: list[list[int]], teacher_pen: list[list[int]],
) -> tuple[int, int] | None:
    """Pick a valid (teacher, start) for ``rid`` minimizing immediate clashes."""
    req = ctx.instance.requests[rid]
    d = req.duration
    starts = ctx.starts[d]
    if not starts or not req.eligible_teachers:
        return None
    c = req.class_id
    allowed = ctx.start_masks[d]
    c_busy = state.class_busy[c]
    teachers = list(req.eligible_teachers)
    if len(teachers) > 16:
        teachers = rng.sample(teachers, 16)
    # Zero-clash check first via bitmasks.
    for t in teachers:
        bits = _free_starts(c_busy | state.teacher_busy[t], d, allowed)
        if bits:
            bit = bits & -bits
            return t, bit.bit_length() - 1
    # Otherwise pick minimum clash + light penalty slot, preferring collisions
    # with strictly longer blocks (unlocking duration-shrinking trades).
    cand_starts = list(starts)
    if len(cand_starts) > 20:
        cand_starts = rng.sample(cand_starts, 20)
    requests = ctx.instance.requests
    best: tuple[int, int, int, float, int, int] | None = None
    for t in teachers:
        t_occ = state.teacher_occ[t]
        c_occ = state.class_occ[c]
        for s in cand_starts:
            cl, pen = state.slot_clash_and_pen(c, t, s, d, class_pen, teacher_pen)
            # Prefer clashing with longer existing blocks (bigger negative duration).
            max_other_d = 0
            for h in range(s, s + d):
                for q in c_occ[h]:
                    qd = requests[q].duration
                    if qd > max_other_d:
                        max_other_d = qd
                for q in t_occ[h]:
                    qd = requests[q].duration
                    if qd > max_other_d:
                        max_other_d = qd
            key = (cl, pen, -max_other_d, rng.random(), t, s)
            if best is None or key < best:
                best = key
    return None if best is None else (best[4], best[5])


def _gls_update(
    state: _ConflictState,
    class_pen: list[list[int]],
    teacher_pen: list[list[int]],
    req_pen: list[int],
) -> None:
    """Guided Local Search (Voudouris & Tsang) utility-based penalty update."""
    requests = state.requests
    seen_c: set[tuple[int, int]] = set()
    seen_t: set[tuple[int, int]] = set()
    features: list[tuple[float, str, int, int]] = []
    max_util = -1.0
    for rid in state.conflicting_rids:
        a = state.assignments.get(rid)
        if a is None:
            continue
        r = requests[rid]
        c = r.class_id
        t = a.teacher
        c_occ = state.class_occ[c]
        t_occ = state.teacher_occ[t]
        for h in range(a.start, a.start + r.duration):
            if len(c_occ[h]) > 1 and (c, h) not in seen_c:
                seen_c.add((c, h))
                util = (len(c_occ[h]) - 1) / (1.0 + class_pen[c][h])
                if util > max_util:
                    max_util = util
                features.append((util, "c", c, h))
            if len(t_occ[h]) > 1 and (t, h) not in seen_t:
                seen_t.add((t, h))
                util = (len(t_occ[h]) - 1) / (1.0 + teacher_pen[t][h])
                if util > max_util:
                    max_util = util
                features.append((util, "t", t, h))
    if max_util <= 0.0:
        return
    threshold = max_util - 1e-12
    for util, kind, res, h in features:
        if util >= threshold:
            if kind == "c":
                class_pen[res][h] += 1
                for rid in state.class_occ[res][h]:
                    req_pen[rid] += 1
            else:
                teacher_pen[res][h] += 1
                for rid in state.teacher_occ[res][h]:
                    req_pen[rid] += 1


def _oscillation_episode(
    state: _ConflictState,
    ctx: _Context,
    r_target: int,
    rng: random.Random,
    deadline: float,
    *,
    max_steps: int = 240,
    req_pen: list[int] | None = None,
    lam: float = 0.35,
    tenure: tuple[int, int] = (5, 12),
    gls: bool = True,
    trades: bool = True,
) -> tuple[str, int | None, set[int], set[int]]:
    """Run one Strategic Oscillation + Tabu-GLS episode attempting to insert ``r_target``.

    Assumes ``state.total_clashes == 0`` on entry and guarantees
    ``state.total_clashes == 0`` on exit.

    Returns ``(outcome, dropped_rid, dirty_classes, dirty_teachers)`` where
    ``outcome`` is one of ``"improved"``, ``"traded"``, or ``"failed"``.
    """
    if r_target in state.assignments or r_target not in ctx.valid_set:
        return "failed", None, set(), set()
    if time.perf_counter() >= deadline:
        return "failed", None, set(), set()

    inst = ctx.instance
    requests = inst.requests
    if req_pen is None:
        req_pen = [0] * inst.n_requests

    # Per-episode lightweight GLS feature penalty tables (zero-init is fast).
    class_pen = [[0] * HORIZON for _ in range(inst.n_classes)]
    teacher_pen = [[0] * HORIZON for _ in range(inst.n_teachers)]

    slot = _choose_force_slot(state, r_target, ctx, rng, class_pen, teacher_pen)
    if slot is None:
        return "failed", None, set(), set()

    # Track original assignments of touched requests for O(|touched|) rollback/trade.
    orig_assign: dict[int, Assignment | None] = {r_target: None}

    def record_orig(q: int) -> None:
        if q not in orig_assign:
            orig_assign[q] = state.assignments.get(q)

    def rollback_to_start() -> None:
        for q in list(orig_assign):
            if q in state.assignments:
                state.remove(q)
        for q, old_a in orig_assign.items():
            if old_a is not None:
                state.place(q, old_a.teacher, old_a.start)

    state.place(r_target, slot[0], slot[1])
    if state.total_clashes == 0:
        r = requests[r_target]
        return "improved", None, {r.class_id}, {slot[0]}

    target_dur = requests[r_target].duration
    tabu_until: dict[tuple[int, int, int], int] = {}
    best_ep_clashes = state.total_clashes
    no_improve = 0

    # Best duration-shrinking trade discovered during the episode:
    # (saving, dropped_rid, snapshot_of_orig_assign_keys)
    best_trade: tuple[int, int, dict[int, Assignment | None]] | None = None
    steps_since_best = 0

    for step in range(1, max_steps + 1):
        if state.total_clashes == 0:
            dirty_c = {requests[q].class_id for q in orig_assign}
            dirty_t = {a.teacher for a in orig_assign.values() if a is not None}
            dirty_t.update(state.assignments[q].teacher for q in orig_assign if q in state.assignments)
            return "improved", None, dirty_c, dirty_t
        if step % 16 == 0 and time.perf_counter() >= deadline:
            break
        # If a strong duration-shrinking trade was already found and clashes are
        # stalled, commit the trade early rather than burning remaining steps.
        if trades and best_trade is not None and (
            (best_trade[0] >= 2 and steps_since_best >= 22)
            or steps_since_best >= 36
        ):
            break

        # 1) Check for duration-shrinking trade without prematurely abandoning K+1.
        cur_clashes = state.total_clashes
        for r_other in (list(state.conflicting_rids) if trades else ()):
            if r_other == r_target:
                continue
            saving = requests[r_other].duration - target_dur
            if saving <= 0:
                continue
            if best_trade is not None and saving <= best_trade[0]:
                continue
            if state.req_clash_count[r_other] < cur_clashes:
                continue
            saved_a = state.remove(r_other)
            if state.total_clashes == 0:
                if r_other not in orig_assign:
                    orig_assign[r_other] = saved_a
                snap = {q: state.assignments.get(q) for q in orig_assign}
                best_trade = (saving, r_other, snap)
            if saved_a is not None:
                state.place(r_other, saved_a.teacher, saved_a.start)

        # 2) Choose candidate conflicting requests (bounded for O(1) step cost).
        cand_rids = list(state.conflicting_rids)
        if not cand_rids:
            break
        if len(cand_rids) > 10:
            cand_rids.sort(key=lambda q: (-state.req_clash_count[q], -req_pen[q], rng.random()))
            cand_rids = cand_rids[:10]

        best_move = None
        # tuple: (aug_score, new_clashes, jitter, kind, payload)
        immediate_zero = False

        for rid in cand_rids:
            old_a = state.assignments[rid]
            r = requests[rid]
            c = r.class_id
            d = r.duration
            allowed = ctx.start_masks[d]
            starts = ctx.starts[d]
            state.remove(rid)
            base_clashes = state.total_clashes

            teachers = r.eligible_teachers
            if len(teachers) > 14:
                t_list = [old_a.teacher] if old_a.teacher in teachers else []
                others = [t for t in teachers if t != old_a.teacher]
                t_list.extend(rng.sample(others, min(13, len(others))))
            else:
                t_list = list(teachers)

            # 2a) Fast teacher-only switch at same start time.
            for t_new in t_list:
                if t_new == old_a.teacher:
                    continue
                add_cl, add_pen = state.slot_clash_and_pen(c, t_new, old_a.start, d, class_pen, teacher_pen)
                new_cl = base_clashes + add_cl
                is_tabu = tabu_until.get((rid, t_new, old_a.start), 0) > step
                aspiration = (new_cl == 0) or (new_cl < best_ep_clashes)
                if is_tabu and not aspiration:
                    continue
                aug = new_cl + lam * add_pen
                cand = (aug, new_cl, rng.random(), "move", (rid, t_new, old_a.start, old_a))
                if best_move is None or cand < best_move:
                    best_move = cand
                    if new_cl == 0:
                        immediate_zero = True
                        break
            if immediate_zero:
                state.place(rid, old_a.teacher, old_a.start)
                break

            # 2b) Relocate with bitmask zero-clash fast path.
            c_busy = state.class_busy[c]
            found_zero_for_rid = False
            for t_new in t_list:
                bits = _free_starts(c_busy | state.teacher_busy[t_new], d, allowed)
                if bits:
                    # Pick up to 2 starts (first and a boundary/random bit) with 0 clashes.
                    picked = 0
                    while bits and picked < 2:
                        bit = bits & -bits
                        bits ^= bit
                        s_new = bit.bit_length() - 1
                        if t_new == old_a.teacher and s_new == old_a.start:
                            continue
                        new_cl = base_clashes
                        is_tabu = tabu_until.get((rid, t_new, s_new), 0) > step
                        aspiration = (new_cl == 0) or (new_cl < best_ep_clashes)
                        if is_tabu and not aspiration:
                            continue
                        cand = (float(new_cl), new_cl, rng.random(), "move", (rid, t_new, s_new, old_a))
                        if best_move is None or cand < best_move:
                            best_move = cand
                        found_zero_for_rid = True
                        picked += 1
                        if new_cl == 0:
                            immediate_zero = True
                            break
                if immediate_zero:
                    break
            if immediate_zero:
                state.place(rid, old_a.teacher, old_a.start)
                break

            # 2c) Non-zero relocate candidates if needed.
            if not found_zero_for_rid:
                eval_starts = starts if len(starts) <= 14 else rng.sample(starts, 14)
                eval_teachers = t_list if len(t_list) <= 8 else t_list[:8]
                for t_new in eval_teachers:
                    for s_new in eval_starts:
                        if t_new == old_a.teacher and s_new == old_a.start:
                            continue
                        add_cl, add_pen = state.slot_clash_and_pen(c, t_new, s_new, d, class_pen, teacher_pen)
                        new_cl = base_clashes + add_cl
                        is_tabu = tabu_until.get((rid, t_new, s_new), 0) > step
                        aspiration = (new_cl == 0) or (new_cl < best_ep_clashes)
                        if is_tabu and not aspiration:
                            continue
                        aug = new_cl + lam * add_pen
                        cand = (aug, new_cl, rng.random(), "move", (rid, t_new, s_new, old_a))
                        if best_move is None or cand < best_move:
                            best_move = cand

            state.place(rid, old_a.teacher, old_a.start)

        # 2d) Two-block swap moves (teacher swap or start-time swap with colliding neighbors).
        if not immediate_zero and (best_move is None or best_move[1] >= cur_clashes):
            seen_pairs: set[tuple[int, int]] = set()
            for rid1 in cand_rids[:4]:
                a1 = state.assignments[rid1]
                r1 = requests[rid1]
                neighbors: set[int] = set()
                for h in range(a1.start, a1.start + r1.duration):
                    for other in state.class_occ[r1.class_id][h]:
                        if other != rid1:
                            neighbors.add(other)
                    for other in state.teacher_occ[a1.teacher][h]:
                        if other != rid1:
                            neighbors.add(other)
                for rid2 in list(neighbors)[:4]:
                    pair = (rid1, rid2) if rid1 < rid2 else (rid2, rid1)
                    if pair in seen_pairs:
                        continue
                    seen_pairs.add(pair)
                    a2 = state.assignments[rid2]
                    r2 = requests[rid2]
                    swap_opts: list[tuple[int, int, int, int]] = []
                    # Teacher swap keeping start times.
                    if a1.teacher != a2.teacher and a2.teacher in r1.eligible_teachers and a1.teacher in r2.eligible_teachers:
                        swap_opts.append((a2.teacher, a1.start, a1.teacher, a2.start))
                    # Start swap keeping teachers (if valid under policy).
                    if a1.start != a2.start:
                        if ((ctx.start_masks[r1.duration] >> a2.start) & 1
                                and (ctx.start_masks[r2.duration] >> a1.start) & 1):
                            swap_opts.append((a1.teacher, a2.start, a2.teacher, a1.start))
                    if not swap_opts:
                        continue
                    state.remove(rid1)
                    state.remove(rid2)
                    for t1n, s1n, t2n, s2n in swap_opts:
                        is_tabu = (tabu_until.get((rid1, t1n, s1n), 0) > step
                                   or tabu_until.get((rid2, t2n, s2n), 0) > step)
                        state.place(rid1, t1n, s1n)
                        cl2, pen2 = state.slot_clash_and_pen(r2.class_id, t2n, s2n, r2.duration, class_pen, teacher_pen)
                        new_cl = state.total_clashes + cl2
                        state.remove(rid1)
                        aspiration = (new_cl == 0) or (new_cl < best_ep_clashes)
                        if is_tabu and not aspiration:
                            continue
                        cl1_only, pen1_only = state.slot_clash_and_pen(r1.class_id, t1n, s1n, r1.duration, class_pen, teacher_pen)
                        aug = new_cl + lam * (pen1_only + pen2)
                        cand = (aug, new_cl, rng.random(), "swap",
                                (rid1, t1n, s1n, a1, rid2, t2n, s2n, a2))
                        if best_move is None or cand < best_move:
                            best_move = cand
                            if new_cl == 0:
                                immediate_zero = True
                                break
                    state.place(rid1, a1.teacher, a1.start)
                    state.place(rid2, a2.teacher, a2.start)
                    if immediate_zero:
                        break
                if immediate_zero:
                    break

        if best_move is None:
            if gls:
                _gls_update(state, class_pen, teacher_pen, req_pen)
            no_improve = 0
            continue

        _, _, _, kind, payload = best_move
        prev_clashes = state.total_clashes
        if kind == "move":
            rid, t_new, s_new, old_a = payload
            record_orig(rid)
            state.remove(rid)
            state.place(rid, t_new, s_new)
            tabu_until[(rid, old_a.teacher, old_a.start)] = step + rng.randint(*tenure)
        else:
            rid1, t1n, s1n, a1, rid2, t2n, s2n, a2 = payload
            record_orig(rid1)
            record_orig(rid2)
            state.remove(rid1)
            state.remove(rid2)
            state.place(rid1, t1n, s1n)
            state.place(rid2, t2n, s2n)
            held = rng.randint(*tenure)
            tabu_until[(rid1, a1.teacher, a1.start)] = step + held
            tabu_until[(rid2, a2.teacher, a2.start)] = step + held

        if state.total_clashes < best_ep_clashes:
            best_ep_clashes = state.total_clashes
            no_improve = 0
            steps_since_best = 0
        elif state.total_clashes < prev_clashes:
            no_improve = 0
            steps_since_best += 1
        else:
            no_improve += 1
            steps_since_best += 1
            if no_improve >= 3:
                if gls:
                    _gls_update(state, class_pen, teacher_pen, req_pen)
                no_improve = 0

    if state.total_clashes == 0:
        dirty_c = {requests[q].class_id for q in orig_assign}
        dirty_t = {a.teacher for a in orig_assign.values() if a is not None}
        dirty_t.update(state.assignments[q].teacher for q in orig_assign if q in state.assignments)
        return "improved", None, dirty_c, dirty_t

    # Episode did not achieve K+1; check if a duration-shrinking trade was found.
    rollback_to_start()
    if best_trade is not None:
        _, dropped_rid, snap = best_trade
        for q in snap:
            if q in state.assignments:
                state.remove(q)
        for q, new_a in snap.items():
            if new_a is not None:
                state.place(q, new_a.teacher, new_a.start)
        assert state.total_clashes == 0
        dirty_c = {requests[q].class_id for q in snap}
        dirty_t = {a.teacher for a in orig_assign.values() if a is not None}
        dirty_t.update(a.teacher for a in snap.values() if a is not None)
        return "traded", dropped_rid, dirty_c, dirty_t

    return "failed", None, set(), set()


def _sync_state_to_schedule(state: _ConflictState, sched: Schedule) -> None:
    """Incrementally synchronize ``state`` to match a feasible ``Schedule``."""
    for rid in list(state.assignments):
        if sched.assignments.get(rid) != state.assignments[rid]:
            state.remove(rid)
    for rid, a in sched.assignments.items():
        if rid not in state.assignments:
            state.place(rid, a.teacher, a.start)


def _pick_target(missing: list[int], ctx: _Context, rng: random.Random, fails) -> int:
    """Unscheduled request to force in next.

    Candidates: the 10 shortest and 10 scarcest plus 8 random others (all of
    them when at most 24 are missing). Weight ``(1 + fails/2) / (d^1.5 sqrt|E|)``
    favours short requests with few teachers and ones that failed before.
    """
    requests = ctx.instance.requests
    if len(missing) <= 24:
        cand = missing
    else:
        by_scarcity = _order_ids(missing, ctx, "scarcity")[:10]
        by_short = _order_ids(missing, ctx, "shortest")[:10]
        top = list(dict.fromkeys([*by_short, *by_scarcity]))
        top_set = set(top)
        rest = [rid for rid in missing if rid not in top_set]
        cand = top + rng.sample(rest, min(8, len(rest)))
    weights = [
        (1.0 + 0.5 * fails[rid]) / ((requests[rid].duration ** 1.5) * (len(requests[rid].eligible_teachers) ** 0.5))
        for rid in cand
    ]
    return rng.choices(cand, weights=weights, k=1)[0]


def _trade_repair(state: _ConflictState, ctx: _Context, dirty_c: set[int], dirty_t: set[int],
                  deadline: float, on_count=None) -> int:
    """After a duration trade, refill the freed room; returns the number of requests added."""
    if deadline <= time.perf_counter():
        return 0
    sched = state.to_schedule()
    pool = _dirty_pool(sched, ctx, dirty_c, dirty_t)
    added = _fill(sched, pool, ctx, deadline, strategy="shortest", on_count=on_count)
    if time.perf_counter() < deadline and len(sched.assignments) < ctx.upper_bound:
        left = _order_ids(_dirty_pool(sched, ctx, dirty_c, dirty_t), ctx, "shortest")[:6]
        if left:
            owners = _build_teacher_owners(sched)
            for q in left:
                if time.perf_counter() >= deadline:
                    break
                if _augment_teacher_insert(sched, q, ctx, max_depth=5,
                                           deadline=deadline, teacher_owners=owners):
                    added += 1
    if added > 0:
        _sync_state_to_schedule(state, sched)
    return added


def _penalty_perturb_and_repair(
    state: _ConflictState,
    ctx: _Context,
    rng: random.Random,
    deadline: float,
    req_pen: list[int],
    breakout: list[int],
    size: int,
    mode: int,
    started: float,
    trace: list[dict],
) -> None:
    """Penalty-guided destroy on a feasible _ConflictState + dirty repair."""
    assert state.total_clashes == 0
    assigned = list(state.assignments)
    if not assigned:
        return
    requests = ctx.instance.requests
    size = max(2, min(size, len(assigned)))
    missing = [rid for rid in ctx.valid_ids if rid not in state.assignments]
    target = None
    if missing:
        weights = [1 + breakout[rid] for rid in missing]
        target = rng.choices(missing, weights=weights, k=1)[0]

    rng.shuffle(assigned)
    if mode % 3 == 0:
        # Remove blocks with highest GLS clash penalties.
        assigned.sort(key=lambda rid: (-req_pen[rid], -requests[rid].duration))
    elif mode % 3 == 1 and target is not None:
        # Remove blocks sharing class or eligible teachers with target.
        t_set = set(requests[target].eligible_teachers)
        t_cls = requests[target].class_id
        assigned.sort(key=lambda rid: (
            requests[rid].class_id != t_cls and state.assignments[rid].teacher not in t_set,
            -req_pen[rid],
        ))
    else:
        # Remove longest blocks to make room for shorter ones.
        assigned.sort(key=lambda rid: (-requests[rid].duration, -req_pen[rid]))

    removed = assigned[:size]
    dirty_c: set[int] = set()
    dirty_t: set[int] = set()
    for rid in removed:
        old = state.remove(rid)
        if old is not None:
            dirty_c.add(requests[rid].class_id)
            dirty_t.add(old.teacher)

    # Dirty repair using Schedule + _dirty_pool + _augment_teacher_insert.
    sched = state.to_schedule()
    extra = () if target is None else (target,)
    pool = _dirty_pool(sched, ctx, dirty_c, dirty_t, extra)
    _fill(sched, pool, ctx, deadline, strategy="randomized" if mode % 2 == 0 else "shortest",
          rng=rng, randomness=0.4 if mode % 2 == 0 else 0.0, priority=extra,
          on_count=lambda k: _record(trace, started, k, "tabu_repair"))
    if time.perf_counter() < deadline and len(sched.assignments) < ctx.upper_bound:
        dirty_left = _dirty_pool(sched, ctx, dirty_c, dirty_t, extra)
        ordered = _order_ids(dirty_left, ctx, "scarcity")[:12]
        if ordered:
            owners = _build_teacher_owners(sched)
            for rid in ordered:
                if time.perf_counter() >= deadline or len(sched.assignments) == ctx.upper_bound:
                    break
                if _augment_teacher_insert(sched, rid, ctx, max_depth=5,
                                           deadline=deadline, teacher_owners=owners):
                    _record(trace, started, len(sched.assignments), "tabu_augment")

    # Sync newly placed or teacher-augmented assignments back into ``state``.
    _sync_state_to_schedule(state, sched)
    assert state.total_clashes == 0


def solve(instance: Instance, time_limit: float = 5.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    """Guided Tabu Search with Strategic Oscillation and GLS feature penalties."""
    started = time.perf_counter()
    seconds = max(0.0, float(time_limit))
    deadline = started + seconds
    rng = random.Random(seed)
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]

    init_end = min(deadline, started + budget.share(seconds, budget.INIT))
    current_sched = _initial_schedule(ctx, init_end, started, trace, hard_deadline=deadline)

    # Quick initial bipartite teacher augmentation pass before oscillation.
    if time.perf_counter() < deadline and len(current_sched.assignments) < ctx.upper_bound:
        aug_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.AUGMENT))
        missing = _order_ids(
            [rid for rid in ctx.valid_ids if rid not in current_sched.assignments],
            ctx, "scarcity",
        )
        if missing:
            owners = _build_teacher_owners(current_sched)
            for rid in missing:
                if time.perf_counter() >= aug_end or len(current_sched.assignments) == ctx.upper_bound:
                    break
                if _augment_teacher_insert(current_sched, rid, ctx, max_depth=5,
                                           deadline=aug_end, teacher_owners=owners):
                    _record(trace, started, len(current_sched.assignments), "initial_augment")

    best_assignments = current_sched.assignments.copy()
    state = _ConflictState.from_schedule(current_sched)

    req_pen = [0] * instance.n_requests
    breakout = [0] * instance.n_requests
    # 120 (was 240): P5 sensitivity on the TUNE split (results/suite_tune/sens), Holm p=1.5e-5,
    # worst-case instance better in B, C and D. HYB v3 keeps 240 (its operator was not tested).
    max_steps = max(50, int(kwargs.get("max_steps", 120)))
    episode_options = {"lam": float(kwargs.get("lam", 0.35)),
                       "tenure": tuple(kwargs.get("tenure", (5, 12))),
                       "gls": bool(kwargs.get("gls", True)), "trades": bool(kwargs.get("trades", True))}
    episodes = improvements = trades = perturbations = restarts = 0
    consec_fails = 0
    stagnant_perturbs = 0

    while time.perf_counter() < deadline and len(best_assignments) < ctx.upper_bound:
        missing = [rid for rid in ctx.valid_ids if rid not in state.assignments]
        if not missing:
            break
        r_target = _pick_target(missing, ctx, rng, breakout)
        ep_deadline = min(deadline, time.perf_counter() + budget.share(seconds, budget.STEP))
        episodes += 1
        outcome, dropped, dirty_c, dirty_t = _oscillation_episode(
            state, ctx, r_target, rng, ep_deadline,
            max_steps=max_steps, req_pen=req_pen, **episode_options,
        )

        if outcome == "improved":
            improvements += 1
            consec_fails = 0
            stagnant_perturbs = 0
            if len(state.assignments) > len(best_assignments):
                best_assignments = state.assignments.copy()
                _record(trace, started, len(best_assignments), "tabu_oscillation")
        elif outcome == "traded":
            trades += 1
            consec_fails = 0
            # Volume decreased while keeping K; try dirty fill & augment immediately.
            repair_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.REPAIR))
            if repair_end > time.perf_counter():
                _trade_repair(state, ctx, dirty_c, dirty_t, repair_end,
                              on_count=lambda k: _record(trace, started, k, "tabu_trade_fill"))
                if len(state.assignments) > len(best_assignments):
                    best_assignments = state.assignments.copy()
                    stagnant_perturbs = 0
                    _record(trace, started, len(best_assignments), "tabu_trade_gain")
        else:
            breakout[r_target] += 1
            consec_fails += 1
            fail_limit = min(6, max(2, len(missing)))
            if consec_fails >= fail_limit and time.perf_counter() < deadline:
                perturbations += 1
                stagnant_perturbs += 1
                consec_fails = 0
                if stagnant_perturbs >= 12 and len(state.assignments) < len(best_assignments):
                    state = _ConflictState(instance, policy, best_assignments)
                    req_pen = [p // 2 for p in req_pen]
                    restarts += 1
                    stagnant_perturbs = 0
                else:
                    p_size = min(30, max(3, 3 + stagnant_perturbs * 2 + len(state.assignments) // 160))
                    p_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.PERTURB))
                    _penalty_perturb_and_repair(
                        state, ctx, rng, p_end, req_pen, breakout,
                        p_size, perturbations, started, trace,
                    )
                    if len(state.assignments) > len(best_assignments):
                        best_assignments = state.assignments.copy()
                        stagnant_perturbs = 0
                        _record(trace, started, len(best_assignments), "tabu_perturb_gain")

    best_sched = Schedule(instance, policy, best_assignments)
    return _result(best_sched, ctx, "tabu_gls", started, seed, trace, {
        "episodes": episodes,
        "oscillation_improvements": improvements,
        "duration_trades": trades,
        "perturbations": perturbations,
        "restarts": restarts,
        "max_steps_per_episode": max_steps,
        "tabu_tenure_range": list(episode_options["tenure"]),
        "lambda": episode_options["lam"],
        "gls_enabled": episode_options["gls"],
        "duration_trades_enabled": episode_options["trades"],
        "strategic_oscillation": True,
        "initialization_included_in_budget": True,
    })
