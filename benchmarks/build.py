#!/usr/bin/env python3
"""Build one category of the benchmark suite into data/suite/<category>/.

Usage:
  python -m benchmarks.build B_exact [--bound-time 10] [--workers 8]
  python -m benchmarks.build all

Per instance it writes <name>.txt (official Topic 8 format), <name>.meta.json
and, when one exists, <name>.solution.txt (an optimal witness). The category
manifest is data/suite/<category>/manifest.json; data/suite/manifest.json
lists every category built so far.

Reference per policy, strongest first:
  PLANTED_WITNESS     a stored schedule places every request: optimum = L
  EXACT_FLOW          uniform durations: max flow + Konig colouring
  BOUND_MET           a feasible schedule found during the build meets the
                      relaxation bound: that value is the optimum
  CP_SAT_OPTIMAL      CP-SAT closed the full model (small instances only)
  BOUND               only an upper bound (relaxation or capacity)
The build also stores ``best_known``: the best feasible objective it found.
Deterministic: the same command writes byte-identical instance files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from timetable.bounds import best_bound, capacity_bound, exact_uniform  # noqa: E402
from timetable.core import instance_text, solution_text, validate_solution  # noqa: E402
from timetable.solvers import solve  # noqa: E402

from benchmarks import catalog  # noqa: E402
from benchmarks.factors import features  # noqa: E402

SUITE = ROOT / "data/suite"
POLICIES_BY_CATEGORY = {"A_sanity": ("session", "day", "week")}
EXACT_MAX_REQUESTS = 400


def reference(entry: catalog.Entry, policy: str, bound_time: float, workers: int) -> dict:
    inst = entry.instance
    began = time.perf_counter()
    cap = capacity_bound(inst, policy)
    if entry.witness is not None and not validate_solution(inst, entry.witness, policy):
        ref = {"bound": inst.n_requests, "optimum": inst.n_requests, "status": "PLANTED_WITNESS",
               "best_known": inst.n_requests}
    else:
        exact = exact_uniform(inst, policy)
        if exact is not None:
            ref = {"bound": exact.objective, "optimum": exact.objective, "status": "EXACT_FLOW",
                   "best_known": exact.objective}
        else:
            b = best_bound(inst, policy, bound_time, workers)
            bound = int(b["bound"])
            greedy = solve(inst, "greedy", time_limit=5.0, policy=policy)
            best = greedy.objective
            ref = {"bound": bound, "optimum": None, "status": "BOUND", "best_known": best,
                   "bound_source": b.get("status")}
            if best == bound:
                ref.update(optimum=bound, status="BOUND_MET")
            elif inst.n_requests <= EXACT_MAX_REQUESTS:
                exact_sol = solve(inst, "cp_sat", time_limit=max(10.0, 2 * bound_time), policy=policy,
                                  workers=workers)
                if not validate_solution(inst, exact_sol, policy):
                    best = max(best, exact_sol.objective)
                    ref["best_known"] = best
                    if exact_sol.status == "OPTIMAL":
                        ref.update(optimum=exact_sol.objective, status="CP_SAT_OPTIMAL")
                    elif best == bound:
                        ref.update(optimum=bound, status="BOUND_MET")
    ref["capacity_bound"] = cap
    ref["seconds"] = round(time.perf_counter() - began, 2)
    return ref


def build_category(category: str, bound_time: float, workers: int) -> list[dict]:
    out = SUITE / category
    out.mkdir(parents=True, exist_ok=True)
    policies = POLICIES_BY_CATEGORY.get(category, ("session",))
    manifest = []
    for entry in catalog.entries(category):
        inst = entry.instance
        path = out / f"{inst.name}.txt"
        path.write_text(instance_text(inst), encoding="utf-8")
        meta = {
            "schema_version": 3, "name": inst.name, "file": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "category": entry.category, "subfamily": entry.subfamily, "level": entry.level,
            "split": entry.split, "uniform": bool(entry.info.get("uniform", False)),
            **{k: v for k, v in entry.info.items() if k not in ("uniform",)},
            "features": features(inst),
        }
        if entry.witness is not None:
            errors = validate_solution(inst, entry.witness, "session")
            if errors or entry.witness.objective != inst.n_requests:
                raise AssertionError(f"{inst.name}: invalid witness {errors[:2]}")
            wpath = out / f"{inst.name}.solution.txt"
            wpath.write_text(solution_text(inst, entry.witness), encoding="utf-8")
            meta["witness"] = wpath.name
        meta["reference"] = {p: reference(entry, p, bound_time, workers) for p in policies}
        path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                                  encoding="utf-8")
        manifest.append(meta)
        s = meta["reference"][policies[0]]
        print(f"{inst.name:40s} L={inst.n_requests:5d} lvl={entry.level} {entry.split:6s} "
              f"bound={s['bound']:5d} best={s['best_known']} opt={s['optimum']} {s['status']} "
              f"{s['seconds']}s", flush=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    if category == "F_xhstt":
        review = [{k: v for k, v in row.items() if k != "instances"}
                  | {"instances": [{k: v for k, v in i.items() if not k.startswith("_")} for i in row["instances"]]}
                  for row in catalog.xhstt_review()]
        (out / "source_review.json").write_text(json.dumps(review, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_global_manifest()
    return manifest


def _write_global_manifest() -> None:
    rows = []
    for category in catalog.CATEGORIES:
        path = SUITE / category / "manifest.json"
        if path.exists():
            for meta in json.loads(path.read_text(encoding="utf-8")):
                rows.append({k: meta[k] for k in ("name", "file", "category", "subfamily", "level", "split",
                                                  "uniform", "sha256")}
                            | {"path": f"{category}/{meta['file']}",
                               "L": meta["features"]["L"],
                               "session": meta["reference"].get("session")})
    (SUITE / "manifest.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("category", choices=(*catalog.CATEGORIES, "all"))
    ap.add_argument("--bound-time", type=float, default=10.0)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    categories = catalog.CATEGORIES if args.category == "all" else (args.category,)
    for category in categories:
        began = time.perf_counter()
        rows = build_category(category, args.bound_time, args.workers)
        print(f"== {category}: {len(rows)} instances in {time.perf_counter() - began:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
