"""Comprehensive tests for the 9-method / 4-group upgrade.

Covers:
  1. ``exact_uniform`` matching CP-SAT OPTIMAL across uniform durations under
     ``session``, ``day``, and ``week``.
  2. Decomposed MILP (``u[c,m,s]``/``v[t,m,s]``) matching expanded MILP and
     CP-SAT OPTIMAL across 15+ random instances (all 3 policies) with clear
     variable-count reduction.
  3. Group 3 helpers (``_dirty_pool``, ``_augment_teacher_insert``, ``_result``
     bound_source preservation).
  4. Group 4 solvers (``tabu_gls``, ``memetic``, ``hybrid`` HYB v2): validity
     under all 3 policies, ``time_limit=0``, monotone traces, never exceeding
     ``relaxation_bound``, and never finishing below Greedy on ``tight_n50``.
  5. CLI ``python -m timetable solve data/examples/sample.txt --method <m>``
     succeeding for all 9 methods.
"""
from __future__ import annotations

from pathlib import Path
import random
import subprocess
import sys
import time

import pytest

from timetable import generator_v2 as g
from timetable.bounds import capacity_bound, exact_uniform, relaxation_bound
from timetable.core import (
    Assignment, Instance, Schedule, Solution, load_instance, parse_solution,
    validate_solution,
)
from timetable.solvers import METHODS, solve
from timetable.solvers import greedy as greedy_mod

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/examples/sample.txt"
TIGHT50 = ROOT / "data/legacy/set2_structured/tight_n50_g10_x0_s0.txt"


def _random_instance(seed: int, *, t_range=(2, 5), n_range=(2, 5), m_range=(3, 6),
                     max_d: int = 6, uniform: int | None = None) -> Instance:
    rng = random.Random(seed)
    t = rng.randint(*t_range)
    n = rng.randint(*n_range)
    m = rng.randint(*m_range)
    durations = tuple(uniform if uniform is not None else rng.randint(1, max_d) for _ in range(m))
    classes = tuple(tuple(sorted(rng.sample(range(m), rng.randint(1, m)))) for _ in range(n))
    teachers = tuple(tuple(sorted(rng.sample(range(m), rng.randint(1, m)))) for _ in range(t))
    return Instance(t, n, m, classes, teachers, durations, name=f"rand_{seed}")


# ------------------------------------------------------------------ 1. exact_uniform

@pytest.mark.parametrize("policy,duration", [
    ("session", 2),
    ("session", 3),
    ("session", 4),
    ("session", 5),
    ("day", 4),
    ("day", 5),
    ("day", 7),
    ("week", 7),
])
def test_exact_uniform_general_durations_match_cp_sat(policy, duration):
    for seed in range(4):
        inst = _random_instance(1000 + duration * 31 + seed, t_range=(2, 4), n_range=(2, 4),
                                m_range=(3, 6), uniform=duration)
        ex = exact_uniform(inst, policy)
        assert ex is not None
        assert not validate_solution(inst, ex, policy)
        cp = solve(inst, "cp_sat", time_limit=15.0, workers=4, policy=policy, warm_start=False)
        assert cp.status == "OPTIMAL"
        assert not validate_solution(inst, cp, policy)
        assert ex.objective == cp.objective, (policy, duration, seed, ex.objective, cp.objective)


# ------------------------------------------------------------------ 2. decomposed MILP

def test_mip_decomposed_matches_expanded_and_cp_sat_and_reduces_variables():
    policies = ("session", "day", "week")
    total_decomposed_vars = 0
    total_expanded_vars = 0
    for idx in range(18):
        policy = policies[idx % 3]
        max_d = 6 if policy == "session" else (10 if policy == "day" else 15)
        inst = _random_instance(2000 + idx, t_range=(3, 5), n_range=(3, 5),
                                m_range=(2, 4), max_d=max_d)
        cp = solve(inst, "cp_sat", time_limit=15.0, workers=4, policy=policy, warm_start=False)
        assert cp.status == "OPTIMAL"
        mip_dec = solve(inst, "mip", time_limit=15.0, policy=policy,
                        formulation="decomposed", warm_start=False)
        mip_exp = solve(inst, "mip", time_limit=15.0, policy=policy,
                        formulation="expanded", warm_start=False)
        assert not validate_solution(inst, mip_dec, policy)
        assert not validate_solution(inst, mip_exp, policy)
        assert mip_dec.status == "OPTIMAL"
        assert mip_exp.status == "OPTIMAL"
        assert mip_dec.objective == cp.objective == mip_exp.objective, (idx, policy)
        total_decomposed_vars += mip_dec.info.get("model_variables", 0)
        total_expanded_vars += mip_exp.info.get("model_variables", 0)
    assert total_decomposed_vars < total_expanded_vars

    # Check substantial variable reduction on medium and large multi-class/multi-teacher instances.
    med = g.sweep_instance("mixed", "medium", 1.0, 0)
    dec_med = solve(med, "mip", time_limit=0.1, formulation="decomposed", max_variables=1, warm_start=False)
    exp_med = solve(med, "mip", time_limit=0.1, formulation="expanded", max_variables=1, warm_start=False)
    assert dec_med.info["model_variables"] < exp_med.info["model_variables"]

    tight = load_instance(TIGHT50)
    dec_tight = solve(tight, "mip", time_limit=0.1, formulation="decomposed", max_variables=1, warm_start=False)
    exp_tight = solve(tight, "mip", time_limit=0.1, formulation="expanded", max_variables=1, warm_start=False)
    assert dec_tight.info["model_variables"] * 4 < exp_tight.info["model_variables"]


# ------------------------------------------------------------------ 3. Group 3 helpers

def test_result_preserves_caller_bound_source():
    inst = _random_instance(3001, t_range=(2, 3), n_range=(2, 3), m_range=(2, 4), uniform=3)
    sol = solve(inst, "hybrid", time_limit=1.0, policy="session")
    assert sol.status == "OPTIMAL"
    assert sol.info["bound_source"] == "exact max-flow (uniform durations)"
    assert not validate_solution(inst, sol, "session")


def test_dirty_pool_filters_to_touched_resources_only():
    # Class 0 has subject 0 (teacher 0); Class 1 has subject 1 (teacher 1);
    # Class 2 has subject 2 (teacher 2).
    inst = Instance(
        3, 3, 3,
        ((0,), (1,), (2,)),
        ((0,), (1,), (2,)),
        (2, 2, 2),
    )
    ctx = greedy_mod._prepare(inst, "session")
    sched = Schedule(inst, "session")
    # Dirty class 0 only -> rid 0.
    assert set(greedy_mod._dirty_pool(sched, ctx, {0}, set(), ())) == {0}
    # Dirty teacher 1 only -> rid 1.
    assert set(greedy_mod._dirty_pool(sched, ctx, set(), {1}, ())) == {1}
    # Extra rid 2 plus dirty class 0 -> {0, 2}.
    assert set(greedy_mod._dirty_pool(sched, ctx, {0}, set(), (2,))) == {0, 2}
    # Scheduled requests are excluded even if dirty.
    sched.place(0, 0, 0)
    assert set(greedy_mod._dirty_pool(sched, ctx, {0}, {0}, (0, 2))) == {2}


def test_augment_teacher_insert_finds_chain_without_moving_starts():
    # 3 classes, 3 teachers, 3 subjects of duration 6.
    # Subject 0: teacher 0 only.
    # Subject 1: teachers 0, 1.
    # Subject 2: teachers 1, 2.
    # Schedule class 1 (subj 1) on teacher 0 at start 0, class 2 (subj 2) on teacher 1 at start 0,
    # and fill teachers 0, 1, 2 at all other sessions? Simpler: use policy="week" and d=60 so
    # start=0 is the ONLY valid start!
    inst = Instance(
        3, 3, 3,
        ((0,), (1,), (2,)),
        ((0, 1), (1, 2), (2,)),
        (60, 60, 60),
    )
    ctx = greedy_mod._prepare(inst, "week")
    sched = Schedule(inst, "week")
    sched.place(1, 0, 0)  # class 1 subj 1 on teacher 0
    sched.place(2, 1, 0)  # class 2 subj 2 on teacher 1
    # Now try to insert rid 0 (class 0, subj 0, eligible=[0]):
    # Requires chain: rid 0 -> t0, evict rid 1 -> t1, evict rid 2 -> t2 (depth 2).
    ok = greedy_mod._augment_teacher_insert(sched, 0, ctx, max_depth=5)
    assert ok is True
    assert len(sched.assignments) == 3
    assert sched.assignments[0] == Assignment(0, 0)
    assert sched.assignments[1] == Assignment(1, 0)
    assert sched.assignments[2] == Assignment(2, 0)
    assert not validate_solution(inst, Solution(dict(sched.assignments)), "week")

    # Failure atomicity test: add a 4th class needing subject 0 (only t0, no free teacher left).
    inst2 = Instance(
        3, 4, 3,
        ((0,), (1,), (2,), (0,)),
        ((0, 1), (1, 2), (2,)),
        (60, 60, 60),
    )
    ctx2 = greedy_mod._prepare(inst2, "week")
    sched2 = Schedule(inst2, "week", sched.assignments)
    before = dict(sched2.assignments)
    assert greedy_mod._augment_teacher_insert(sched2, 3, ctx2, max_depth=5) is False
    assert sched2.assignments == before


# ------------------------------------------------------------------ 4. Group 4 solvers

@pytest.mark.parametrize("method", ["tabu_gls", "memetic", "hybrid"])
@pytest.mark.parametrize("policy", ["session", "day", "week"])
def test_group4_solvers_valid_monotone_and_bounded(method, policy):
    inst = g.sweep_instance("scarce", "medium", 1.2, 1)
    sol = solve(inst, method, time_limit=0.6, seed=7, policy=policy)
    assert not validate_solution(inst, sol, policy)
    assert 0 <= sol.objective <= capacity_bound(inst, policy)
    times = [p["time"] for p in sol.trace]
    objs = [p["objective"] for p in sol.trace]
    assert times == sorted(times)
    assert objs == sorted(objs)
    assert objs[-1] == sol.objective


@pytest.mark.parametrize("method", list(METHODS))
def test_all_9_methods_zero_budget_valid(method):
    inst = Instance(1, 1, 1, ((0,),), ((0,),), (2,))
    sol = solve(inst, method, time_limit=0.0, seed=0, policy="session")
    assert not validate_solution(inst, sol, "session")
    assert sol.objective == 0
    assert sol.status != "OPTIMAL"


@pytest.mark.parametrize("method", ["tabu_gls", "memetic", "hybrid"])
def test_group4_never_exceed_relaxation_bound(method):
    for seed in range(5):
        inst = _random_instance(4000 + seed, t_range=(2, 3), n_range=(2, 4), m_range=(3, 5), max_d=6)
        rb = relaxation_bound(inst, "session", time_limit=5.0, workers=4)["bound"]
        sol = solve(inst, method, time_limit=0.5, seed=seed, policy="session")
        assert not validate_solution(inst, sol, "session")
        assert sol.objective <= rb


@pytest.mark.parametrize("method", ["tabu_gls", "memetic", "hybrid"])
def test_group4_never_finish_below_greedy_on_tight50(method):
    inst = load_instance(TIGHT50)
    began = time.perf_counter()
    ctx = greedy_mod._prepare(inst, "session")
    sched = Schedule(inst, "session")
    greedy_mod._fill(sched, ctx.valid_ids, ctx, began + 60.0, strategy="scarcity")
    full = len(sched.assignments)
    budget = max(3.0, 8.0 * (time.perf_counter() - began))
    sol = solve(inst, method, time_limit=budget, seed=1, policy="session")
    assert not validate_solution(inst, sol, "session")
    assert sol.objective >= full


# ------------------------------------------------------------------ 5. CLI for all 9 methods

def test_methods_registry_has_all_9_methods():
    # The 9 methods, plus the frozen HYB v2 controller kept as a baseline.
    assert METHODS == (
        "greedy", "cp_sat", "mip", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2",
    )


@pytest.mark.parametrize("method", list(METHODS))
def test_cli_solve_succeeds_for_all_9_methods(method, tmp_path):
    out_txt = tmp_path / f"sample_{method}.solution.txt"
    out_json = tmp_path / f"sample_{method}.json"
    proc = subprocess.run(
        [
            sys.executable, "-m", "timetable", "solve", str(SAMPLE),
            "--method", method, "--time-limit", "1.5", "--seed", "0",
            "--output", str(out_txt), "--json", str(out_json),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (method, proc.stdout, proc.stderr)
    inst = load_instance(SAMPLE)
    parsed = parse_solution(out_txt.read_text(encoding="utf-8"), inst)
    assert not validate_solution(inst, parsed, "session")
    assert parsed.objective > 0
    assert out_json.exists()
