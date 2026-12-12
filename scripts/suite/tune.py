#!/usr/bin/env python3
"""Compare solver variants on the TUNE split only (design and sensitivity work).

Never use test or ood instances here: those measure generalisation of the
choices made with this script (docs/review.md, P4-P5).

Each variant is a method plus keyword arguments; results go to
results/suite_tune/<study>/runs.jsonl (resumable, same code-hash rule as
scripts/suite/evaluate.py) and the summary prints the mean gap to the best K any variant
of the study reached, by category, with win/tie/loss against a reference.

Usage: python scripts/suite/tune.py hyb3 [--seeds 2] [--budget 5] [--jobs 4]
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import random
import statistics as st
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/suite"))
from analyze import holm, wilcoxon  # noqa: E402
from evaluate import SUITE, code_digest, keep_awake, manifest  # noqa: E402

OUT = ROOT / "results/suite_tune"
STUDIES = {
    "hyb3": {
        "hybrid": ("hybrid", {}),
        "hybrid_v2": ("hybrid_v2", {}),
        "ils": ("ils", {}),
        "tabu_gls": ("tabu_gls", {}),
        "hyb3_ils_only": ("hybrid", {"operators": ("ils",)}),
        "hyb3_tabu_only": ("hybrid", {"operators": ("tabu_gls",)}),
    },
    # Rejected 11/12: resetting the operator evidence at each new best K was
    # significantly worse on TUNE (p = 0.005); that code is no longer in hybrid.py.
    "hyb3_reset_rejected": {
        "hybrid": ("hybrid", {}),
        "hybrid_v2": ("hybrid_v2", {}),
    },
}

# Sensitivity and ablation (P5): each main parameter at x0.5 and x2 of its
# default (bounded where x2 is not a valid value), plus component ablations.
# ``scale`` multiplies every time fraction of timetable/solvers/_budget.py.
# Decided BEFORE running (docs/review.md, P5): one round only; a default is
# replaced only if the variant is better after Holm correction over all
# variants of that method (p < 0.05) AND no category's worst instance gets worse.
SENS = {
    "ils": [{"ejection_depth": 1}, {"ejection_depth": 3}, {"perturb_scale": 0.5}, {"perturb_scale": 2.0},
            {"restart_period": 12}, {"restart_period": 48}, {"scale": 0.5}, {"scale": 2.0}],
    "sa": [{"initial_acceptance": 0.35}, {"initial_acceptance": 0.90}, {"final_acceptance": 0.005},
           {"final_acceptance": 0.02}, {"remove_share": 0.075}, {"remove_share": 0.30}],
    "tabu_gls": [{"max_steps": 120}, {"max_steps": 480}, {"tenure": (2, 6)}, {"tenure": (10, 24)},
                 {"lam": 0.175}, {"lam": 0.70}, {"gls": False}, {"trades": False}],
    "memetic": [{"pop_size": 4}, {"pop_size": 8}, {"crossover": False}, {"relink_every": 2},
                {"relink_every": 8}],
    "lns": [{"destroy_fraction": 0.06}, {"destroy_fraction": 0.24}, {"max_requests": 40},
            {"max_requests": 160}, {"repair_time": 0.225}, {"repair_time": 0.90}],
    "hybrid": [{"acceptance": "sa"}, {"scale": 0.5}, {"scale": 2.0}],
}


def _label(method: str, kwargs: dict) -> str:
    return method + "".join(f":{k}={'-'.join(map(str, v)) if isinstance(v, tuple) else v}"
                            for k, v in kwargs.items())


STUDIES["sens"] = {method: (method, {}) for method in SENS}
STUDIES["sens"].update({_label(m, kw): (m, kw) for m, variants in SENS.items() for kw in variants})


def run_one(job: dict) -> dict:
    from timetable.core import load_instance, validate_solution
    from timetable.solvers import solve

    from timetable.solvers import _budget

    inst = load_instance(SUITE / job["path"])
    kwargs = dict(job["kwargs"])
    _budget.SCALE = float(kwargs.pop("scale", 1.0))
    began = time.perf_counter()
    try:
        sol = solve(inst, job["method"], time_limit=job["budget"], seed=job["seed"], policy="session",
                    workers=1, **kwargs)
    except Exception as exc:  # recorded as an invalid run, never hidden
        return {**job, "objective": 0, "valid": False, "wall": time.perf_counter() - began,
                "error": f"{type(exc).__name__}: {exc}"}
    wall = time.perf_counter() - began
    return {**job, "objective": sol.objective, "valid": not validate_solution(inst, sol, "session"),
            "wall": wall}


def summarize(records: list[dict], reference: str) -> str:
    best = defaultdict(int)
    for r in records:
        best[r["instance"]] = max(best[r["instance"]], r["objective"])
    score = defaultdict(list)  # (variant, instance) -> gaps
    for r in records:
        b = best[r["instance"]]
        score[r["variant"], r["instance"]].append(100 * (b - r["objective"]) / b if b else 0.0)
    variants = sorted({r["variant"] for r in records})
    instances = sorted({r["instance"] for r in records})
    cat = {r["instance"]: r["category"] for r in records}
    cats = sorted(set(cat.values()))
    lines = ["variant | mean gap % | " + " | ".join(cats) + f" | W/T/L vs {reference} | invalid | max wall"]
    for v in variants:
        mean = {i: st.fmean(score[v, i]) for i in instances if (v, i) in score}
        row = [v, f"{st.fmean(mean.values()):.3f}"]
        row += [f"{st.fmean(g for i, g in mean.items() if cat[i] == c):.3f}" for c in cats]
        if v != reference:
            ref = {i: st.fmean(score[reference, i]) for i in instances if (reference, i) in score}
            common = [i for i in mean if i in ref]
            row.append(f"{sum(mean[i] < ref[i] - 1e-9 for i in common)}/"
                       f"{sum(abs(mean[i] - ref[i]) <= 1e-9 for i in common)}/"
                       f"{sum(mean[i] > ref[i] + 1e-9 for i in common)}")
        else:
            row.append("-")
        rs = [r for r in records if r["variant"] == v]
        row += [str(sum(not r["valid"] for r in rs)), f"{max(r['wall'] - r['budget'] for r in rs):+.2f}"]
        lines.append(" | ".join(row))
    return "\n".join(lines)


def decide(records: list[dict]) -> str:
    """Apply the pre-registered P5 rule: each variant against its method's default."""
    best = defaultdict(int)
    for r in records:
        best[r["instance"]] = max(best[r["instance"]], r["objective"])
    gaps = defaultdict(list)
    cat = {}
    for r in records:
        gaps[r["variant"], r["instance"]].append(100 * (best[r["instance"]] - r["objective"]) / best[r["instance"]])
        cat[r["instance"]] = r["category"]
    instances = sorted(cat)
    score = {k: st.fmean(v) for k, v in gaps.items()}
    lines = ["method | variant | mean gap % | default | W/T/L | p | p Holm | worst-case by category vs default | decision"]
    for method in SENS:
        base = [score[method, i] for i in instances]
        tests, worst = {}, {}
        for kw in SENS[method]:
            v = _label(method, kw)
            if all((v, i) in score for i in instances):
                cur = [score[v, i] for i in instances]
                tests[v] = (wilcoxon(cur, base), cur)
                worst[v] = {c: (max(score[v, i] for i in instances if cat[i] == c),
                                max(score[method, i] for i in instances if cat[i] == c))
                            for c in sorted(set(cat.values()))}
        adj = holm({v: t[0][0] for v, t in tests.items()})
        for v, ((p, r, w, t, l), cur) in tests.items():
            better = st.fmean(cur) < st.fmean(base)
            no_worse = all(a <= b + 1e-9 for a, b in worst[v].values())
            decision = "ADOPT" if better and adj[v] < 0.05 and no_worse else "keep default"
            wc = ", ".join(f"{c[:1]} {a:.2f}/{b:.2f}" for c, (a, b) in worst[v].items())
            lines.append(f"{method} | {v[len(method):]} | {st.fmean(cur):.3f} | {st.fmean(base):.3f} | "
                         f"{w}/{t}/{l} | {p:.3g} | {adj[v]:.3g} | {wc} | {decision}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("study", choices=sorted(STUDIES))
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--budget", type=float, default=5.0)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--reference", default="hybrid_v2")
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args()
    out = OUT / args.study
    out.mkdir(parents=True, exist_ok=True)
    runs_path = out / "runs.jsonl"
    digest = code_digest()
    records = []
    if runs_path.exists():
        records = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines() if line]
        if any(r["code_sha256"] != digest for r in records):
            raise SystemExit(f"{runs_path} holds runs of other solver code; move it away first")
    if not args.summary_only:
        keep_awake()
        tune = [m for m in manifest() if m["split"] == "tune"]
        done = {(r["variant"], r["instance"], r["seed"], r["budget"]) for r in records}
        jobs = [{"variant": v, "method": method, "kwargs": kwargs, "instance": m["name"], "path": m["path"],
                 "category": m["category"], "seed": seed, "budget": args.budget, "code_sha256": digest}
                for v, (method, kwargs) in STUDIES[args.study].items()
                for m in tune for seed in range(args.seeds)
                if (v, m["name"], seed, args.budget) not in done]
        random.Random(20261211).shuffle(jobs)
        print(f"{args.study}: {len(jobs)} runs on {len(tune)} tune instances", flush=True)
        with ProcessPoolExecutor(args.jobs) as pool, runs_path.open("a", encoding="utf-8") as fh:
            for i, fut in enumerate(as_completed([pool.submit(run_one, j) for j in jobs]), 1):
                r = fut.result()
                records.append(r)
                fh.write(json.dumps(r) + "\n")
                fh.flush()
                if i % 100 == 0:
                    print(f"[{i}/{len(jobs)}]", flush=True)
    selected = [r for r in records if r["budget"] == args.budget]
    text = summarize(selected, args.reference)
    if args.study == "sens":
        text += "\n\n" + decide(selected)
    (out / "summary.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
