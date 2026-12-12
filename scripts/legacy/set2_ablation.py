#!/usr/bin/env python3
"""Ablation of the optional HYB operators on large benchmark-v2 instances.

Each HYB variant switches one setting relative to the default HYB (Tabu-GLS
and ILS with SA-style acceptance). The ILS solver is a separate baseline.

Usage: python scripts/legacy/set2_ablation.py [--jobs 4] [--seeds 4] [--budget 5]
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import random
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/legacy"))
from set2_evaluate import code_digest  # noqa: E402

DATA = ROOT / "data/legacy/set2_structured"
OUT = ROOT / "results/reproduced/ablation"
INSTANCES = ("sweep_mixed_large_r100_s0", "sweep_short_large_r100_s0", "sweep_long_large_r120_s0",
             "sweep_teacherbound_large_r120_s0", "tight_n30_g5_x0_s0", "tight_n50_g10_x0_s0")
VARIANTS = {
    "ILS": None,
    "HYB mặc định (chấp nhận kiểu SA)": {},
    "HYB, chấp nhận kiểu ILS": {"acceptance": "ils"},
    "HYB + Kempe chain": {"operators": ("tabu_gls", "ils", "kempe")},
    "HYB + mirror": {"operators": ("tabu_gls", "ils", "mirror")},
    "HYB + sửa cửa sổ CP-SAT": {"operators": ("tabu_gls", "ils", "window")},
    "HYB + breakout": {"breakout": True},
    "HYB + 20% thời gian tính cận": {"bound_share": 0.2},
}


def run_one(job: dict) -> dict:
    from timetable.core import load_instance, validate_solution
    from timetable.solvers import solve

    inst = load_instance(DATA / f"{job['instance']}.txt")
    options = VARIANTS[job["variant"]]
    began = time.perf_counter()
    kwargs = dict(time_limit=job["budget"], seed=job["seed"], policy="session")
    if options is None:
        sol = solve(inst, "ils", workers=1, **kwargs)
    else:
        sol = solve(inst, "hybrid", **kwargs, **options)
    return {**job, "objective": sol.objective, "wall": time.perf_counter() - began,
            "valid": not validate_solution(inst, sol, "session")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--budget", type=float, default=5.0)
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any((output / name).exists() for name in ("runs.jsonl", "summary.json")):
        ap.error("Output already contains ablation results; choose a new --output directory")
    digest = code_digest()
    jobs = [dict(instance=i, variant=v, seed=s, budget=args.budget, code_sha256=digest)
            for i in INSTANCES for v in VARIANTS for s in range(args.seeds)]
    random.Random(20261204).shuffle(jobs)
    records = []
    with ProcessPoolExecutor(args.jobs) as pool, (output / "runs.jsonl").open("x", encoding="utf-8") as fh:
        for future in as_completed([pool.submit(run_one, j) for j in jobs]):
            record = future.result()
            records.append(record)
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            fh.flush()
    mean_k = {(i, v): statistics.mean(r["objective"] for r in records if r["instance"] == i and r["variant"] == v)
              for i in INSTANCES for v in VARIANTS}
    base = "HYB mặc định (chấp nhận kiểu SA)"
    summary = {"budget": args.budget, "seeds": args.seeds, "instances": list(INSTANCES), "runs": len(records),
               "invalid": sum(not r["valid"] for r in records), "code_sha256": digest,
               "variants": {v: {"total_mean_K": sum(mean_k[i, v] for i in INSTANCES),
                                "instances_above_default": sum(mean_k[i, v] > mean_k[i, base] for i in INSTANCES),
                                "instances_below_default": sum(mean_k[i, v] < mean_k[i, base] for i in INSTANCES)}
                            for v in VARIANTS}}
    (output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    for v, row in summary["variants"].items():
        print(f"{row['total_mean_K']:9.2f}  +{row['instances_above_default']} -{row['instances_below_default']}  {v}"
              .encode("ascii", "replace").decode())
    print("invalid:", summary["invalid"])
    return 1 if summary["invalid"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
