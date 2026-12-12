#!/usr/bin/env python3
"""Run the evaluation protocol on the benchmark suite (data/suite).

Groups
  sanity  A_sanity, every method, policies session/day/week, 1 s, seed 0
          (correctness only: every schedule must validate, nothing is ranked)
  main    every ranked instance (splits tune, test, ood), policy session, 5 s;
          stochastic methods SEEDS seeds, Greedy / CP-SAT / MILP one run
  long    30 s on the hardest test instances fixed by structure, never by
          results: E_hard, plus level 4 of B_exact and D_mixed (test split)
  policy  policies day and week on D_mixed test, 5 s, 3 seeds (without hybrid_v2)
  policy_all  added 12/12: policies day and week on the other categories (B, C, E test and
          F ood), 5 s, 3 seeds (without hybrid_v2), to check the policy findings beyond D
  xlong   added 12/12: 120 s on E_hard and level 4 of D_mixed (test), MILP included,
          2 seeds, to see whether the exact methods catch up with a realistic budget

hybrid is HYB v3; hybrid_v2 is the frozen v2 controller, run in main and long
only, to test on unseen instances that the redesign lost no quality.

Every run appends one JSON line to results/suite/<group>/runs.jsonl with the
solver-code hash (SHA-256 over timetable/**/*.py) and the instance file hash.
A results file that already holds runs of other code is refused, so one
folder never mixes code versions. Re-running the same command resumes.
Each solver gets one thread; --jobs runs execute in parallel processes, in a
shuffled (reproducible) order so no method is systematically co-scheduled.

Usage: python scripts/suite/evaluate.py main [--jobs 4] [--seeds 5]
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SUITE = ROOT / "data/suite"
OUT = ROOT / "results/suite"
METHODS = ("greedy", "cp_sat", "mip", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2")
STOCHASTIC = ("ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2")
LONG_METHODS = ("cp_sat", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2")
XLONG_METHODS = ("cp_sat", "mip", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2")
GROUPS = ("sanity", "main", "long", "policy", "policy_all", "xlong")
CHECKPOINTS = (0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 120.0)
INFO_KEYS = ("iterations", "generations", "episodes", "bound_source", "initialization",
             "termination", "solver_status", "seed_objective", "seed_wall_time")


def keep_awake() -> None:
    """Ask Windows not to sleep while this process runs (no power setting changes).

    A sleep during a run inflates its wall time and objective-at-budget; one
    such pause of ~375 s hit four parallel runs of a tune study on 11/12.
    """
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # CONTINUOUS | SYSTEM_REQUIRED


def code_digest() -> str:
    h = hashlib.sha256()
    for path in sorted((ROOT / "timetable").rglob("*.py")):
        h.update(path.relative_to(ROOT).as_posix().encode())
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def manifest() -> list[dict]:
    rows = []
    for category_dir in sorted(p for p in SUITE.iterdir() if (p / "manifest.json").exists()):
        for meta in json.loads((category_dir / "manifest.json").read_text(encoding="utf-8")):
            rows.append({**meta, "path": f"{category_dir.name}/{meta['file']}"})
    return rows


def run_one(job: dict) -> dict:
    from timetable.core import load_instance, validate_solution
    from timetable.solvers import solve

    path = SUITE / job["path"]
    inst = load_instance(path)
    began = time.perf_counter()
    try:
        sol = solve(inst, job["method"], time_limit=job["budget"], seed=job["seed"],
                    policy=job["policy"], workers=1)
        wall = time.perf_counter() - began
        errors = validate_solution(inst, sol, job["policy"])
        trace = sol.trace or []

        def at(t: float) -> int:
            return max((p["objective"] for p in trace if p["time"] <= t), default=0) if trace else sol.objective
        info = sol.info or {}
        return {**job, "objective": sol.objective, "status": sol.status, "valid": not errors,
                "errors": errors[:3], "wall": wall, "overrun": max(0.0, wall - job["budget"]),
                "solver_bound": sol.bound,
                "info_brief": {k: info[k] for k in INFO_KEYS if k in info and not isinstance(info[k], dict)},
                "anytime": {str(c): at(c) for c in CHECKPOINTS if c <= job["budget"] + 1e-9}}
    except Exception as exc:  # recorded, never hidden
        return {**job, "objective": None, "status": "RUN_ERROR", "valid": False,
                "errors": [f"{type(exc).__name__}: {exc}"], "wall": time.perf_counter() - began}


def _job(meta: dict, group: str, method: str, seed: int, budget: float, policy: str) -> dict:
    return {"group": group, "instance": meta["name"], "path": meta["path"], "instance_sha256": meta["sha256"],
            "category": meta["category"], "subfamily": meta["subfamily"], "level": meta["level"],
            "split": meta["split"], "uniform": meta["uniform"], "L": meta["features"]["L"],
            "method": method, "seed": seed, "budget": budget, "policy": policy}


def jobs_for(group: str, seeds: int) -> list[dict]:
    rows = manifest()
    jobs = []
    if group == "sanity":
        for meta in (m for m in rows if m["category"] == "A_sanity"):
            for policy in ("session", "day", "week"):
                for method in METHODS:
                    jobs.append(_job(meta, group, method, 0, 1.0, policy))
    elif group == "main":
        for meta in (m for m in rows if m["split"] != "sanity"):
            for method in METHODS:
                for seed in range(seeds if method in STOCHASTIC else 1):
                    jobs.append(_job(meta, group, method, seed, 5.0, "session"))
    elif group == "long":
        hard = [m for m in rows if m["category"] == "E_hard"
                or (m["category"] in ("B_exact", "D_mixed") and m["level"] == 4 and m["split"] == "test")]
        for meta in hard:
            for method in LONG_METHODS:
                for seed in range(seeds if method in STOCHASTIC else 1):
                    jobs.append(_job(meta, group, method, seed, 30.0, "session"))
    elif group == "policy":
        for meta in (m for m in rows if m["category"] == "D_mixed" and m["split"] == "test"):
            for policy in ("day", "week"):
                for method in (m for m in METHODS if m != "hybrid_v2"):  # baseline: main and long only
                    for seed in range(min(3, seeds) if method in STOCHASTIC else 1):
                        jobs.append(_job(meta, group, method, seed, 5.0, policy))
    elif group == "policy_all":
        others = [m for m in rows if (m["category"] in ("B_exact", "C_structure", "E_hard") and m["split"] == "test")
                  or m["category"] == "F_xhstt"]
        for meta in others:
            for policy in ("day", "week"):
                for method in (m for m in METHODS if m != "hybrid_v2"):
                    for seed in range(min(3, seeds) if method in STOCHASTIC else 1):
                        jobs.append(_job(meta, group, method, seed, 5.0, policy))
    elif group == "xlong":
        hard = [m for m in rows if m["category"] == "E_hard"
                or (m["category"] == "D_mixed" and m["level"] == 4 and m["split"] == "test")]
        for meta in hard:
            for method in XLONG_METHODS:
                for seed in range(min(2, seeds) if method in STOCHASTIC else 1):
                    jobs.append(_job(meta, group, method, seed, 120.0, "session"))
    return jobs


def key(job: dict) -> tuple:
    return (job["instance"], job["method"], job["seed"], job["budget"], job["policy"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("group", choices=GROUPS)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true", help="print the job count and exit")
    args = ap.parse_args()
    out = OUT / args.group
    runs_path = out / "runs.jsonl"
    digest = code_digest()
    jobs = jobs_for(args.group, args.seeds)
    if args.dry_run:
        total = sum(j["budget"] for j in jobs)
        print(f"{args.group}: {len(jobs)} runs, {total / 3600:.1f} CPU-hours of budget, "
              f"about {total / 3600 / args.jobs:.1f} h with --jobs {args.jobs}")
        return 0
    out.mkdir(parents=True, exist_ok=True)
    keep_awake()
    done = set()
    if runs_path.exists():
        records = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines() if line]
        stale = [r for r in records if r.get("code_sha256") != digest]
        if stale:
            raise SystemExit(f"{runs_path} holds {len(stale)} runs of different solver code; "
                             "move that folder away before re-running this group")
        done = {key(r) for r in records}
    todo = [dict(j, code_sha256=digest) for j in jobs if key(j) not in done]
    random.Random(20261211).shuffle(todo)
    env = {"group": args.group, "python": platform.python_version(), "platform": platform.platform(),
           "processor": platform.processor(), "logical_cpus": os.cpu_count(), "parallel_runs": args.jobs,
           "workers_per_solver": 1, "seeds": args.seeds, "code_sha256": digest,
           "hybrid_is": "HYB v3 (hybrid); HYB v2 kept as hybrid_v2",
           "started": time.strftime("%Y-%m-%d %H:%M:%S"), "n_jobs_total": len(jobs),
           "n_jobs_reused": len(done), "execution_order": "shuffled, random.Random(20261211)"}
    try:
        import ortools
        env["ortools"] = ortools.__version__
    except Exception:
        pass
    (out / "environment.json").write_text(json.dumps(env, indent=2), encoding="utf-8")
    print(f"{args.group}: {len(todo)} runs to do, {len(done)} reused", flush=True)
    failures = 0
    with ProcessPoolExecutor(args.jobs) as pool, runs_path.open("a", encoding="utf-8") as fh:
        futures = [pool.submit(run_one, j) for j in todo]
        for i, fut in enumerate(as_completed(futures), 1):
            r = fut.result()
            failures += not r["valid"]
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            if i % 100 == 0 or not r["valid"]:
                print(f"[{i}/{len(todo)}] {r['instance']} {r['method']} s{r['seed']} {r['policy']} "
                      f"K={r['objective']} {r['status']} valid={r['valid']}", flush=True)
    env.update(finished=time.strftime("%Y-%m-%d %H:%M:%S"), invalid_runs=failures)
    (out / "environment.json").write_text(json.dumps(env, indent=2), encoding="utf-8")
    print(f"done; invalid runs: {failures}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
