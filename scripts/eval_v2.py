#!/usr/bin/env python3
"""Run the benchmark-v2 evaluation protocol (resumable, every run validated).

Groups:
  main    policy session, 5 s, all non-edge instances; stochastic methods 10 seeds,
          CP-SAT 3 seeds, deterministic methods 1 run
  long    30 s, 10 seeds, ILS / SA / HYB on the hardest instances of ``main``
  policy  policies day and week, 5 s, a mixed subset
  edge    hand-made corner cases, every method, every policy, 1 s

Each run appends one JSON line to results/v2/<group>/runs.jsonl. Re-running the
same command skips finished runs. Every solver gets one worker thread;
``--jobs`` independent runs execute in parallel processes.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import os
from pathlib import Path
import platform
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data/benchmark_v2"
OUT = ROOT / "results/v2"
METHODS = ("greedy", "cp_sat", "ils", "sa", "lns", "mip", "hybrid")
STOCHASTIC = ("ils", "sa", "lns", "hybrid")
CHECKPOINTS = (0.5, 1.0, 2.0, 5.0, 10.0, 30.0)


def run_one(job: dict) -> dict:
    from timetable.core import load_instance, validate_solution
    from timetable.solvers import solve
    from timetable.solvers.hybrid import solve as solve_hybrid

    inst = load_instance((ROOT / job["data"] if "data" in job else DATA) / job["file"])
    began = time.perf_counter()
    kwargs = dict(time_limit=job["budget"], seed=job["seed"], policy=job["policy"], workers=1)
    try:
        if job["method"] == "hybrid":
            sol = solve_hybrid(inst, **kwargs)
        else:
            sol = solve(inst, job["method"], **kwargs)
        measured = time.perf_counter() - began
        errors = validate_solution(inst, sol, job["policy"])
        trace = sol.trace or []

        def at(t):
            best = 0
            for point in trace:
                if point["time"] <= t:
                    best = max(best, point["objective"])
            return best if trace else sol.objective
        ref = inst.metadata.get("reference", {}).get(job["policy"], {})
        return {**job, "objective": sol.objective, "status": sol.status, "valid": not errors,
                "errors": errors[:3], "wall": measured, "solver_bound": sol.bound,
                "ref_bound": ref.get("bound"), "ref_optimum": ref.get("optimum"),
                "L": inst.n_requests, "family": inst.metadata.get("family"),
                "structure": inst.metadata.get("structure"), "size": inst.metadata.get("size"),
                "load": inst.metadata.get("load"),
                "anytime": {str(c): at(c) for c in CHECKPOINTS if c <= job["budget"] + 1e-9}}
    except Exception as exc:  # recorded, never hidden
        return {**job, "objective": None, "status": "RUN_ERROR", "valid": False,
                "errors": [f"{type(exc).__name__}: {exc}"], "wall": time.perf_counter() - began}


def instances(include_edge: bool = False) -> list[dict]:
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    return [m for m in manifest if include_edge == (m["family"] == "edge")]


def jobs_for(group: str, args) -> list[dict]:
    jobs = []
    if group == "main":
        for meta in instances():
            for method in METHODS:
                seeds = range(args.seeds) if method in STOCHASTIC else range(3 if method == "cp_sat" else 1)
                for seed in seeds:
                    jobs.append(dict(group=group, file=meta["file"], instance=meta["name"], method=method,
                                     seed=seed, budget=5.0, policy="session"))
    elif group == "long":
        main = [json.loads(line) for line in (OUT / "main/runs.jsonl").read_text(encoding="utf-8").splitlines()]
        gaps = {}
        for r in main:
            if r.get("valid") and r["method"] in STOCHASTIC and r["ref_bound"]:
                gaps.setdefault(r["instance"], []).append((r["ref_bound"] - r["objective"]) / r["ref_bound"])
        hardest = sorted(gaps, key=lambda k: -sum(gaps[k]) / len(gaps[k]))[:args.long_instances]
        files = {m["name"]: m["file"] for m in instances()}
        for name in hardest:
            for method in ("ils", "sa", "hybrid"):
                for seed in range(args.seeds):
                    jobs.append(dict(group=group, file=files[name], instance=name, method=method, seed=seed,
                                     budget=30.0, policy="session"))
    elif group == "policy":
        subset = [m for m in instances() if m["name"] in args.policy_instances]
        for meta in subset:
            for policy in ("day", "week"):
                for method in ("greedy", "cp_sat", "ils", "sa", "hybrid"):
                    for seed in range(3 if method in STOCHASTIC else 1):
                        jobs.append(dict(group=group, file=meta["file"], instance=meta["name"], method=method,
                                         seed=seed, budget=5.0, policy=policy))
    elif group == "edge":
        for meta in instances(include_edge=True):
            for policy in ("session", "day", "week"):
                for method in METHODS:
                    jobs.append(dict(group=group, file=meta["file"], instance=meta["name"], method=method,
                                     seed=0, budget=1.0, policy=policy))
    return jobs


def key(job: dict) -> tuple:
    return (job["instance"], job["method"], job["seed"], job["budget"], job["policy"])


def code_digest() -> str:
    """SHA-256 over every timetable/*.py; a run is reused only under the same code."""
    import hashlib
    h = hashlib.sha256()
    for path in sorted((ROOT / "timetable").rglob("*.py")):
        h.update(path.relative_to(ROOT).as_posix().encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def main() -> int:
    global DATA, OUT
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("group", choices=("main", "long", "policy", "edge"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--long-instances", type=int, default=8)
    ap.add_argument("--policy-instances", nargs="+", default=[
        "sweep_mixed_medium_r100_s0", "sweep_long_medium_r120_s0", "sweep_scarce_large_r100_s0",
        "sweep_short_medium_r120_s0", "tight_n20_g4_x0_s0", "hdtt6_block2", "unit_medium_r100_s0",
        "sweep_teacherbound_medium_r100_s0"])
    ap.add_argument("--data", help="benchmark folder relative to the project (default data/benchmark_v2)")
    ap.add_argument("--results", help="results folder relative to the project (default results/v2)")
    args = ap.parse_args()
    if bool(args.data) != bool(args.results):
        ap.error("--data and --results go together, so two benchmarks never share a results folder")
    if args.data:
        DATA, OUT = ROOT / args.data, ROOT / args.results
    out = OUT / args.group
    out.mkdir(parents=True, exist_ok=True)
    runs_path = out / "runs.jsonl"
    digest = code_digest()
    done = set()
    if runs_path.exists():
        records = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines()]
        stale = [r for r in records if r.get("code_sha256") != digest]
        if stale:
            raise SystemExit(f"{runs_path} holds {len(stale)} runs measured with different solver code; "
                             "move it away before re-running this group")
        done = {key(r) for r in records}
    extra = {"code_sha256": digest, **({"data": args.data} if args.data else {})}
    todo = [dict(j, **extra) for j in jobs_for(args.group, args) if key(j) not in done]
    # Randomised (but reproducible) execution order. Submitting in
    # instance/method/seed order made all seeds of one method run side by side,
    # so a burst of CPU throttling on a 4-core laptop could bias one method
    # systematically (observed: 2.5x slower construction for co-scheduled runs).
    random.Random(20261204).shuffle(todo)
    env = {"group": args.group, "python": platform.python_version(), "platform": platform.platform(),
           "logical_cpus": os.cpu_count(), "parallel_runs": args.jobs, "workers_per_solver": 1,
           "seeds": args.seeds, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
           "n_jobs_total": len(todo) + len(done), "n_jobs_reused": len(done),
           "code_sha256": digest, "execution_order": "shuffled, random.Random(20261204)"}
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
            if i % 25 == 0 or not r["valid"]:
                print(f"[{i}/{len(todo)}] {r['instance']} {r['method']} s{r['seed']} {r['policy']} "
                      f"K={r['objective']} {r['status']} valid={r['valid']}", flush=True)
    env["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    env["invalid_runs"] = failures
    (out / "environment.json").write_text(json.dumps(env, indent=2), encoding="utf-8")
    print(f"done; invalid runs: {failures}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
