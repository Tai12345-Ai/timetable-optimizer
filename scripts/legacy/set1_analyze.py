#!/usr/bin/env python3
"""Summarize measured results only; never substitute invented scores."""
from pathlib import Path
import argparse
import json

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
ORDER = ["greedy", "cp_sat", "ils", "sa", "lns", "mip"]
LABELS = {"greedy": "Greedy", "cp_sat": "CP-SAT", "ils": "ILS", "sa": "SA", "lns": "CP-LNS", "mip": "MILP"}
COLORS = {"greedy": "#718096", "cp_sat": "#2456a6", "ils": "#16877c", "sa": "#c5841e", "lns": "#7b4bb2", "mip": "#c55068"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=ROOT / "results/legacy/set1/main")
    parser.add_argument("--charts", type=Path, default=ROOT / "results/legacy/set1/charts")
    args = parser.parse_args()
    environment = json.loads((args.results / "environment.json").read_text())
    if "finished_utc" not in environment:
        raise SystemExit("Benchmark is still running; refusing an incomplete analysis")
    frame = pd.read_csv(args.results / "benchmark.csv")
    if not frame["valid"].all():
        raise SystemExit("Invalid/error rows present; resolve before analysis")
    args.charts.mkdir(parents=True, exist_ok=True)
    best = frame.groupby("instance")["objective"].max()
    frame["best_observed"] = frame["instance"].map(best)
    frame["loss_to_best_observed"] = frame.best_observed - frame.objective
    frame["matches_best_observed"] = frame.loss_to_best_observed == 0
    summary = frame.groupby("method").agg(
        runs=("objective", "size"), mean_scheduled_pct=("scheduled_pct", "mean"),
        mean_objective=("objective", "mean"), mean_loss_to_best_observed=("loss_to_best_observed", "mean"),
        matches_best_observed=("matches_best_observed", "sum"),
        median_wall_seconds=("measured_wall_time", "median"),
        mean_wall_seconds=("measured_wall_time", "mean"), max_wall_seconds=("measured_wall_time", "max"))
    summary["optimal_certificates"] = frame.assign(is_optimal=frame.status.eq("OPTIMAL")).groupby("method").is_optimal.sum()
    summary = summary.reindex([m for m in ORDER if m in summary.index])
    summary.to_csv(args.results / "summary.csv")
    grouped = frame.groupby(["family", "method"]).agg(
        mean_scheduled_pct=("scheduled_pct", "mean"), mean_objective=("objective", "mean"),
        mean_loss_to_best_observed=("loss_to_best_observed", "mean"),
        runs=("objective", "size"))
    grouped.to_csv(args.results / "by_family.csv")
    frame.groupby(["method", "status"]).size().rename("count").to_csv(args.results / "status_counts.csv")
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titleweight": "bold", "savefig.dpi": 160})
    families = [f for f in ["planted", "mixed", "scarce", "overload"] if f in frame.family.unique()]
    fig, ax = plt.subplots(figsize=(7, 3.8), layout="constrained")
    methods = list(summary.index)
    x = np.arange(len(families))
    width = 0.82 / len(methods)
    for j, method in enumerate(methods):
        values = [grouped.loc[(f, method), "mean_scheduled_pct"] for f in families]
        ax.bar(x - .41 + width / 2 + j * width, values, width, label=LABELS[method], color=COLORS[method])
    ax.set_xticks(x, [{"planted": "Có lịch chứng nhận", "mixed": "Hỗn hợp", "scarce": "Khan hiếm GV", "overload": "Quá tải"}[f] for f in families])
    ax.set_ylim(0, 105)
    ax.set_ylabel("Tỷ lệ lớp–môn được xếp (%)")
    ax.set_title("Chất lượng nghiệm theo nhóm dữ liệu")
    ax.legend(ncols=6, loc="upper center", bbox_to_anchor=(.5, -.12), fontsize=8, frameon=False)
    ax.grid(axis="y", alpha=.18)
    fig.savefig(args.charts / "quality_by_family.png")
    fig.savefig(args.charts / "quality_by_family.pdf")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 3), layout="constrained")
    times = [frame.loc[frame.method.eq(m), "measured_wall_time"].clip(lower=1e-5).tolist() for m in methods]
    box = ax.boxplot(times, tick_labels=[LABELS[m] for m in methods], patch_artist=True, showfliers=False)
    for patch, method in zip(box["boxes"], methods):
        patch.set_facecolor(COLORS[method]); patch.set_alpha(.75)
    ax.set_yscale("log")
    ax.set_ylabel("Thời gian thực tế (giây, log)")
    ax.set_title("Thời gian bao gồm khởi tạo và dựng mô hình")
    ax.grid(axis="y", alpha=.18)
    fig.savefig(args.charts / "runtime.png")
    fig.savefig(args.charts / "runtime.pdf")
    plt.close(fig)
    greedy_scores = frame.loc[frame.method.eq("greedy")].set_index("instance").objective
    improvement = (best - greedy_scores).fillna(0)
    example = improvement.sort_values(ascending=False).index[0]
    fig, ax = plt.subplots(figsize=(7, 3), layout="constrained")
    duration = float(environment["time_limit"])
    example_rows = frame.loc[frame.instance.eq(example)]
    for method in methods:
        rows = example_rows.loc[example_rows.method.eq(method)]
        if rows.empty:
            continue
        row = rows.iloc[0]
        receipt = json.loads((args.results / row.result_json).read_text())
        trace = receipt.get("trace", [])
        if not trace:
            trace = [{"time": 0., "objective": 0}, {"time": row.measured_wall_time, "objective": int(row.objective)}]
        ts, ys = [v["time"] for v in trace], [v["objective"] for v in trace]
        ts.append(max(duration, ts[-1])); ys.append(int(row.objective))
        ax.step(ts, ys, where="post", color=COLORS[method], label=LABELS[method], linewidth=1.6)
    ax.set_xlabel("Thời gian (giây)")
    ax.set_ylabel("Lớp–môn đã xếp")
    ax.set_title(f"Nghiệm tốt nhất theo thời gian: {example}", fontsize=10)
    ax.legend(ncols=6, fontsize=8, frameon=False, loc="lower right")
    ax.grid(alpha=.18)
    fig.savefig(args.charts / "anytime.png")
    fig.savefig(args.charts / "anytime.pdf")
    plt.close(fig)
    stats = {"runs": len(frame), "instances": int(frame.instance.nunique()),
             "valid_runs": int(frame.valid.sum()), "nominal_budget_seconds": duration,
             "anytime_instance": example, "methods": summary.reset_index().to_dict(orient="records"),
             "note": "Best observed is the maximum recorded among tested methods, not a proven optimum.",
             "environment": environment}
    (args.results / "summary.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    chart_manifest = {
        "source_csv": str((args.results / "benchmark.csv").relative_to(ROOT)) if args.results.is_relative_to(ROOT) else str(args.results / "benchmark.csv"),
        "policy": environment["policy"],
        "nominal_budget_seconds": duration,
        "anytime_instance": example,
        "anytime_solver_seed": int(example_rows.iloc[0].solver_seed),
        "selection_rule": "Largest best-observed objective improvement over Greedy; this is an illustrative selected case, not an average.",
        "quality_aggregation": "Equal weight for each instance (one recorded solver seed per method in the main experiment).",
        "runtime_plot": "Measured end-to-end wall time on a logarithmic scale; boxplot hides outlier markers only.",
        "charts": ["quality_by_family.png", "runtime.png", "anytime.png"],
    }
    (args.charts / "manifest.json").write_text(json.dumps(chart_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(summary.to_string())
    print("Anytime instance:", example)


if __name__ == "__main__":
    main()

