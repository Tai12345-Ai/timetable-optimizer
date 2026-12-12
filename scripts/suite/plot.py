"""Charts for the report from results/suite (and results/suite_tune/sens).

Usage: python scripts/suite/plot.py [--out results/suite] [--sens results/suite_tune/sens]

Writes PNG figures into <out>/figures/:
  rank_main.png        average Friedman rank per method (main, session, ranked instances)
  gap_heatmap.png      mean gap % to best known, method x category (main)
  anytime_long.png     mean gap % against time, 30 s budget (long)
  anytime_xlong.png    the same at 120 s (xlong), MILP included
  policy_all_heatmap.png  mean gap % method x policy on B, C, E test and F ood (policy_all)
  hybrid_pair.png      per-instance gap of HYB v3 against HYB v2 (main)
  policy_heatmap.png   mean gap % method x policy (policy group + main session on the same instances)
  sensitivity.png      P5: change in mean gap % of every variant against its default (TUNE split)
Every figure has a CSV twin in <out>/tables/ (written by scripts/suite/analyze.py) or alongside it.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/suite"))
from analyze import annotate, best_known, friedman, per_instance  # noqa: E402
from evaluate import GROUPS, METHODS, manifest  # noqa: E402

# Validated categorical palette (8 slots, fixed order; colour follows the method).
SLOT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
ANYTIME_METHODS = ["cp_sat", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2"]
COLOR = dict(zip(ANYTIME_METHODS, SLOT))
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE_RAMP = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
LABEL = {"greedy": "Greedy", "cp_sat": "CP-SAT", "mip": "MILP", "ils": "ILS", "sa": "SA", "lns": "LNS",
         "tabu_gls": "Tabu-GLS", "memetic": "Memetic", "hybrid": "HYB v3", "hybrid_v2": "HYB v2"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.titlesize": 10, "axes.titleweight": "bold",
    "axes.titlecolor": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "savefig.dpi": 200, "savefig.bbox": "tight", "figure.facecolor": "white"})


def load_runs(out: Path) -> tuple[dict, list[dict]]:
    meta = {m["name"]: m for m in manifest()}
    runs = []
    for g in GROUPS:
        p = out / g / "runs.jsonl"
        if p.exists():
            runs += [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]
    return meta, runs


def ranked(a: dict) -> bool:
    return a["split"] != "sanity" and not a["uniform"]


VI = False  # --lang vi: Vietnamese axis labels, no title or caveat (the report caption carries them)


def T(en: str, vi: str) -> str:
    return vi if VI else en


def title(ax, text: str) -> None:
    if not VI:
        ax.set_title(text)


def caption(fig, text: str) -> None:
    """Caveat line placed just under the lowest axes, whatever the figure height."""
    if VI:
        return
    fig.canvas.draw()
    bottom = min(a.get_tightbbox().y0 for a in fig.axes) / fig.bbox.height
    fig.text(0.02, bottom - 0.01, text, ha="left", va="top", fontsize=7.5, color=INK2, wrap=True)


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def heatmap(ax, rows: list[str], cols: list[str], values: dict, fmt="{:.2f}") -> None:
    vmax = max((v for v in values.values() if v is not None), default=1.0) or 1.0
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", BLUE_RAMP)
    grid = [[values.get((r, c)) for c in cols] for r in rows]
    shown = [[float("nan") if v is None else v for v in row] for row in grid]
    ax.imshow(shown, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            if v is None:
                ax.text(j, i, "–", ha="center", va="center", color=INK2, fontsize=8)
                continue
            dark = v / vmax > 0.55
            ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=8,
                    color="white" if dark else INK)
    ax.set_xticks(range(len(cols)), cols)
    ax.set_yticks(range(len(rows)), [LABEL.get(r, r) for r in rows])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)


def fig_rank(agg: dict, figdir: Path) -> None:
    insts = sorted({(i, p) for (i, p, m), a in agg.items() if ranked(a) and p == "session"})
    insts = [ip for ip in insts if all((ip[0], ip[1], m) in agg for m in METHODS)]
    if len(insts) < 3:
        return
    avg, stat, p = friedman({m: [agg[i, q, m]["gap"] for i, q in insts] for m in METHODS})
    order = sorted(METHODS, key=avg.get, reverse=True)
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    ax.barh([LABEL[m] for m in order], [avg[m] for m in order], color=SLOT[0], height=0.6)
    for k, m in enumerate(order):
        ax.text(avg[m] + 0.08, k, f"{avg[m]:.2f}", va="center", fontsize=8, color=INK)
    ax.set_xlim(0, len(METHODS) + 0.5)
    ax.set_xlabel(T("average rank (1 = best)", "hạng trung bình (1 = tốt nhất)"))
    ax.grid(axis="y", visible=False)
    title(ax, f"Average rank by gap to best known, main group, {len(insts)} instances")
    caption(fig, f"5 s per run, 1 worker, seeds averaged. Friedman chi2 = {stat:.0f}, df = {len(METHODS) - 1}, "
                 f"p = {p:.1g}.\nNon-uniform instances of tune, test and ood.")
    fig.savefig(figdir / "rank_main.png")
    plt.close(fig)
    write_csv(figdir / "rank_main.csv", ["method", "avg_rank", "instances"],
              [[m, f"{avg[m]:.3f}", len(insts)] for m in sorted(METHODS, key=avg.get)])


def fig_gap_heatmap(agg: dict, figdir: Path) -> None:
    cats = sorted({a["category"] for (i, p, m), a in agg.items() if ranked(a) and p == "session"})
    if not cats:
        return
    vals = {}
    for m in METHODS:
        for c in cats:
            g = [a["gap"] for (i, p, mm), a in agg.items()
                 if mm == m and p == "session" and ranked(a) and a["category"] == c]
            vals[m, c] = st.fmean(g) if g else None
    order = sorted(METHODS, key=lambda m: st.fmean(v for (mm, c), v in vals.items() if mm == m and v is not None))
    fig, ax = plt.subplots(figsize=(1.0 + 0.95 * len(cats), 3.8))
    heatmap(ax, order, cats, vals)
    title(ax, "Mean gap % to best known, by method and category (main)")
    caption(fig, "Lower is better. 5 s per run, session policy; rows sorted by the mean over categories.")
    fig.savefig(figdir / "gap_heatmap.png")
    plt.close(fig)
    write_csv(figdir / "gap_heatmap.csv", ["method"] + cats,
              [[m] + ["" if vals[m, c] is None else f"{vals[m, c]:.4f}" for c in cats] for m in order])


def fig_anytime(rows: list[dict], figdir: Path, group: str = "long") -> None:
    rs = [r for r in rows if r["group"] == group and r.get("anytime") and r["best_known"]]
    if not rs:
        return
    cps = sorted({float(c) for r in rs for c in r["anytime"]})
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    table = []
    for m in [*ANYTIME_METHODS, "mip"]:
        mr = [r for r in rs if r["method"] == m]
        if not mr:
            continue
        ys = []
        for c in cps:
            vals = [100 * (r["best_known"] - r["anytime"][f"{c:g}" if f"{c:g}" in r["anytime"] else str(c)])
                    / r["best_known"] for r in mr if (f"{c:g}" in r["anytime"] or str(c) in r["anytime"])]
            ys.append(st.fmean(vals) if vals else float("nan"))
        # MILP has no slot of its own in the 8-hue palette: neutral grey, dashed (secondary encoding)
        ax.plot(cps, ys, color=COLOR.get(m, INK2), linewidth=2, marker="o", markersize=4,
                linestyle="--" if m not in COLOR else "-",
                markeredgecolor="white", markeredgewidth=1, label=LABEL[m])
        table.append([m] + [f"{y:.4f}" for y in ys])
    ax.set_xscale("log")
    ax.set_xticks(cps, [f"{c:g}" for c in cps])
    ax.set_xlabel(T("time (s, log scale)", "thời gian (giây, thang log)"))
    ax.set_ylabel(T("mean gap % to best known (log scale)", "gap trung bình % tới K* (thang log)"))
    ax.set_yscale("log")
    from matplotlib.ticker import FuncFormatter
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlim(cps[0] * 0.85, cps[-1] * 1.2)
    ax.legend(frameon=False, fontsize=7.5, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.17))
    n_inst = len({r["instance"] for r in rs})
    title(ax, f"Mean gap % against time, {cps[-1]:g} s budget ({group} group, {n_inst} instances)")
    caption(fig, "Value at t is the best objective found by t. Greedy is not run in this group"
                 + ("; MILP is the dashed grey line." if any(r["method"] == "mip" for r in rs) else "."))
    fig.savefig(figdir / f"anytime_{group}.png")
    plt.close(fig)
    write_csv(figdir / f"anytime_{group}.csv", ["method"] + [f"{c:g}s" for c in cps], table)


def fig_hybrid_pair(agg: dict, figdir: Path) -> None:
    keys = sorted({(i, p) for (i, p, m), a in agg.items()
                   if m == "hybrid" and p == "session" and ranked(a) and (i, p, "hybrid_v2") in agg})
    if not keys:
        return
    markers = {"B_exact": "o", "C_structure": "s", "D_mixed": "^", "E_hard": "D", "F_xhstt": "v"}
    fig, ax = plt.subplots(figsize=(4.4, 4.0))
    rows = []
    for cat, mk in markers.items():
        pts = [(agg[i, p, "hybrid_v2"]["gap"], agg[i, p, "hybrid"]["gap"]) for i, p in keys
               if agg[i, p, "hybrid"]["category"] == cat]
        if pts:
            ax.scatter([x for x, _ in pts], [y for _, y in pts], s=26, marker=mk, color=SLOT[0], alpha=0.75,
                       edgecolors="white", linewidths=0.8, label=f"{cat} ({len(pts)})")
    for i, p in keys:
        rows.append([i, agg[i, p, "hybrid"]["category"], f"{agg[i, p, 'hybrid_v2']['gap']:.4f}",
                     f"{agg[i, p, 'hybrid']['gap']:.4f}"])
    hi = max(max(float(r[2]), float(r[3])) for r in rows) * 1.05 or 1.0
    ax.plot([0, hi], [0, hi], color=AXIS, linewidth=1, linestyle="--")
    ax.set_xlim(0, hi)
    ax.set_ylim(0, hi)
    ax.set_xlabel(T("HYB v2 mean gap %", "gap trung bình % của HYB v2"))
    ax.set_ylabel(T("HYB v3 mean gap %", "gap trung bình % của HYB v3"))
    better = sum(float(r[3]) < float(r[2]) for r in rows)
    worse = sum(float(r[3]) > float(r[2]) for r in rows)
    title(ax, "HYB v3 against HYB v2, per instance (main)")
    ax.text(0.03 * hi, 0.95 * hi, T(f"below the line: v3 better ({better})\nabove: v2 better ({worse})", f"dưới đường chéo: v3 tốt hơn ({better})\ntrên: v2 tốt hơn ({worse})"),
            va="top", fontsize=7.5, color=INK2)
    ax.legend(frameon=False, fontsize=7.5, loc="lower right")
    caption(fig, "Gap averaged over 5 seeds, 5 s per run, session policy.")
    fig.savefig(figdir / "hybrid_pair.png")
    plt.close(fig)
    write_csv(figdir / "hybrid_pair.csv", ["instance", "category", "gap_hybrid_v2", "gap_hybrid_v3"], rows)


def fig_policy(agg: dict, figdir: Path, pol_inst: set, name: str = "policy_heatmap",
               scope: str = "D_mixed test") -> None:
    if not pol_inst:
        return
    policies = ["session", "day", "week"]
    methods = [m for m in METHODS if m != "hybrid_v2"]
    vals = {}
    for m in methods:
        for p in policies:
            g = [a["gap"] for (i, pp, mm), a in agg.items() if mm == m and pp == p and i in pol_inst]
            vals[m, p] = st.fmean(g) if g else None
    order = sorted(methods, key=lambda m: vals[m, "session"] if vals[m, "session"] is not None else 1e9)
    fig, ax = plt.subplots(figsize=(3.8, 3.8))
    heatmap(ax, order, policies, vals)
    title(ax, f"Mean gap % by policy ({scope}, {len(pol_inst)} instances)")
    caption(fig, "session from the main group (5 seeds); day and week from the policy group (3 seeds). "
                 "Gap is to the best known for that policy.")
    fig.savefig(figdir / f"{name}.png")
    plt.close(fig)
    write_csv(figdir / f"{name}.csv", ["method"] + policies,
              [[m] + ["" if vals[m, p] is None else f"{vals[m, p]:.4f}" for p in policies] for m in order])


def fig_sensitivity(sens: Path, figdir: Path) -> None:
    dec = sens / "decision.txt"
    if not dec.exists():
        return
    rows = []
    for line in dec.read_text(encoding="utf-8").splitlines():
        parts = [x.strip() for x in line.split("|")]
        if len(parts) == 9 and parts[1].startswith(":"):
            rows.append({"method": parts[0], "variant": parts[1][1:], "gap": float(parts[2]),
                         "default": float(parts[3]), "p_holm": parts[6], "decision": parts[8]})
    if not rows:
        return
    fig, ax = plt.subplots(figsize=(5.6, 0.2 * len(rows) + 1.2))
    labels = []
    for k, r in enumerate(rows):
        d = r["gap"] - r["default"]
        adopt = r["decision"] == "ADOPT"
        ax.plot([0, d], [k, k], color=GRID, linewidth=2, zorder=1)
        ax.scatter([d], [k], s=36, color=SLOT[0] if adopt else INK2, zorder=2,
                   edgecolors="white", linewidths=0.8)
        labels.append(f"{LABEL.get(r['method'], r['method'])}  {r['variant']}")
        if adopt:
            ax.text(d, k - 0.45, T("ADOPT", "CHẤP NHẬN"), ha="center", va="bottom", fontsize=7, color=SLOT[0],
                    fontweight="bold")
    ax.axvline(0, color=AXIS, linewidth=1)
    ax.set_yticks(range(len(rows)), labels, fontsize=7.5)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(T("change in mean gap % against the method's default (negative = better)", "thay đổi gap trung bình % so với mặc định (âm = tốt hơn)"))
    title(ax, "P5 sensitivity: one-at-a-time variants on the TUNE split")
    caption(fig, "67 tune instances x 2 seeds x 5 s. ADOPT needs Holm-adjusted Wilcoxon p < 0.05 across the "
                 "method's variants and no category's worst-case instance getting worse.")
    fig.savefig(figdir / "sensitivity.png")
    plt.close(fig)
    write_csv(figdir / "sensitivity.csv", ["method", "variant", "mean_gap", "default_gap", "p_holm", "decision"],
              [[r["method"], r["variant"], r["gap"], r["default"], r["p_holm"], r["decision"]] for r in rows])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "suite")
    ap.add_argument("--sens", type=Path, default=ROOT / "results" / "suite_tune" / "sens")
    ap.add_argument("--lang", choices=("en", "vi"), default="en")
    args = ap.parse_args()
    global VI
    VI = args.lang == "vi"
    if VI:
        LABEL["lns"] = "CP-LNS"
    figdir = args.out / ("figures_vi" if VI else "figures")
    figdir.mkdir(parents=True, exist_ok=True)
    meta, runs = load_runs(args.out)
    best = best_known(meta, runs)
    rows = annotate(meta, runs, best)
    main_rows = [r for r in rows if r["group"] in ("main", "policy", "policy_all")]
    agg = per_instance(main_rows)
    fig_rank(agg, figdir)
    fig_gap_heatmap(agg, figdir)
    fig_anytime(rows, figdir)
    fig_anytime(rows, figdir, "xlong")
    fig_hybrid_pair(agg, figdir)
    uniform = {i for (i, _, _), a in agg.items() if a["uniform"]}
    by_group = {g: {r["instance"] for r in rows if r["group"] == g} - uniform for g in ("policy", "policy_all")}
    if by_group["policy"]:
        fig_policy(agg, figdir, by_group["policy"])
    if by_group["policy_all"]:
        fig_policy(agg, figdir, by_group["policy_all"], "policy_all_heatmap", "B, C, E test and F ood")
    fig_sensitivity(args.sens, figdir)
    print("figures:", ", ".join(sorted(p.name for p in figdir.glob("*.png"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
