"""Independent consistency audit of results/suite.

Usage: python scripts/suite/audit.py        -> writes results/suite/audit.md, exit 1 on any hard failure

Hard checks (a failure means a bug or a corrupted record):
  completeness      every planned job of every group present exactly once, no extra job
  code hash         one solver code hash across all groups, equal to the current code
  instance hash     run's instance_sha256 equals the manifest's and the file on disk
  validity          every run valid, no RUN_ERROR
  objective range   0 <= K <= L, K <= proven reference bound, K <= the solver's own bound
  optimum           K <= known optimum (planted witness, exact flow, CP-SAT optimal)
  optimality claim  a run with status OPTIMAL reaches the best K any run found
  solver bound      a solver-reported upper bound is never below a feasible K found by another run
  anytime           checkpoints non-decreasing and never above the final K
  phase 0           HYB v3 and HYB v2 reach the exact optimum on every uniform-duration instance

Soft checks (reported, not failures): budget overruns, determinism of Greedy across seeds/groups,
policy monotonicity of best-known values (session <= day <= week), known optima no method reached.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/suite"))
from evaluate import GROUPS, OUT, SUITE, code_digest, jobs_for, manifest  # noqa: E402

KNOWN_OPT = {"PLANTED_WITNESS", "EXACT_FLOW", "CP_SAT_OPTIMAL", "BOUND_MET"}


def key(r: dict) -> tuple:
    return (r["group"], r["instance"], r["method"], r["seed"], r["policy"], r["budget"])


def main() -> int:
    meta = {m["name"]: m for m in manifest()}
    runs = {g: [json.loads(x) for x in (OUT / g / "runs.jsonl").read_text(encoding="utf-8").splitlines() if x]
            for g in GROUPS if (OUT / g / "runs.jsonl").exists()}
    allruns = [r for g in runs for r in runs[g]]
    hard: list[tuple[str, str]] = []   # (check, detail)
    soft: list[tuple[str, str]] = []
    passed: list[tuple[str, str]] = []

    def check(name: str, problems: list[str], ok_text: str) -> None:
        if problems:
            hard.extend((name, p) for p in problems[:20])
            if len(problems) > 20:
                hard.append((name, f"... {len(problems) - 20} more"))
        else:
            passed.append((name, ok_text))

    # completeness ---------------------------------------------------------------------------
    probs = []
    for g, rs in runs.items():
        env = json.loads((OUT / g / "environment.json").read_text(encoding="utf-8"))
        planned = Counter(key(j) for j in jobs_for(g, env.get("seeds", 5)))
        got = Counter(key(r) for r in rs)
        missing = planned - got
        extra = got - planned
        dup = [k for k, c in got.items() if c > 1]
        if missing or extra or dup:
            probs.append(f"{g}: missing {sum(missing.values())}, extra {sum(extra.values())}, duplicated {len(dup)}")
    check("completeness", probs, ", ".join(f"{g} {len(rs)}" for g, rs in runs.items()) + " runs, all planned jobs present once")

    # code hash ------------------------------------------------------------------------------
    hashes = Counter(r.get("code_sha256") for r in allruns)
    cur = code_digest()
    probs = [f"{h[:12]}: {c} runs" for h, c in hashes.items() if h != cur]
    check("code hash", probs, f"all {len(allruns)} runs from code {cur[:12]}, equal to the current code")

    # instance hash --------------------------------------------------------------------------
    probs = []
    disk = {}
    for name, m in meta.items():
        disk[name] = hashlib.sha256((SUITE / m["path"]).read_bytes()).hexdigest()
        if disk[name] != m["sha256"]:
            probs.append(f"{name}: file on disk differs from manifest")
    bad_run = Counter(r["instance"] for r in allruns if r["instance_sha256"] != meta[r["instance"]]["sha256"])
    probs += [f"{i}: {c} runs on a different file" for i, c in bad_run.items()]
    check("instance hash", probs, f"{len(meta)} files match the manifest; every run used the manifest file")

    # validity -------------------------------------------------------------------------------
    probs = [f"{key(r)} {r['status']} {r.get('errors')}" for r in allruns
             if not r["valid"] or r["status"] == "RUN_ERROR" or r["objective"] is None]
    check("validity", probs, "every run valid, no RUN_ERROR")

    # objective range, optimum, solver bound -------------------------------------------------
    best = defaultdict(int)
    for r in allruns:
        best[r["instance"], r["policy"]] = max(best[r["instance"], r["policy"]], r["objective"])
    probs_range, probs_opt, probs_claim, probs_bound = [], [], [], []
    for r in allruns:
        k, L = r["objective"], meta[r["instance"]]["L"] if "L" in meta[r["instance"]] else r["L"]
        ref = (meta[r["instance"]].get("reference") or {}).get(r["policy"], {})
        if not 0 <= k <= L:
            probs_range.append(f"{key(r)} K={k} outside [0, {L}]")
        if ref.get("bound") is not None and k > ref["bound"]:
            probs_range.append(f"{key(r)} K={k} > reference bound {ref['bound']}")
        if r.get("solver_bound") is not None and k > r["solver_bound"] + 1e-6:
            probs_range.append(f"{key(r)} K={k} > own bound {r['solver_bound']}")
        if ref.get("status") in KNOWN_OPT and ref.get("optimum") is not None and k > ref["optimum"]:
            probs_opt.append(f"{key(r)} K={k} > known optimum {ref['optimum']} ({ref['status']})")
        if r["status"] == "OPTIMAL" and k < best[r["instance"], r["policy"]]:
            probs_claim.append(f"{key(r)} claims OPTIMAL with K={k} < {best[r['instance'], r['policy']]}")
        if r.get("solver_bound") is not None and r["solver_bound"] + 1e-6 < best[r["instance"], r["policy"]]:
            probs_bound.append(f"{key(r)} bound {r['solver_bound']} < feasible {best[r['instance'], r['policy']]}")
    n_ref = sum(1 for r in allruns if (meta[r["instance"]].get("reference") or {}).get(r["policy"], {}).get("bound") is not None)
    check("objective range", probs_range, f"0 <= K <= L for all runs; K <= reference bound for the {n_ref} runs that have one; K <= own bound")
    check("optimum", probs_opt, "no run exceeds a known optimum")
    n_opt = sum(r["status"] == "OPTIMAL" for r in allruns)
    check("optimality claim", probs_claim, f"all {n_opt} OPTIMAL runs reach the best K found by any run")
    n_b = sum(r.get("solver_bound") is not None for r in allruns)
    check("solver bound", probs_bound, f"none of the {n_b} solver-reported bounds is below a feasible K")

    # anytime --------------------------------------------------------------------------------
    probs = []
    for r in allruns:
        a = r.get("anytime") or {}
        vals = [a[c] for c in sorted(a, key=float)]
        if any(x > y for x, y in zip(vals, vals[1:])) or (vals and vals[-1] > r["objective"]):
            probs.append(f"{key(r)} anytime {a} final K={r['objective']}")
    check("anytime", probs, f"{sum(bool(r.get('anytime')) for r in allruns)} traces non-decreasing and <= final K")

    # phase 0 on uniform instances -----------------------------------------------------------
    probs = []
    n_uni = 0
    for r in allruns:
        if r["method"] in ("hybrid", "hybrid_v2"):
            ref = (meta[r["instance"]].get("reference") or {}).get(r["policy"], {})
            if ref.get("status") == "EXACT_FLOW":
                n_uni += 1
                if r["objective"] != ref["optimum"]:
                    probs.append(f"{key(r)} K={r['objective']} != exact optimum {ref['optimum']}")
    check("phase 0", probs, f"HYB v3/v2 reach the exact-flow optimum in all {n_uni} runs on uniform instances")

    # soft: overruns -------------------------------------------------------------------------
    over = defaultdict(list)
    for r in allruns:
        over[r["method"]].append(r["wall"] - r["budget"])
    for m, xs in sorted(over.items()):
        big = [x for x in xs if x > 1.0]
        if big:
            soft.append(("overrun", f"{m}: {len(big)}/{len(xs)} runs over budget by > 1 s (max {max(big):.1f} s)"))
    worst_other = max(x for m, xs in over.items() if m != "mip" for x in xs)
    soft.append(("overrun", f"all methods except MILP: max overrun {worst_other:.2f} s"))

    # soft: greedy determinism ---------------------------------------------------------------
    g_obj = defaultdict(set)
    for r in allruns:
        if r["method"] == "greedy":
            g_obj[r["instance"], r["policy"]].add(r["objective"])
    nd = [k for k, v in g_obj.items() if len(v) > 1]
    soft.append(("greedy determinism", f"{len(nd)} of {len(g_obj)} instance-policy pairs give different Greedy K "
                 f"across groups" + (f": {nd[:5]}" if nd else "")))

    # soft: policy monotonicity --------------------------------------------------------------
    viol = []
    pol_names = {r["instance"] for g in ("policy", "policy_all") for r in runs.get(g, [])}
    for name in pol_names:
        s, d, w = best.get((name, "session")), best.get((name, "day")), best.get((name, "week"))
        if None not in (s, d, w) and not (s <= d <= w):
            viol.append(f"{name}: session {s}, day {d}, week {w}")
    soft.append(("policy order", f"raw best K found follows session <= day <= week on "
                 f"{len(pol_names) - len(viol)} of {len(pol_names)} policy instances"
                 + (f"; exceptions (search shortfall under the looser policy, not a bug; the analysis lifts "
                    f"K* accordingly): {viol[:5]}" if viol else "")))

    # soft: known optima not reached ---------------------------------------------------------
    unreached = []
    for name, m in meta.items():
        for pol, ref in (m.get("reference") or {}).items():
            if ref.get("status") in KNOWN_OPT and (name, pol) in best and best[name, pol] < ref["optimum"]:
                unreached.append(f"{name}/{pol}: best {best[name, pol]} < optimum {ref['optimum']} ({ref['status']})")
    n_known = sum(1 for m in meta.values() for p, ref in (m.get("reference") or {}).items()
                  if ref.get("status") in KNOWN_OPT and (m["name"], p) in best)
    soft.append(("known optima", f"{n_known - len(unreached)} of {n_known} known optima reached by at least one run"
                 + (f"; not reached: {len(unreached)}" if unreached else "")))
    soft.extend(("known optima", u) for u in unreached[:30])

    lines = ["# Audit of results/suite", "",
             f"{len(allruns)} runs in {', '.join(runs)}. Generated by scripts/suite/audit.py.", "",
             f"## Hard checks: {len(passed)} passed, {len({h[0] for h in hard})} failed", "",
             "| check | result |", "|---|---|"]
    lines += [f"| {n} | PASS: {t} |" for n, t in passed]
    lines += [f"| {n} | FAIL: {t} |" for n, t in hard]
    lines += ["", "## Soft checks (information)", ""] + [f"- **{n}**: {t}" for n, t in soft]
    (OUT / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if hard else 0


if __name__ == "__main__":
    raise SystemExit(main())
