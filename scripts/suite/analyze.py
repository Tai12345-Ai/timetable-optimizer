#!/usr/bin/env python3
"""Analyse results/suite/<group>/runs.jsonl into analysis.md and per_instance.csv.

Definitions
  best_known(i, policy)  max of the build reference and every valid run of every
                         group on that instance and policy (so long runs raise it)
  gap                    100 * (best_known - K) / best_known, per run; a method's
                         instance score is the mean gap over its seeds
  hit                    a run that reaches best_known
  proven                 a run whose K equals the instance's upper bound (an optimum
                         certificate obtained in the analysis; data is not modified)
  overrun                wall time minus budget

Rankings use the non-uniform instances of the ranked splits; the 'uniform' flag
marks instances the exact_uniform phase solves outright, reported separately so
they do not dilute or inflate a method's score.
Statistics: Friedman on instance scores (average ranks, ties averaged), then
Wilcoxon signed-rank of every method against the best-ranked one (normal
approximation with tie correction), Holm-corrected; effect size is the matched
rank-biserial correlation r (positive = the best method is better).

Usage: python scripts/suite/analyze.py [main long policy ...]
"""
from __future__ import annotations

from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/suite"))
from evaluate import CHECKPOINTS, GROUPS, METHODS, OUT, STOCHASTIC, manifest  # noqa: E402

KNOWN_OPT = {"PLANTED_WITNESS", "EXACT_FLOW", "BOUND_MET", "CP_SAT_OPTIMAL"}
FACTORS = ("size", "rho", "tau", "eligibility", "durations", "spread")


# ------------------------------------------------------------------ statistics

def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def chi2_sf(x: float, df: int) -> float:
    """Upper tail of chi-square via the regularized incomplete gamma Q(df/2, x/2)."""
    a, z = df / 2, x / 2
    if z <= 0:
        return 1.0
    if z < a + 1:  # series for P, then Q = 1 - P
        term = total = 1 / a
        n = a
        while abs(term) > 1e-15 * abs(total):
            n += 1
            term *= z / n
            total += term
        return max(0.0, 1 - total * math.exp(-z + a * math.log(z) - math.lgamma(a)))
    b, c, d = z + 1 - a, 1e300, 1 / (z + 1 - a)  # continued fraction for Q
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return h * math.exp(-z + a * math.log(z) - math.lgamma(a))


def friedman(table: dict[str, list[float]]) -> tuple[dict[str, float], float, float]:
    methods = list(table)
    n, k = len(table[methods[0]]), len(methods)
    rank_sum = dict.fromkeys(methods, 0.0)
    ties = 0.0
    for i in range(n):
        row = [table[m][i] for m in methods]
        for m, r in zip(methods, _ranks(row)):
            rank_sum[m] += r
        for v in set(row):
            t = row.count(v)
            ties += t ** 3 - t
    stat = 12 / (n * k * (k + 1)) * sum(s * s for s in rank_sum.values()) - 3 * n * (k + 1)
    denom = 1 - ties / (n * (k ** 3 - k))
    stat = stat / denom if denom > 0 else 0.0
    return {m: s / n for m, s in rank_sum.items()}, stat, chi2_sf(stat, k - 1)


def wilcoxon(a: list[float], b: list[float]) -> tuple[float, float, int, int, int]:
    """Two-sided signed-rank test of a vs b (lower is better). Returns p, r, wins, ties, losses of a."""
    diff = [y - x for x, y in zip(a, b)]  # > 0 means a better
    wins, losses = sum(d > 0 for d in diff), sum(d < 0 for d in diff)
    nz = [d for d in diff if d != 0]
    if not nz:
        return 1.0, 0.0, 0, len(diff), 0
    ranks = _ranks([abs(d) for d in nz])
    w_plus = sum(r for r, d in zip(ranks, nz) if d > 0)
    w_minus = sum(r for r, d in zip(ranks, nz) if d < 0)
    n = len(nz)
    tie_term = sum(t ** 3 - t for t in (ranks.count(v) for v in set(ranks))) / 48
    var = n * (n + 1) * (2 * n + 1) / 24 - tie_term
    z = (w_plus - n * (n + 1) / 4) / math.sqrt(var) if var > 0 else 0.0
    return math.erfc(abs(z) / math.sqrt(2)), (w_plus - w_minus) / (w_plus + w_minus), wins, len(diff) - n, losses


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    out, running = {}, 0.0
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    for i, (key, p) in enumerate(items):
        running = max(running, min(1.0, (len(items) - i) * p))
        out[key] = running
    return out


# ------------------------------------------------------------------ data

def load(groups: list[str]) -> tuple[dict, list[dict]]:
    meta = {m["name"]: m for m in manifest()}
    runs = []
    for g in groups:
        path = OUT / g / "runs.jsonl"
        if path.exists():
            runs += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return meta, runs


def best_known(meta: dict, runs: list[dict]) -> dict:
    best = {}
    for name, m in meta.items():
        for policy, ref in (m.get("reference") or {}).items():
            best[name, policy] = ref.get("best_known") or 0
    for r in runs:
        if r["valid"] and r["objective"] is not None:
            k = (r["instance"], r["policy"])
            best[k] = max(best.get(k, 0), r["objective"])
    # Every session-feasible timetable is day-feasible and every day-feasible one is week-feasible,
    # so the optima satisfy session <= day <= week: lift the weaker policies' reference accordingly.
    for name in {n for n, _ in best}:
        for lo, hi in (("session", "day"), ("day", "week")):
            if (name, hi) in best and (name, lo) in best:
                best[name, hi] = max(best[name, hi], best[name, lo])
    return best


def annotate(meta: dict, runs: list[dict], best: dict) -> list[dict]:
    out = []
    for r in runs:
        ref = (meta[r["instance"]].get("reference") or {}).get(r["policy"], {})
        bk = best[r["instance"], r["policy"]]
        k = r["objective"] if r["valid"] and r["objective"] is not None else 0
        out.append({**r, "K": k, "best_known": bk, "bound": ref.get("bound"),
                    "gap": 100 * (bk - k) / bk if bk else 0.0, "hit": k >= bk,
                    "proven": ref.get("bound") is not None and k == ref["bound"],
                    "known_opt": ref.get("status") in KNOWN_OPT or (bk and bk == ref.get("bound")),
                    "config": meta[r["instance"]].get("config") or {}})
    return out


def per_instance(rows: list[dict]) -> dict:
    """(instance, policy, method) -> aggregated record over seeds."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["instance"], r["policy"], r["method"]].append(r)
    agg = {}
    for key, rs in groups.items():
        gaps = [r["gap"] for r in rs]
        agg[key] = {**{k: rs[0][k] for k in ("category", "subfamily", "level", "split", "uniform",
                                             "known_opt", "config", "best_known", "bound")},
                    "gap": st.fmean(gaps), "gap_sd": st.pstdev(gaps) if len(gaps) > 1 else 0.0,
                    "hit": st.fmean(r["hit"] for r in rs), "proven": st.fmean(r["proven"] for r in rs),
                    "K_mean": st.fmean(r["K"] for r in rs), "runs": len(rs)}
    return agg


# ------------------------------------------------------------------ report

def fmt(x: float | None, d: int = 2) -> str:
    return "-" if x is None else f"{x:.{d}f}"


_SINK: list[tuple[str, list[str], list[list]]] = []  # (csv name, header, rows) of the current group


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_")


def table(header: list[str], rows: list[list], name: str | None = None) -> str:
    """Markdown table; with ``name`` the same rows are also written to tables/<name>.csv."""
    if name:
        _SINK.append((_slug(name), header, rows))
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def mean_by(agg: dict, methods: list[str], keyfn, policy: str | None = None) -> tuple[list, dict]:
    cells = defaultdict(list)
    for (inst, pol, m), a in agg.items():
        if policy and pol != policy:
            continue
        k = keyfn(a)
        if k is not None:
            cells[k, m].append(a["gap"])
    keys = sorted({k for k, _ in cells}, key=str)
    return keys, cells


def block(title: str, agg: dict, methods: list[str], keyfn, stat=st.fmean, label="mean gap %") -> str:
    keys, cells = mean_by(agg, methods, keyfn)
    rows = [[k, len(cells[k, methods[0]])] + [fmt(stat(cells[k, m])) if cells[k, m] else "-" for m in methods]
            for k in keys]
    return f"### {title} ({label})\n\n" + table(["group", "n"] + methods, rows, name=f"{title} {label}")


def ranking(agg: dict, methods: list[str], select, title: str) -> str:
    insts = sorted({(i, p) for (i, p, m), a in agg.items() if select(a)})
    insts = [ip for ip in insts if all((ip[0], ip[1], m) in agg for m in methods)]
    if len(insts) < 3:
        return f"### {title}\n\ntoo few complete instances ({len(insts)})"
    data = {m: [agg[i, p, m]["gap"] for i, p in insts] for m in methods}
    avg_rank, stat, p = friedman(data)
    best = min(avg_rank, key=avg_rank.get)
    tests = {m: wilcoxon(data[best], data[m]) for m in methods if m != best}
    adj = holm({m: t[0] for m, t in tests.items()})
    rows = []
    for m in sorted(methods, key=avg_rank.get):
        if m == best:
            rows.append([m, fmt(avg_rank[m]), fmt(st.fmean(data[m]), 3), "best", "", "", ""])
        else:
            p_raw, r, w, t, l = tests[m]
            rows.append([m, fmt(avg_rank[m]), fmt(st.fmean(data[m]), 3), f"{w}/{t}/{l}",
                         f"{p_raw:.2g}", f"{adj[m]:.2g}", fmt(r)])
    return (f"### {title}\n\n{len(insts)} instances; Friedman chi2 = {stat:.1f}, df = {len(methods) - 1}, "
            f"p = {p:.2g}\n\n" + table(["method", "avg rank", "mean gap %", f"{best} W/T/L",
                                         "p", "p Holm", "r"], rows, name=title))


NEAR = 1.0  # "near-best" threshold, % gap to best_known


def time_to_near(r: dict, threshold: float = NEAR) -> float:
    """Earliest anytime checkpoint (s) at which the run is within `threshold` % of best_known; inf if never."""
    bk = r["best_known"]
    for c in sorted((r.get("anytime") or {}), key=float):
        if bk and 100 * (bk - r["anytime"][c]) / bk <= threshold + 1e-9:
            return float(c)
    return math.inf


def overview(rows: list[dict], agg: dict, methods: list[str], select) -> str:
    out = []
    for m in methods:
        rs = [r for r in rows if r["method"] == m and select(r)]
        ag = [a for (i, p, mm), a in agg.items() if mm == m and select(a)]
        if not rs:
            continue
        ko = [a["gap"] for a in ag if a["known_opt"]]
        walls = sorted(max(0.0, r["wall"] - r["budget"]) for r in rs)
        near = [r["gap"] <= NEAR + 1e-9 for r in rs]
        ttn = st.median(time_to_near(r) for r in rs)
        early = [time_to_near(r) <= 1.0 for r in rs]
        out.append([m, len(rs), sum(not r["valid"] for r in rs), fmt(st.fmean(a["gap"] for a in ag), 3),
                    fmt(st.median(a["gap"] for a in ag), 3), fmt(max(a["gap"] for a in ag)),
                    fmt(100 * st.fmean(r["hit"] for r in rs), 1), fmt(100 * st.fmean(r["proven"] for r in rs), 1),
                    fmt(st.fmean(ko), 3) if ko else "-",
                    fmt(100 * st.fmean(early), 1), fmt(100 * st.fmean(near), 1), "> budget" if math.isinf(ttn) else f"{ttn:g}",
                    fmt(walls[int(0.95 * (len(walls) - 1))]), fmt(walls[-1]), sum(w > 1.0 for w in walls)])
    return table(["method", "runs", "invalid", "mean gap %", "median", "worst", "hit %", "proven opt %",
                  "gap on known-opt", f"within {NEAR:g} % by 1 s %", f"within {NEAR:g} % at budget %",
                  f"median s to {NEAR:g} %",
                  "overrun p95 s", "overrun max s", "runs > 1 s over"], out, name="overview")


def anytime(rows: list[dict], methods: list[str], select) -> str:
    out = []
    for m in methods:
        rs = [r for r in rows if r["method"] == m and select(r) and r.get("anytime")]
        if not rs:
            continue
        cps = [c for c in CHECKPOINTS if all(str(c) in r["anytime"] for r in rs)]
        out.append([m] + [fmt(st.fmean(100 * (r["best_known"] - r["anytime"][str(c)]) / r["best_known"]
                                       if r["best_known"] else 0 for r in rs)) for c in cps])
    header_cps = [c for c in CHECKPOINTS if any(str(c) in (r.get("anytime") or {}) for r in rows)]
    return table(["method"] + [f"{c:g} s" for c in header_cps], out, name="anytime")


def seed_spread(agg: dict, select) -> str:
    rows = []
    for m in STOCHASTIC:
        sds = [a["gap_sd"] for (i, p, mm), a in agg.items() if mm == m and select(a) and a["runs"] > 1]
        if sds:
            rows.append([m, fmt(st.fmean(sds), 3), fmt(max(sds), 2)])
    return table(["method", "mean seed sd of gap", "max"], rows, name="seed variability")


def paired(agg: dict, a: str, b: str, ranked) -> str:
    """Direct paired comparison of two methods (e.g. hybrid vs hybrid_v2) by split and category."""
    groups = [("all", lambda x: True)]
    groups += [(f"split {s}", lambda x, s=s: x["split"] == s) for s in ("tune", "test", "ood")]
    groups += [(c, lambda x, c=c: x["category"] == c) for c in sorted({x["category"] for x in agg.values()})]
    rows = []
    for label, sel in groups:
        keys = sorted({(i, p) for (i, p, m), x in agg.items() if ranked(x) and sel(x)})
        keys = [k for k in keys if (*k, a) in agg and (*k, b) in agg]
        if not keys:
            continue
        xa, xb = [agg[(*k, a)]["gap"] for k in keys], [agg[(*k, b)]["gap"] for k in keys]
        pv, r, w, t, l = wilcoxon(xa, xb)
        rows.append([label, len(keys), fmt(st.fmean(xa), 3), fmt(st.fmean(xb), 3), f"{w}/{t}/{l}",
                     f"{pv:.3g}", fmt(r)])
    return (f"### {a} vs {b} (paired; W/T/L counts instances where {a} is better/equal/worse)\n\n"
            + table(["subset", "n", f"{a} gap %", f"{b} gap %", "W/T/L", "p", "r"], rows,
                    name=f"paired {a} vs {b}"))


def rank_stability(agg: dict, methods: list[str], ranked) -> str:
    """Average Friedman rank per split; Spearman correlation of the method orders."""
    ranks = {}
    for split in ("tune", "test", "ood"):
        keys = sorted({(i, p) for (i, p, m), x in agg.items() if ranked(x) and x["split"] == split})
        keys = [k for k in keys if all((*k, m) in agg for m in methods)]
        if len(keys) >= 3:
            ranks[split] = friedman({m: [agg[(*k, m)]["gap"] for k in keys] for m in methods})[0]
    if len(ranks) < 2:
        return ""

    def spearman(x: dict, y: dict) -> float:
        rx, ry = _ranks([x[m] for m in methods]), _ranks([y[m] for m in methods])
        mx, my = st.fmean(rx), st.fmean(ry)
        num = sum((u - mx) * (v - my) for u, v in zip(rx, ry))
        den = math.sqrt(sum((u - mx) ** 2 for u in rx) * sum((v - my) ** 2 for v in ry))
        return num / den if den else 1.0
    splits = list(ranks)
    rows = [[m] + [fmt(ranks[s][m]) for s in splits] for m in sorted(methods, key=ranks[splits[0]].get)]
    corr = ", ".join(f"{a}-{b}: {spearman(ranks[a], ranks[b]):.2f}"
                     for i, a in enumerate(splits) for b in splits[i + 1:])
    return ("### Rank stability across splits (average Friedman rank; overfitting to tune shows as a "
            f"method dropping on test/ood)\n\nSpearman correlation of method orders: {corr}\n\n"
            + table(["method"] + [f"rank {s}" for s in splits], rows, name="rank stability"))


def analyse(group: str, meta: dict, all_runs: list[dict], best: dict) -> str:
    _SINK.clear()
    rows = annotate(meta, [r for r in all_runs if r["group"] == group], best)
    if not rows:
        return ""
    methods = [m for m in METHODS if any(r["method"] == m for r in rows)]
    agg = per_instance(rows)
    ranked = lambda a: (group == "sanity" or a["split"] != "sanity") and not a["uniform"]  # noqa: E731
    parts = [f"# Suite analysis: group `{group}`\n",
             f"{len(rows)} runs, {len({r['instance'] for r in rows})} instances, "
             f"code {rows[0]['code_sha256'][:12]}. Gap is to best_known over all groups.\n",
             "## Overview (non-uniform instances)\n", overview(rows, agg, methods, ranked)]
    policies = sorted({r["policy"] for r in rows})
    for policy in policies:
        sub = {k: v for k, v in agg.items() if k[1] == policy}
        parts += [f"\n## Policy {policy}\n", ranking(sub, methods, ranked, f"Ranking, policy {policy}")]
        for cat in sorted({a["category"] for a in sub.values() if ranked(a)}):
            parts += ["", ranking(sub, methods, lambda a, c=cat: ranked(a) and a["category"] == c,
                                  f"Ranking {cat}, policy {policy}")]
        if "hybrid" in methods and "hybrid_v2" in methods:
            parts += ["", paired(sub, "hybrid", "hybrid_v2", ranked)]
        parts += ["", block("By category", sub, methods, lambda a: a["category"] if ranked(a) else None)]
        parts += ["", block("Worst instance by category", sub, methods,
                            lambda a: a["category"] if ranked(a) else None, stat=max, label="max gap %")]
        parts += ["", block("By category and level", sub, methods,
                            lambda a: f"{a['category']} L{a['level']}" if ranked(a) else None)]
        if group == "main":
            parts += ["", block("Generalisation by split", sub, methods,
                                lambda a: a["split"] if ranked(a) else None)]
            for split in ("tune", "test", "ood"):
                parts += ["", ranking(sub, methods, lambda a, s=split: ranked(a) and a["split"] == s,
                                      f"Ranking on {split} only")]
            parts += ["", rank_stability(sub, methods, ranked)]
            parts += ["", block("Uniform-flagged instances (excluded above)", sub, methods,
                                lambda a: a["category"] if a["uniform"] else None)]
        d_sel = lambda a: a["category"] == "D_mixed" and not a["uniform"]  # noqa: E731
        if any(d_sel(a) for a in sub.values()):
            parts.append("\n### D_mixed main effects (mean gap % per factor level)\n")
            for factor in FACTORS:
                parts += ["", block(f"factor {factor}", sub, methods,
                                    lambda a, f=factor: f"{f}={a['config'].get(f)}" if d_sel(a) else None)]
    parts += ["\n## Anytime (mean gap % to best_known at each checkpoint)\n",
              anytime(rows, methods, ranked)]
    parts += ["\n## Seed variability\n", seed_spread(agg, ranked)]
    errors = [r for r in rows if not r["valid"]]
    parts += ["\n## Invalid runs\n", "none" if not errors else
              "\n".join(f"- {r['instance']} {r['method']} s{r['seed']} {r['policy']}: {r['status']} "
                        f"{r['errors'][:1]}" for r in errors[:50])]
    tables = OUT / group / "tables"
    tables.mkdir(exist_ok=True)
    for name, header, trows in _SINK:
        with (tables / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows([header, *trows])
    with (OUT / group / "per_instance.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["instance", "policy", "method", "category", "level", "split", "uniform", "known_opt",
                    "best_known", "bound", "K_mean", "gap_mean", "gap_sd", "hit_rate", "proven_rate", "runs"])
        for (i, p, m), a in sorted(agg.items()):
            w.writerow([i, p, m, a["category"], a["level"], a["split"], a["uniform"], bool(a["known_opt"]),
                        a["best_known"], a["bound"], f"{a['K_mean']:.2f}", f"{a['gap']:.4f}",
                        f"{a['gap_sd']:.4f}", f"{a['hit']:.3f}", f"{a['proven']:.3f}", a["runs"]])
    return "\n".join(parts) + "\n"


def main() -> int:
    groups = sys.argv[1:] or [g for g in GROUPS if (OUT / g / "runs.jsonl").exists()]
    all_groups = [g for g in GROUPS if (OUT / g / "runs.jsonl").exists()]
    meta, runs = load(all_groups)
    best = best_known(meta, runs)
    for g in groups:
        text = analyse(g, meta, runs, best)
        if text:
            (OUT / g / "analysis.md").write_text(text, encoding="utf-8")
            print(f"wrote {OUT / g / 'analysis.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
