"""Build a self-contained offline HTML dashboard from results/suite.

Usage: python scripts/report/build_dashboard.py [--out report/dashboard.html]

Reads only files written by scripts/suite/analyze.py (overview.csv, ranking_*.csv,
per_instance.csv, anytime.csv) and embeds them as JSON into
scripts/report/dashboard_template.html. No network or external library is needed
to open the result.
"""
import argparse
import csv
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUITE = os.path.join(ROOT, "results", "suite")
GROUPS = ["sanity", "main", "long", "xlong", "policy", "policy_all"]
SCOPES = {"": "all", "b_exact": "B_exact", "c_structure": "C_structure", "d_mixed": "D_mixed",
          "e_hard": "E_hard", "f_xhstt": "F_xhstt", "a_sanity": "A_sanity"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except ValueError:
        return v


def collect():
    summary, ranking, inst, anytime = [], [], [], []
    for g in GROUPS:
        base = os.path.join(SUITE, g)
        if not os.path.isdir(base):
            continue
        for r in read(os.path.join(base, "tables", "overview.csv")):
            summary.append([g, r["method"], num(r["runs"]), num(r["mean gap %"]), num(r["median"]),
                            num(r["worst"]), num(r["hit %"]), num(r["proven opt %"]),
                            num(r["within 1 % by 1 s %"]), num(r["within 1 % at budget %"]),
                            num(r["median s to 1 %"]), num(r["overrun max s"]), num(r["runs > 1 s over"])])
        for f in sorted(glob.glob(os.path.join(base, "tables", "ranking_*policy_*.csv"))):
            m = re.match(r"ranking_(.*?)_?_policy_(\w+)\.csv", os.path.basename(f))
            key = m.group(1).strip("_")
            scope = SCOPES.get(key, key or "all")
            rows = read(f)
            wtl = next(k for k in rows[0] if "W/T/L" in k)
            for r in rows:
                ranking.append([g, m.group(2), scope, r["method"], num(r["avg rank"]),
                                num(r["mean gap %"]), r[wtl], num(r["p Holm"])])
        for r in read(os.path.join(base, "per_instance.csv")):
            inst.append([g, r["instance"], r["category"], int(r["level"]), r["split"], r["policy"],
                         r["method"], r["uniform"] == "True", round(float(r["K_mean"]), 2),
                         num(r["best_known"]), num(r["bound"]), round(float(r["gap_mean"]), 4),
                         round(float(r["hit_rate"]), 3), int(r["runs"])])
        at = os.path.join(base, "tables", "anytime.csv")
        if g in ("main", "long", "xlong") and os.path.exists(at):
            for r in read(at):
                for k, v in r.items():
                    if k != "method" and v:
                        anytime.append([g, r["method"], float(k.replace(" s", "")), float(v)])
    return {
        "summary": {"cols": ["group", "method", "runs", "mean_gap", "median_gap", "worst_gap", "hit_pct",
                             "proven_pct", "within1_1s_pct", "within1_budget_pct", "median_s_to_1pct",
                             "overrun_max_s", "runs_over_1s"], "rows": summary},
        "ranking": {"cols": ["group", "policy", "scope", "method", "avg_rank", "mean_gap", "wtl", "p"],
                    "rows": ranking},
        "instances": {"cols": ["group", "instance", "category", "level", "split", "policy", "method",
                               "uniform", "K", "best", "bound", "gap", "hit", "runs"], "rows": inst},
        "anytime": {"cols": ["group", "method", "t", "gap"], "rows": anytime},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "report", "dashboard.html"))
    a = ap.parse_args()
    data = collect()
    with open(os.path.join(ROOT, "scripts", "report", "dashboard_template.html"), encoding="utf-8") as f:
        tpl = f.read()
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = tpl.replace("/*__DATA__*/null", blob)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(a.out, {k: len(v["rows"]) for k, v in data.items()}, f"{os.path.getsize(a.out) / 1024:.0f} KiB")


if __name__ == "__main__":
    main()
