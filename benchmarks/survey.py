#!/usr/bin/env python3
"""Survey of the old benchmarks (v1, v2, real) against the new suite.

Usage: python -m benchmarks.survey [--jobs 6] [--skip-greedy]

Writes results/suite_survey/:
  features.csv        one row per instance (old and new), instance-space features
  greedy.jsonl        neutral difficulty probe: Greedy, 5 s, session, per new instance
  survey.md           tables: composition, feature ranges, balance, coverage, ladders
  instance_space.png  class load vs teacher load, eligibility vs mean duration
The Greedy probe is the only solver used here: difficulty levels are checked
with a baseline that is not one of the proposed methods.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import itertools
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from timetable.core import load_instance  # noqa: E402

from benchmarks.factors import FACTORS, features  # noqa: E402

OUT = ROOT / "results/suite_survey"
SUITE = ROOT / "data/suite"
OLD = {"v1 (data/legacy/set1_synthetic)": ROOT / "data/legacy/set1_synthetic", "v2 (data/legacy/set2_structured)": ROOT / "data/legacy/set2_structured",
       "real (data/legacy/set3_xhstt)": ROOT / "data/legacy/set3_xhstt"}
FEATURES = ("class_load_mean", "teacher_load", "eligible_teachers_mean", "duration_mean", "class_load_cv", "L")
KNOWN = ("PLANTED_WITNESS", "EXACT_FLOW", "BOUND_MET", "CP_SAT_OPTIMAL")


def old_rows() -> list[dict]:
    rows = []
    for suite, folder in OLD.items():
        for meta in json.loads((folder / "manifest.json").read_text(encoding="utf-8")):
            if meta.get("family") == "edge":
                continue
            inst = load_instance(folder / meta["file"])
            ref = (meta.get("reference") or {}).get("session") or {}
            known = meta.get("known_optimum") is not None or ref.get("optimum") is not None
            rows.append({"suite": suite, "name": meta.get("name") or Path(meta["file"]).stem, "group": meta.get("family", "?"),
                         "known_optimum": known, "nominal_load": meta.get("load"), **features(inst)})
    return rows


def new_rows() -> list[dict]:
    rows = []
    for category_dir in sorted(p for p in SUITE.iterdir() if (p / "manifest.json").exists()):
        for meta in json.loads((category_dir / "manifest.json").read_text(encoding="utf-8")):
            ref = meta["reference"]["session"]
            rows.append({"suite": "new suite", "name": meta["name"], "group": meta["category"],
                         "subfamily": meta["subfamily"], "level": meta["level"], "split": meta["split"],
                         "uniform": meta["uniform"], "known_optimum": ref["status"] in KNOWN,
                         "ref_status": ref["status"], "reference": ref["optimum"] or ref["bound"],
                         "path": f"{category_dir.name}/{meta['file']}", "config": meta.get("config"),
                         **{k: v for k, v in meta["features"].items() if k != "duration_hist"}})
    return rows


def _greedy(job: dict) -> dict:
    from timetable.solvers import solve
    inst = load_instance(SUITE / job["path"])
    sol = solve(inst, "greedy", time_limit=5.0, policy="session")
    return {**job, "objective": sol.objective}


def greedy_probe(rows: list[dict], jobs: int) -> dict[str, int]:
    path = OUT / "greedy.jsonl"
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["name"]] = r["objective"]
    todo = [{"name": r["name"], "path": r["path"]} for r in rows
            if r["group"] != "A_sanity" and r["name"] not in done]
    with ProcessPoolExecutor(jobs) as pool, path.open("a", encoding="utf-8") as fh:
        for fut in as_completed([pool.submit(_greedy, j) for j in todo]):
            r = fut.result()
            done[r["name"]] = r["objective"]
            fh.write(json.dumps(r) + "\n")
            fh.flush()
    return done


def _range(values) -> str:
    values = [v for v in values if v is not None]
    return f"{min(values):.2f} – {max(values):.2f}" if values else "–"


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines + [""]


def coverage(rows: list[dict]) -> tuple[int, int]:
    """Occupied cells of a fixed grid over (class load, teacher load) and (eligibility, duration)."""
    a = {(min(7, int(r["class_load_mean"] / 0.2)), min(9, int(r["teacher_load"] / 0.25))) for r in rows}
    b = {(min(6, int(r["eligible_teachers_mean"])), min(5, int(r["duration_mean"]))) for r in rows}
    return len(a), len(b)


def pair_balance(rows: list[dict]) -> list[list]:
    """For each factor pair in D_mixed: min and max count over all level combinations."""
    configs = [r["config"] for r in rows if r["group"] == "D_mixed"]
    out = []
    for a, b in itertools.combinations(FACTORS, 2):
        counts = Counter((c[a], c[b]) for c in configs)
        combos = len(FACTORS[a]) * len(FACTORS[b])
        observed = [counts.get((x, y), 0) for x in FACTORS[a] for y in FACTORS[b]]
        out.append([f"{a} × {b}", combos, min(observed), max(observed)])
    return out


def chart(old: list[dict], new: list[dict]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    blue, orange = "#257de0", "#f47230"          # categorical slots 1 and 2 (validated)
    text, muted, grid = "#191919", "#666666", "#e6e6e6"
    new = [r for r in new if r["group"] != "A_sanity"]   # corner cases (d = 60) would squash the axes
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), dpi=150)
    panels = (("class_load_mean", "teacher_load", "Tải lớp ρ (tiết yêu cầu / 60)", "Tải giáo viên τ (cầu / năng lực)"),
              ("eligible_teachers_mean", "duration_mean", "Số GV đủ điều kiện trung bình mỗi môn",
               "Độ dài khối trung bình (tiết)"))
    for ax, (x, y, xl, yl) in zip(axes, panels):
        ax.scatter([r[x] for r in old], [r[y] for r in old], s=30, marker="^", color=orange,
                   edgecolor="white", linewidth=0.8, label=f"Bộ cũ v1 + v2 + real ({len(old)})", zorder=2)
        ax.scatter([r[x] for r in new], [r[y] for r in new], s=26, marker="o", color=blue,
                   edgecolor="white", linewidth=0.8, label=f"Bộ mới ({len(new)})", zorder=3)
        ax.set_xlabel(xl, color=text, fontsize=9)
        ax.set_ylabel(yl, color=text, fontsize=9)
        ax.grid(color=grid, linewidth=0.8, zorder=0)
        ax.tick_params(colors=muted, labelsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(grid)
    axes[1].set_xscale("log")
    axes[1].set_xticks([1, 2, 3, 5, 10, 20])
    axes[1].set_xticklabels(["1", "2", "3", "5", "10", "20"])
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper left", labelcolor=text)
    fig.suptitle("Bộ cũ: tải GV đi theo tải lớp (các vệt chéo). Bộ mới: hai tải là hai yếu tố độc lập",
                 color=text, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(OUT / "instance_space.png", facecolor="white")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--skip-greedy", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    old, new = old_rows(), new_rows()
    keys = sorted({k for r in old + new for k in r if k not in ("config",)})
    with (OUT / "features.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(old + new)

    md = ["# Khảo sát benchmark: bộ cũ và bộ mới", ""]
    md.append("## 1. Thành phần và dải đặc trưng")
    md.append("")
    groups = defaultdict(list)
    for r in old:
        groups[r["suite"]].append(r)
    for r in new:
        groups[f"mới: {r['group']}"].append(r)
    table = []
    for name, rs in groups.items():
        share = Counter(r["group"] for r in rs).most_common(1)[0]
        table.append([name, len(rs), f"{share[0]} {100 * share[1] / len(rs):.0f} %",
                      f"{100 * sum(r['known_optimum'] for r in rs) / len(rs):.0f} %",
                      _range(r["class_load_mean"] for r in rs), _range(r["teacher_load"] for r in rs),
                      _range(r["eligible_teachers_mean"] for r in rs), _range(r["duration_mean"] for r in rs),
                      _range(r["class_load_cv"] for r in rs), f"{min(r['L'] for r in rs)} – {max(r['L'] for r in rs)}"])
    md += _table(["Bộ", "n", "Họ lớn nhất", "Biết tối ưu", "Tải lớp ρ", "Tải GV τ", "GV/môn",
                  "Độ dài TB", "CV tải lớp", "L"], table)
    under = [r for r in old if r.get("nominal_load") and r["class_load_mean"] < 0.93 * r["nominal_load"]]
    md.append(f"Instance cũ thiếu tải so với danh nghĩa (> 7 %): {len(under)} "
              f"({', '.join(r['name'] for r in under) or 'không có'}).")
    md.append("")

    md.append("## 2. Độ phủ không gian đặc trưng (số ô lưới có ít nhất một instance)")
    md.append("")
    old_cov, new_cov = coverage(old), coverage(new)
    md += _table(["Lưới", "Bộ cũ", "Bộ mới"],
                 [["ρ (bước 0,2) × τ (bước 0,25)", old_cov[0], new_cov[0]],
                  ["GV/môn (bước 1) × độ dài TB (bước 1)", old_cov[1], new_cov[1]]])

    md.append("## 3. Cân bằng bộ D_mixed (mọi cặp yếu tố)")
    md.append("")
    md += _table(["Cặp yếu tố", "Số tổ hợp mức", "Ít nhất", "Nhiều nhất"], pair_balance(new))

    md.append("## 4. Bộ mới: số instance theo bậc và tách tập")
    md.append("")
    table = []
    for cat in sorted({r["group"] for r in new}):
        rs = [r for r in new if r["group"] == cat]
        levels = Counter(r["level"] for r in rs)
        splits = Counter(r["split"] for r in rs)
        table.append([cat, len(rs), " / ".join(str(levels.get(k, 0)) for k in (1, 2, 3, 4)),
                      ", ".join(f"{k} {v}" for k, v in sorted(splits.items())),
                      f"{100 * sum(r['known_optimum'] for r in rs) / len(rs):.0f} %"])
    md += _table(["Bộ", "n", "Bậc 1/2/3/4", "Tách tập", "Biết tối ưu"], table)

    if not args.skip_greedy:
        greedy = greedy_probe(new, args.jobs)
        md.append("## 5. Kiểm tra bậc khó bằng baseline trung lập (Greedy, 5 s)")
        md.append("")
        md.append("Gap Greedy = (tham chiếu − K_greedy) / tham chiếu; tham chiếu = tối ưu nếu biết, "
                  "nếu không thì cận trên. Trung bình theo bậc.")
        md.append("")
        table = []
        for cat in sorted({r["group"] for r in new} - {"A_sanity"}):
            cells = []
            for level in (1, 2, 3, 4):
                gaps = [100 * (r["reference"] - greedy[r["name"]]) / r["reference"]
                        for r in new if r["group"] == cat and r["level"] == level and r["reference"]]
                cells.append(f"{statistics.mean(gaps):.2f}" if gaps else "–")
            table.append([cat, *cells])
        md += _table(["Bộ", "Bậc 1", "Bậc 2", "Bậc 3", "Bậc 4"], table)
        md.append("Bộ C theo từng thang (gap Greedy TB, %, theo thứ tự giá trị của thang):")
        md.append("")
        table = []
        ladder_rows = [r for r in new if r["group"] == "C_structure"]
        for factor, values in FACTORS.items():
            cells = []
            for value in values:
                gaps = [100 * (r["reference"] - greedy[r["name"]]) / r["reference"]
                        for r in ladder_rows if r["config"][factor] == value
                        and (r["subfamily"] == f"ladder_{factor}" or r["subfamily"] == "ladder_base")]
                cells.append(f"{value}: {statistics.mean(gaps):.2f}" if gaps else f"{value}: –")
            table.append([factor, " · ".join(cells)])
        md += _table(["Thang", "Giá trị: gap"], table)

    (OUT / "survey.md").write_text("\n".join(md), encoding="utf-8")
    chart(old, new)
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
