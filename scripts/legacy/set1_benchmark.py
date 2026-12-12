#!/usr/bin/env python3
"""Reproducible sequential CPU benchmark with per-run durable JSON receipts."""
from __future__ import annotations

import argparse
import csv
import importlib.metadata
from io import StringIO
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
from datetime import datetime, timezone
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from timetable.core import (load_instance, validate_solution, solution_dict,
                            cardinality_upper_bound, solution_text, POLICIES)
from timetable.solvers import solve, METHODS
from scripts.legacy.set1_verify_artifacts import STOCHASTIC, VALID_RUN_STATUSES, code_digest, sha256, verify_run


def atomic_write(path: Path, contents: str) -> None:
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        tmp.write_text(contents, encoding="utf-8", newline="\n")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def write_csv(records: list[dict], path: Path) -> None:
    columns = ["instance", "family", "size", "instance_seed", "method", "solver_seed",
               "policy", "T", "N", "M", "L", "objective", "scheduled_pct", "status",
               "valid", "time_budget", "wall_time", "measured_wall_time", "model_build_time",
               "bound", "capacity_upper_bound", "known_optimum", "gap_to_bound_pct",
               "relative_to_known_optimum_pct", "workers", "result_json"]
    contents = StringIO(newline="")
    writer = csv.DictWriter(contents, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    atomic_write(path, contents.getvalue())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/legacy/set1_synthetic")
    parser.add_argument("--output", type=Path, default=ROOT / "results/legacy/set1/main")
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=list(METHODS))
    parser.add_argument("--time-limit", type=float, default=2.0)
    parser.add_argument("--seeds", default="0", help="Solver seeds; deterministic baselines run once")
    parser.add_argument("--instance-seeds", default="", help="Optional filter on generator seeds, comma-separated")
    parser.add_argument("--families", nargs="+", default=[])
    parser.add_argument("--sizes", nargs="+", default=[])
    parser.add_argument("--policy", choices=("session", "day", "week"), default="session")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--cold-start", action="store_true")
    args = parser.parse_args()
    if not math.isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error("time-limit must be finite and positive")
    try:
        seeds = [int(v) for v in args.seeds.split(",")]
        selected_seeds = {int(v) for v in args.instance_seeds.split(",") if v.strip()}
    except ValueError:
        parser.error("Seeds must be comma-separated integers")
    if len(seeds) != len(set(seeds)) or len(args.methods) != len(set(args.methods)):
        parser.error("Methods and solver seeds must not be repeated")
    output = args.output.resolve()
    env_path = output / "environment.json"
    if output.exists() and any(output.iterdir()) and not (args.resume and env_path.is_file()):
        parser.error("Output is not empty; use a new directory or resume it with --resume")
    output.mkdir(parents=True, exist_ok=True)
    runs_dir = output / "runs"
    runs_dir.mkdir(exist_ok=True)
    instances = []
    inputs = {}
    for path in sorted(args.data.glob("*.txt")):
        if path.name.endswith(".solution.txt"):
            continue
        instance = load_instance(path)
        meta = instance.metadata
        if selected_seeds and meta.get("seed") not in selected_seeds:
            continue
        if args.families and meta.get("family") not in args.families:
            continue
        if args.sizes and meta.get("size") not in args.sizes:
            continue
        metadata_path = path.with_suffix(".meta.json")
        inputs[instance.name] = {"input_sha256": sha256(path),
                                 "metadata_sha256": sha256(metadata_path) if metadata_path.exists() else None}
        instances.append(instance)
    if not instances:
        parser.error("No instances match the filters")
    versions = {}
    for package in ("ortools", "numpy", "pandas", "matplotlib"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    environment = {"started_utc": datetime.now(timezone.utc).isoformat(),
                   "python": platform.python_version(), "platform": platform.platform(),
                   "machine": platform.machine(), "logical_cpus": os.cpu_count(),
                   "cpu_model": "unknown", "versions": versions,
                   "workers_per_solver": 1, "parallel_runs": 1, "gpu_used": False,
                   "policy": args.policy, "time_limit": args.time_limit,
                   "solver_seeds": seeds, "n_instances": len(instances),
                   "methods": args.methods, "code_sha256": code_digest(),
                   "protocol_sha256": {"runner": sha256(Path(__file__)),
                                       "validator": sha256(ROOT / "scripts/legacy/set1_verify_artifacts.py")},
                   "inputs": inputs,
                   "warm_start_exact": not args.cold_start,
                   "command": [sys.executable, *sys.argv]}
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                environment["cpu_model"] = line.split(":", 1)[1].strip()
                break
    if args.resume and env_path.exists():
        previous = json.loads(env_path.read_text(encoding="utf-8"))
        for key in ("code_sha256", "protocol_sha256", "inputs", "policy", "time_limit", "solver_seeds",
                    "methods", "warm_start_exact", "versions", "python", "platform", "cpu_model", "logical_cpus"):
            if previous.get(key) != environment.get(key):
                parser.error(f"Cannot resume: {key} differs; use a new output directory")
        environment["started_utc"] = previous["started_utc"]
    atomic_write(env_path, json.dumps(environment, indent=2))
    records = []
    failures = 0
    reused = 0
    all_started = perf_counter()
    for instance in instances:
        input_hashes = inputs[instance.name]
        for method in args.methods:
            for seed in seeds if method in STOCHASTIC else seeds[:1]:
                run_id = f"{instance.name}__{method}__s{seed}"
                receipt_path = runs_dir / f"{run_id}.json"
                solution_path = receipt_path.with_suffix(".solution.txt")
                result_json = f"runs/{run_id}.json"
                provenance = {**input_hashes, "code_sha256": environment["code_sha256"],
                              "protocol_sha256": environment["protocol_sha256"]}
                if args.resume and receipt_path.exists():
                    try:
                        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                        verify_run(receipt_path, receipt, instance, args.policy)
                        row = receipt["benchmark_record"]
                        if (any(receipt.get(key) != value for key, value in provenance.items())
                                or (row["instance"], row["method"], row["solver_seed"], row["time_budget"], row["result_json"])
                                != (instance.name, method, seed, args.time_limit, result_json)):
                            raise ValueError("Receipt belongs to a different input, protocol or run")
                    except (OSError, ValueError, KeyError, TypeError) as exc:
                        print(f"Retry {run_id}: {exc}", flush=True)
                    else:
                        records.append(row)
                        reused += 1
                        continue
                began = perf_counter()
                try:
                    sol = solve(instance, method, time_limit=args.time_limit, seed=seed,
                                policy=args.policy, workers=1, warm_start=not args.cold_start)
                    measured = perf_counter() - began
                    errors = validate_solution(instance, sol, args.policy)
                    receipt = solution_dict(instance, sol, args.policy)
                    upper = sol.bound
                    known = instance.metadata.get("known_optimum")
                    generation_policy = instance.metadata.get("policy", "session")
                    certified_policies = instance.metadata.get("valid_policies", [generation_policy])
                    planted_witness_preserved = (known == instance.n_requests
                                                 and POLICIES[args.policy] >= POLICIES[generation_policy])
                    if args.policy not in certified_policies and not planted_witness_preserved:
                        known = None
                    run_valid = not errors and sol.status in VALID_RUN_STATUSES
                    row = {"instance": instance.name, "family": instance.metadata.get("family", "example"),
                           "size": instance.metadata.get("size", "example"),
                           "instance_seed": instance.metadata.get("seed"), "method": method,
                           "solver_seed": seed, "policy": args.policy, "T": instance.n_teachers,
                           "N": instance.n_classes, "M": instance.n_subjects, "L": instance.n_requests,
                           "objective": sol.objective, "scheduled_pct": 100 * sol.objective / max(1, instance.n_requests),
                           "status": sol.status, "valid": run_valid, "time_budget": args.time_limit,
                           "wall_time": sol.wall_time, "measured_wall_time": measured,
                           "model_build_time": sol.info.get("model_build_time"), "bound": upper,
                           "capacity_upper_bound": cardinality_upper_bound(instance, args.policy),
                           "known_optimum": known,
                           "gap_to_bound_pct": 100 * (upper - sol.objective) / max(1, upper) if upper is not None else None,
                           "relative_to_known_optimum_pct": 100 * sol.objective / max(1, known) if known is not None else None,
                           "workers": 1, "result_json": result_json}
                    receipt["validation_errors"] = errors
                    if not run_valid:
                        failures += 1
                    else:
                        atomic_write(solution_path, solution_text(instance, sol))
                except Exception as exc:
                    measured = perf_counter() - began
                    failures += 1
                    row = {"instance": instance.name, "family": instance.metadata.get("family"),
                           "size": instance.metadata.get("size"), "method": method, "solver_seed": seed,
                           "policy": args.policy, "L": instance.n_requests, "status": "RUN_ERROR",
                           "valid": False, "measured_wall_time": measured, "time_budget": args.time_limit,
                           "result_json": result_json}
                    receipt = {"error": f"{type(exc).__name__}: {exc}"}
                if not row["valid"]:
                    solution_path.unlink(missing_ok=True)
                receipt["benchmark_record"] = row
                receipt.update(provenance)
                atomic_write(receipt_path, json.dumps(receipt, ensure_ascii=False, indent=2))
                records.append(row)
                write_csv(records, output / "benchmark.csv")
                print(f"{len(records):4d} {instance.name:26s} {method:7s} seed={seed} "
                      f"K={row.get('objective', '?')}/{instance.n_requests} {row['status']} "
                      f"{row['measured_wall_time']:.2f}s", flush=True)
    write_csv(records, output / "benchmark.csv")
    environment.update(finished_utc=datetime.now(timezone.utc).isoformat(),
                       elapsed_seconds=perf_counter() - all_started, n_runs=len(records), failures=failures,
                       reused_runs=reused)
    atomic_write(env_path, json.dumps(environment, indent=2))
    print(f"Saved {len(records)} runs ({reused} reused); validation/runtime failures={failures}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

