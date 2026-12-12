"""Tests for the v2 additions: bounds, exact special cases, metamorphic relations,
the HYB solver, and the benchmark-v2 generators.

No extra dependency (seeded random fuzzing instead of Hypothesis). Exact optima
come from two independent exact solvers (CP-SAT optional intervals and the
time-indexed MILP) on tiny instances, or from max flow on uniform instances.
"""
from __future__ import annotations

import random

import pytest

from timetable.bounds import capacity_bound, exact_uniform, relaxation_bound, _maximal_patterns
from timetable.core import (
    HORIZON, POLICIES, Assignment, Instance, Solution, instance_text, parse_instance,
    validate_solution,
)
from timetable import generator_v2 as g
from timetable.solvers import solve
from timetable.solvers.hybrid import solve as solve_hybrid, kempe_swap, mirror
from timetable.core import Schedule


def tiny(seed: int, max_d: int = 7, uniform: int | None = None) -> Instance:
    rng = random.Random(seed)
    t, n, m = rng.randint(1, 3), rng.randint(1, 3), rng.randint(2, 5)
    durations = [uniform or rng.randint(1, max_d) for _ in range(m)]
    classes = [sorted(rng.sample(range(m), rng.randint(1, m))) for _ in range(n)]
    teachers = [sorted(rng.sample(range(m), rng.randint(0, m))) for _ in range(t)]
    return Instance(t, n, m, classes, teachers, durations, name=f"tiny{seed}")


def optimum(inst: Instance, policy: str = "session") -> int:
    exact = exact_uniform(inst, policy)
    cp = solve(inst, "cp_sat", time_limit=20, workers=4, policy=policy)
    assert cp.status == "OPTIMAL", cp.status
    assert not validate_solution(inst, cp, policy)
    if exact is not None:
        assert exact.objective == cp.objective
    return cp.objective


# --------------------------------------------------------------- bounds

def test_maximal_session_patterns_are_maximal_and_fit():
    patterns = _maximal_patterns((1, 2, 3, 4, 5, 6), 6)
    assert len(patterns) == 11
    for p in patterns:
        assert sum(d * c for d, c in p) <= 6
        assert sum(d * c for d, c in p) == 6   # with unit blocks available every maximal pattern is full


@pytest.mark.parametrize("policy", ["session", "day"])
def test_relaxation_bound_is_valid_and_not_weaker_than_capacity(policy):
    for seed in range(25):
        inst = tiny(seed, max_d=13 if policy == "day" else 7)
        opt = optimum(inst, policy)
        rb = relaxation_bound(inst, policy, time_limit=5, workers=4)
        assert opt <= rb["bound"] <= capacity_bound(inst, policy), (seed, opt, rb)


def test_relaxation_bound_never_uses_unknown_status_value():
    inst = g.sweep_instance("mixed", "xl", 1.0, 0)
    rb = relaxation_bound(inst, "session", time_limit=0.05, workers=1)
    assert rb["bound"] >= 1                     # an UNKNOWN solve must fall back to capacity
    if rb["status"] not in ("OPTIMAL", "FEASIBLE"):
        assert rb["bound"] == rb["capacity_bound"]


def test_exact_uniform_matches_cp_sat_and_is_valid():
    for seed in range(20):
        inst = tiny(100 + seed, uniform=random.Random(seed).choice([1, 6]))
        ex = exact_uniform(inst, "session")
        assert ex is not None and not validate_solution(inst, ex, "session")
        assert ex.objective == optimum(inst)


def test_exact_uniform_scales_to_maximum_size():
    inst = g.unit_instance("xl", 1.3, 0)
    ex = exact_uniform(inst, "session")
    assert not validate_solution(inst, ex, "session")
    assert ex.objective <= capacity_bound(inst)
    assert exact_uniform(g.sweep_instance("mixed", "medium", 1.0, 0)) is None


# --------------------------------------------------------------- metamorphic relations

def relabel(inst: Instance, rng: random.Random) -> Instance:
    cp = rng.sample(range(inst.n_classes), inst.n_classes)
    tp = rng.sample(range(inst.n_teachers), inst.n_teachers)
    sp = rng.sample(range(inst.n_subjects), inst.n_subjects)
    classes = [None] * inst.n_classes
    for c, row in enumerate(inst.class_subjects):
        classes[cp[c]] = sorted(sp[m] for m in row)
    teachers = [None] * inst.n_teachers
    for t, row in enumerate(inst.teacher_subjects):
        teachers[tp[t]] = sorted(sp[m] for m in row)
    durations = [0] * inst.n_subjects
    for m, d in enumerate(inst.durations):
        durations[sp[m]] = d
    return Instance(inst.n_teachers, inst.n_classes, inst.n_subjects, classes, teachers, durations)


def with_teachers(inst: Instance, teachers) -> Instance:
    return Instance(len(teachers), inst.n_classes, inst.n_subjects, inst.class_subjects, teachers, inst.durations)


def test_mr_relabelling_classes_teachers_subjects_keeps_optimum():
    for seed in range(12):
        inst = tiny(200 + seed)
        assert optimum(relabel(inst, random.Random(seed))) == optimum(inst)


def test_mr_idle_teacher_keeps_and_extra_qualification_never_decreases():
    for seed in range(12):
        inst = tiny(300 + seed)
        base = optimum(inst)
        if inst.n_teachers < 100:
            assert optimum(with_teachers(inst, [*inst.teacher_subjects, ()])) == base
            dup = [*inst.teacher_subjects, inst.teacher_subjects[0]]
            assert optimum(with_teachers(inst, dup)) >= base
        rows = [set(r) for r in inst.teacher_subjects]
        rows[0].add(random.Random(seed).randrange(inst.n_subjects))
        assert optimum(with_teachers(inst, [sorted(r) for r in rows])) >= base


def test_mr_adding_or_removing_one_request_changes_optimum_by_at_most_one():
    for seed in range(12):
        inst = tiny(400 + seed)
        base = optimum(inst)
        rows = [list(r) for r in inst.class_subjects]
        c = random.Random(seed).randrange(inst.n_classes)
        if len(rows[c]) > 1:
            smaller = [r if i != c else r[1:] for i, r in enumerate(rows)]
            k = optimum(Instance(inst.n_teachers, inst.n_classes, inst.n_subjects, smaller,
                                 inst.teacher_subjects, inst.durations))
            assert base - 1 <= k <= base


def test_mr_lengthening_a_block_never_increases_optimum():
    for seed in range(12):
        inst = tiny(500 + seed, max_d=6)
        base = optimum(inst)
        d = list(inst.durations)
        d[random.Random(seed).randrange(len(d))] += 1
        longer = Instance(inst.n_teachers, inst.n_classes, inst.n_subjects, inst.class_subjects,
                          inst.teacher_subjects, d)
        assert optimum(longer) <= base


def test_mr_disjoint_union_adds_optima():
    for seed in range(8):
        a, b = tiny(600 + seed), tiny(700 + seed)
        shift_m = a.n_subjects
        union = Instance(a.n_teachers + b.n_teachers, a.n_classes + b.n_classes, a.n_subjects + b.n_subjects,
                         [*a.class_subjects, *[[m + shift_m for m in r] for r in b.class_subjects]],
                         [*a.teacher_subjects, *[[m + shift_m for m in r] for r in b.teacher_subjects]],
                         [*a.durations, *b.durations])
        assert optimum(union) == optimum(a) + optimum(b)


@pytest.mark.parametrize("policy", ["session", "day", "week"])
def test_mr_time_reversal_of_any_solution_stays_valid(policy):
    span = POLICIES[policy]
    for seed in range(8):
        inst = g.sweep_instance("mixed", "medium", 1.0, seed)
        sol = solve(inst, "greedy", time_limit=1, policy=policy)
        rev = {}
        for rid, a in sol.assignments.items():
            d = inst.requests[rid].duration
            block = a.start // span
            rev[rid] = Assignment(a.teacher, block * span + span - (a.start - block * span) - d)
        mirrored = Solution(rev)
        assert not validate_solution(inst, mirrored, policy)
        assert mirrored.objective == sol.objective


def test_no_solver_exceeds_any_valid_bound():
    for seed in range(6):
        inst = tiny(800 + seed)
        rb = relaxation_bound(inst, "session", 5, 4)["bound"]
        for method in ("greedy", "ils", "sa", "lns", "mip", "cp_sat"):
            s = solve(inst, method, time_limit=0.5, seed=seed)
            assert not validate_solution(inst, s, "session")
            assert s.objective <= rb
        h = solve_hybrid(inst, time_limit=0.5, seed=seed)
        assert not validate_solution(inst, h, "session") and h.objective <= rb


# --------------------------------------------------------------- HYB solver

@pytest.mark.parametrize("policy", ["session", "day", "week"])
def test_hybrid_valid_monotone_and_all_operators(policy):
    inst = g.sweep_instance("scarce", "medium", 1.2, 1)
    for ops in (("ils",), ("ils", "kempe", "mirror", "window")):
        for acc in ("sa", "ils"):
            s = solve_hybrid(inst, time_limit=0.8, seed=3, policy=policy, operators=ops, acceptance=acc,
                             breakout=True)
            assert not validate_solution(inst, s, policy)
            objectives = [p["objective"] for p in s.trace]
            assert objectives == sorted(objectives)
            assert s.objective <= capacity_bound(inst, policy)


def test_hybrid_zero_budget_and_exact_special_case():
    inst = g.sweep_instance("mixed", "medium", 1.0, 2)
    s = solve_hybrid(inst, time_limit=0.0)
    assert not validate_solution(inst, s, "session")
    unit = g.unit_instance("large", 1.2, 0)
    s = solve_hybrid(unit, time_limit=1.0)
    assert s.status == "OPTIMAL" and s.objective == exact_uniform(unit).objective


def test_kempe_and_mirror_moves_keep_feasibility_and_cardinality():
    inst = g.sweep_instance("mixed", "medium", 1.2, 4)
    rng = random.Random(0)
    sol = solve(inst, "greedy", time_limit=1)
    sched = Schedule(inst, "session", sol.assignments)
    for _ in range(200):
        (kempe_swap if rng.random() < 0.5 else mirror)(sched, rng, 6, None)
        assert len(sched.assignments) == sol.objective
    assert not validate_solution(inst, Solution(dict(sched.assignments)), "session")


# --------------------------------------------------------------- generators

def test_v2_generators_are_deterministic_and_within_limits():
    for make in (lambda: g.sweep_instance("long", "large", 1.2, 0),
                 lambda: g.unit_instance("xl", 1.0, 0),
                 lambda: g.tight_instance(50, 10, 0)[0]):
        a, b = make(), make()
        assert instance_text(a) == instance_text(b)
        assert max(a.n_teachers, a.n_classes, a.n_subjects) <= 100
        assert parse_instance(instance_text(a)).n_requests == a.n_requests


@pytest.mark.parametrize("n,group,extra", [(10, 2, 0), (20, 4, 5), (100, 20, 0)])
def test_tight_planted_witness_fills_every_class_and_teacher(n, group, extra):
    inst, witness = g.tight_instance(n, group, 0, extra)
    assert not validate_solution(inst, witness, "session")
    assert witness.objective == inst.n_requests
    sched = Schedule(inst, "session", witness.assignments)
    assert all(b == (1 << HORIZON) - 1 for b in sched.class_busy)
    assert all(b == (1 << HORIZON) - 1 for b in sched.teacher_busy[:n])


EDGE_EXPECTED = {   # name: (session, day, week) optimum
    "edge_single": (1, 1, 1), "edge_long_block": (1, 2, 2), "edge_full_week": (0, 0, 1),
    "edge_too_long": (0, 0, 0), "edge_unqualified": (3, 3, 3), "edge_idle_teacher": (2, 2, 2),
    "edge_empty_class": (1, 1, 1), "edge_teacher_bottleneck": (10, 10, 10), "edge_class_overload": (10, 10, 10),
}


@pytest.mark.parametrize("name", sorted(EDGE_EXPECTED))
def test_edge_cases_have_expected_optimum_under_every_policy(name):
    inst = parse_instance(g.EDGE_CASES[name][0], name)
    for policy, expected in zip(("session", "day", "week"), EDGE_EXPECTED[name]):
        assert optimum(inst, policy) == expected, policy
        for method in ("greedy", "ils"):
            s = solve(inst, method, time_limit=0.3, policy=policy)
            assert not validate_solution(inst, s, policy) and s.objective <= expected
        h = solve_hybrid(inst, time_limit=0.3, policy=policy)
        assert h.objective == expected or h.objective <= expected


# ---------------------------------------------------------------------------
# Regressions found by the v2 evaluation (04/12/2026)
# ---------------------------------------------------------------------------
from pathlib import Path
import time
from unittest import mock

from timetable.core import load_instance
from timetable.solvers import greedy as greedy_mod
from timetable.solvers.ils import _initial_schedule

TIGHT50 = Path(__file__).resolve().parents[1] / "data/legacy/set2_structured/tight_n50_g10_x0_s0.txt"


def _first_pass(inst, policy="session"):
    ctx = greedy_mod._prepare(inst, policy)
    sched = Schedule(inst, policy)
    greedy_mod._fill(sched, ctx.valid_ids, ctx, time.perf_counter() + 60, strategy="scarcity")
    return ctx, len(sched.assignments)


def test_initialization_completes_first_pass_even_after_its_share_expired():
    # Bug: ILS/SA/HYB cut construction at min(1 s, 25 %) and searched from a
    # half-built schedule; on tight_n100 they finished below plain greedy.
    inst = load_instance(TIGHT50)
    ctx, full = _first_pass(inst)
    now = time.perf_counter()
    sched = _initial_schedule(ctx, now - 1.0, now, [], hard_deadline=now + 60)
    assert len(sched.assignments) >= full
    # Without a hard deadline the old (soft-only) behaviour is still available.
    assert len(_initial_schedule(ctx, now - 1.0, now, []).assignments) == 0


def test_warm_start_portfolio_time_never_truncates_the_first_order():
    inst = load_instance(TIGHT50)
    _, full = _first_pass(inst)
    sol = greedy_mod.solve(inst, time_limit=60, portfolio_time=0.0)
    assert sol.objective == full and sol.info["variants_completed_or_started"] == {"scarcity": full}


def test_cp_sat_and_mip_warm_start_is_a_complete_greedy_pass():
    # Bug: a 0.1 s cap gave CP-SAT 87 and MILP 150 of 3,500 on tight_n100.
    inst = load_instance(TIGHT50)
    _, full = _first_pass(inst)
    for method in ("cp_sat", "mip", "lns"):
        sol = solve(inst, method, time_limit=4.0, workers=1)
        assert not validate_solution(inst, sol, "session")
        assert sol.objective >= full, method
        if method != "lns":
            assert sol.info["seed_objective"] >= full, method


def test_trace_keeps_intermediate_points_of_a_dense_burst():
    # Bug: every point within 10 ms of the previous one replaced it, so a fast
    # construction collapsed into ONE point at its end (anytime value 0).
    clock = iter([i * 0.002 for i in range(1, 1001)])      # one insert every 2 ms
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    with mock.patch.object(greedy_mod.time, "perf_counter", lambda: next(clock)):
        for k in range(1, 1001):
            greedy_mod._record(trace, 0.0, k, "burst")
    times = [p["time"] for p in trace]
    assert times == sorted(times) and len(trace) >= 150      # ~2 s / 10 ms buckets
    for a, b in zip(trace, trace[1:]):
        assert b["objective"] > a["objective"]
    # The value reported at t=1 s is what had really been reached by then.
    at_1s = max(p["objective"] for p in trace if p["time"] <= 1.0)
    assert 490 <= at_1s <= 500


@pytest.mark.parametrize("method", ["ils", "sa", "hybrid"])
def test_metaheuristics_never_finish_below_their_greedy_start(method):
    inst = load_instance(TIGHT50)
    began = time.perf_counter()
    _, full = _first_pass(inst)
    # The invariant holds only if one greedy pass fits in the budget. A fixed
    # 0.6 s was flaky on a throttling laptop, so scale with the measured speed.
    budget = max(3.0, 8 * (time.perf_counter() - began))
    s = (solve_hybrid(inst, time_limit=budget, seed=1) if method == "hybrid"
         else solve(inst, method, time_limit=budget, seed=1))
    assert not validate_solution(inst, s, "session")
    assert s.objective >= full
