#!/usr/bin/env python3
"""Analyse results/legacy/set2: quality vs proven reference, statistics, anytime, charts.

Writes results/legacy/set2/summary.md, results/legacy/set2/summary.json, results/legacy/set2/*.csv and
results/legacy/set2/charts/*.png. Statistics are implemented here (no SciPy needed):
  * Friedman test over instance-level mean gaps (chi-square approximation)
  * pairwise Wilcoxon signed-rank vs the reference method, Holm correction
  * per-instance Wilcoxon over seeds for HYB vs ILS (exact null distribution)
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/legacy/set2"
LABEL = {
    "greedy": "Greedy",
    "cp_sat": "CP-SAT",
    "mip": "MILP",
    "ils": "ILS",
    "sa": "SA",
    "lns": "CP-LNS",
    "tabu_gls": "Tabu-GLS",
    "memetic": "Memetic",
    "hybrid": "HYB v2",
}


def load(group: str) -> list[dict]:
    path = OUT / group / "runs.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ------------------------------------------------------------------ statistics

def _chi2_sf(x: float, k: int) -> float:
    """Survival function of chi-square with k dof (regularized upper gamma)."""
    a, x2 = k / 2.0, x / 2.0
    if x <= 0:
        return 1.0
    if x2 < a + 1:  # series for lower gamma
        term = total = 1.0 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x2 / n
            total += term
            if term < total * 1e-14:
                break
        return max(0.0, 1.0 - total * math.exp(-x2 + a * math.log(x2) - math.lgamma(a)))
    b, c, d = x2 + 1 - a, 1e300, 1.0 / (x2 + 1 - a)  # continued fraction
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-14:
            break
    return math.exp(-x2 + a * math.log(x2) - math.lgamma(a)) * h


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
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


def wilcoxon(x: list[float], y: list[float]) -> tuple[float, int]:
    """Two-sided Wilcoxon signed-rank p-value (zeros dropped). Exact for n<=25."""
    d = [a - b for a, b in zip(x, y) if a != b]
    n = len(d)
    if n == 0:
        return 1.0, 0
    r = _ranks([abs(v) for v in d])
    w_plus = sum(rk for rk, v in zip(r, d) if v > 0)
    if n <= 25:
        scaled = [int(round(2 * rk)) for rk in r]          # handle half ranks exactly
        total = sum(scaled)
        dist = [0] * (total + 1)
        dist[0] = 1
        for s in scaled:
            for v in range(total, s - 1, -1):
                dist[v] += dist[v - s]
        count = 2 ** n
        w = int(round(2 * w_plus))
        lo = sum(dist[: min(w, total - w) + 1])
        return min(1.0, 2 * lo / count), n
    mean = n * (n + 1) / 4
    ties = defaultdict(int)
    for rk in r:
        ties[rk] += 1
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(t ** 3 - t for t in ties.values()) / 48
    z = (w_plus - mean) / math.sqrt(var)
    return math.erfc(abs(z) / math.sqrt(2)), n


def friedman(table: list[list[float]]) -> tuple[float, float, list[float]]:
    """table[instance][method] (lower is better). Returns chi2, p, mean ranks."""
    n, k = len(table), len(table[0])
    sums = [0.0] * k
    ties = 0
    for row in table:
        for j, rk in enumerate(_ranks(row)):
            sums[j] += rk
        ties += sum(count ** 3 - count for count in Counter(row).values())
    correction = 1.0 - ties / (n * (k ** 3 - k)) if k > 1 else 0.0
    chi2 = 12 / (n * k * (k + 1)) * sum(s * s for s in sums) - 3 * n * (k + 1)
    chi2 = max(0.0, chi2 / correction) if correction > 0.0 else 0.0
    return chi2, _chi2_sf(chi2, k - 1), [s / n for s in sums]


def holm(pvalues: dict) -> dict:
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m, running, out = len(items), 0.0, {}
    for i, (name, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[name] = running
    return out


# ------------------------------------------------------------------ analysis

def reference(r: dict) -> int | None:
    return r.get("ref_optimum") if r.get("ref_optimum") is not None else r.get("ref_bound")


def gap(r: dict) -> float:
    ref = reference(r)
    return 0.0 if not ref else 100.0 * (ref - r["objective"]) / ref


def main() -> int:
    global OUT
    ap = argparse.ArgumentParser(description="Summarise one benchmark results folder")
    ap.add_argument("--results", default="results/legacy/set2", help="results folder relative to the project")
    ap.add_argument("--title", default="benchmark v2")
    args = ap.parse_args()
    OUT = ROOT / args.results
    lines = [f"# Kết quả {args.title}", ""]
    summary = {}
    edge = load("edge")
    main_runs = load("main")
    all_runs = edge + main_runs + load("policy") + load("long")
    invalid = [r for r in all_runs if not r.get("valid")]
    lines += [f"- Tổng số lượt chạy: **{len(all_runs)}**; lượt không hợp lệ hoặc lỗi: **{len(invalid)}**.", ""]
    summary["runs"] = len(all_runs)
    summary["invalid"] = len(invalid)
    unversioned = sum(not r.get("code_sha256") for r in all_runs)
    if unversioned:
        lines += [f"- **Kết quả sơ bộ.** {unversioned}/{len(all_runs)} lượt thiếu hash mã solver trong log.", ""]
    for r in invalid[:10]:
        lines.append(f"  - {r['instance']} {r['method']} {r['policy']}: {r['status']} {r.get('errors')}")

    # ---------------- edge: correctness
    if edge:
        wrong = [r for r in edge if r.get("valid") and r.get("ref_optimum") is not None
                 and r["objective"] > r["ref_optimum"]]
        hit = sum(1 for r in edge if r.get("valid") and r["objective"] == reference(r))
        edge_methods = len({r["method"] for r in edge})
        edge_insts = len({r["instance"] for r in edge})
        lines += ["## 1. Edge cases (đúng/sai)", "",
                  f"{len(edge)} lượt ({edge_insts} bộ × 3 policy × {edge_methods} phương pháp, 1 s). Đạt đúng giá trị tham chiếu: "
                  f"{hit}/{len(edge)}; vượt tối ưu (lỗi nghiêm trọng): {len(wrong)}.", ""]
        miss = defaultdict(list)
        for r in edge:
            if r.get("valid") and r["objective"] != reference(r):
                miss[r["method"]].append(f"{r['instance']}/{r['policy']} {r['objective']}≠{reference(r)}")
        for m, items in sorted(miss.items()):
            lines.append(f"- {LABEL[m]} chưa đạt: " + "; ".join(items[:6]))
        lines.append("")

    # ---------------- main
    if main_runs:
        valid = [r for r in main_runs if r.get("valid")]
        methods = [m for m in LABEL if any(r["method"] == m for r in valid)]
        by = defaultdict(list)
        for r in valid:
            by[r["instance"], r["method"]].append(r)
        insts = sorted({r["instance"] for r in valid})
        fam = {r["instance"]: r["family"] for r in valid}
        known = {r["instance"]: r["ref_optimum"] is not None for r in valid}

        def inst_mean(i, m, f=gap):
            rs = by.get((i, m), [])
            return st.mean(f(r) for r in rs) if rs else None

        seeds_by_method = {m: sorted({r["seed"] for r in valid if r["method"] == m}) for m in methods}
        seed_counts = ", ".join(f"{LABEL[m]} {len(seeds)}" for m, seeds in seeds_by_method.items())
        summary["seeds_by_method"] = seeds_by_method
        lines += ["## 2. Main (policy session, 5 s/lượt, 1 luồng/solver)", "",
                  f"{len(insts)} instance. Số seed quan sát theo phương pháp gồm {seed_counts}. "
                  "Gap = (tham chiếu − K)/tham chiếu, tham chiếu = tối ưu đã chứng minh nếu có, "
                  "nếu không = cận trên đã chứng minh (nên gap là cận trên của gap thật).", "",
                  "| Phương pháp | Gap TB (%) | Gap TB bộ biết tối ưu (%) | Gap TB bộ chưa biết (%) | Số bộ đạt tối ưu/cận (theo trung bình seed) | Thời gian TB (s) |",
                  "|---|---:|---:|---:|---:|---:|"]
        method_rows = {}
        for m in methods:
            g_all = [inst_mean(i, m) for i in insts if inst_mean(i, m) is not None]
            g_known = [inst_mean(i, m) for i in insts if known[i] and inst_mean(i, m) is not None]
            g_unk = [inst_mean(i, m) for i in insts if not known[i] and inst_mean(i, m) is not None]
            hits = sum(1 for i in insts if by.get((i, m)) and
                       all(r["objective"] >= reference(r) for r in by[i, m]))
            wall = st.mean(r["wall"] for r in valid if r["method"] == m)
            method_rows[m] = dict(gap=st.mean(g_all), gap_known=st.mean(g_known) if g_known else None,
                                  gap_unknown=st.mean(g_unk) if g_unk else None, hits=hits, wall=wall)
            shown = [f"{st.mean(v):.3f}" if v else "–" for v in (g_all, g_known, g_unk)]
            lines.append(f"| {LABEL[m]} | " + " | ".join(shown) + f" | {hits}/{len(insts)} | {wall:.2f} |")
        summary["main"] = method_rows
        lines.append("")

        # Separate breakdown for exact solver model-limit skips and build timeouts.
        exact_methods = [m for m in ("mip", "cp_sat") if m in methods]
        if exact_methods:
            exact_status = {}
            lines += ["### Trạng thái mô hình chính xác (tách riêng SKIPPED_MODEL_LIMIT / BUILD_TIMEOUT)", "",
                      "| Phương pháp | Tổng lượt | OPTIMAL | FEASIBLE | UNKNOWN / NOT_SOLVED | BUILD_TIMEOUT | SKIPPED_MODEL_LIMIT |",
                      "|---|---:|---:|---:|---:|---:|---:|"]
            for m in exact_methods:
                m_runs = [r for r in valid if r["method"] == m]
                counts = defaultdict(int)
                for r in m_runs:
                    counts[r.get("status", "UNKNOWN")] += 1
                unk_or_ns = counts["UNKNOWN"] + counts["NOT_SOLVED"]
                exact_status[m] = {
                    "total": len(m_runs),
                    "OPTIMAL": counts["OPTIMAL"],
                    "FEASIBLE": counts["FEASIBLE"],
                    "UNKNOWN_OR_NOT_SOLVED": unk_or_ns,
                    "BUILD_TIMEOUT": counts["BUILD_TIMEOUT"],
                    "SKIPPED_MODEL_LIMIT": counts["SKIPPED_MODEL_LIMIT"],
                }
                lines.append(
                    f"| {LABEL[m]} | {len(m_runs)} | {counts['OPTIMAL']} | {counts['FEASIBLE']} | "
                    f"{unk_or_ns} | {counts['BUILD_TIMEOUT']} | {counts['SKIPPED_MODEL_LIMIT']} |"
                )
            summary["exact_status_breakdown"] = exact_status
            lines += ["", "Lưu ý: các lượt `SKIPPED_MODEL_LIMIT` và `BUILD_TIMEOUT` của MILP/CP-SAT chỉ trả về "
                      "nghiệm khởi tạo Greedy (không phải kết quả giải chính xác), cần đọc tách riêng với lượt đã giải.", ""]

        # by family
        families = sorted({fam[i] for i in insts})
        lines += ["### Gap trung bình theo họ dữ liệu (%)", "",
                  "| Họ | n | " + " | ".join(LABEL[m] for m in methods) + " |",
                  "|---|---:|" + "---:|" * len(methods)]
        for f in families:
            group = [i for i in insts if fam[i] == f]
            cells = []
            for m in methods:
                vals = [inst_mean(i, m) for i in group if inst_mean(i, m) is not None]
                cells.append(f"{st.mean(vals):.2f}" if vals else "–")
            lines.append(f"| {f} | {len(group)} | " + " | ".join(cells) + " |")
        lines.append("")

        # structure x load for sweep
        sweep = [i for i in insts if fam[i] == "sweep"]
        if sweep:
            meta = {r["instance"]: (r["structure"], r["size"], r["load"]) for r in valid}
            lines += ["### Họ sweep: gap TB (%) theo cấu trúc và hệ số tải", "",
                      "| Cấu trúc | " + " | ".join(LABEL[m] for m in methods) + " |",
                      "|---|" + "---:|" * len(methods)]
            for s in sorted({meta[i][0] for i in sweep}):
                group = [i for i in sweep if meta[i][0] == s]
                cells = []
                for m in methods:
                    vals = [inst_mean(i, m) for i in group if inst_mean(i, m) is not None]
                    cells.append(f"{st.mean(vals):.2f}" if vals else "–")
                lines.append(f"| {s} | " + " | ".join(cells) + " |")
            lines += ["", "| Hệ số tải ρ | " + " | ".join(LABEL[m] for m in methods) + " |",
                      "|---|" + "---:|" * len(methods)]
            for ld in sorted({meta[i][2] for i in sweep}):
                group = [i for i in sweep if meta[i][2] == ld]
                cells = []
                for m in methods:
                    vals = [inst_mean(i, m) for i in group if inst_mean(i, m) is not None]
                    cells.append(f"{st.mean(vals):.2f}" if vals else "–")
                lines.append(f"| {ld} | " + " | ".join(cells) + " |")
            lines.append("")

        # statistics
        complete = [i for i in insts if all(inst_mean(i, m) is not None for m in methods)]
        table = [[inst_mean(i, m) for m in methods] for i in complete]
        chi2, p, ranks = friedman(table)
        best = methods[min(range(len(methods)), key=lambda j: ranks[j])]
        lines += ["### Kiểm định thống kê (trên gap trung bình mỗi instance)", "",
                  f"Friedman: χ² = {chi2:.1f}, df = {len(methods) - 1}, p = {p:.2e} (n = {len(complete)} instance).", ""]
        if len(complete) <= 10:
            lines += ["P-value Friedman dùng xấp xỉ χ² trên mẫu nhỏ và mang tính thăm dò.", ""]
        lines += ["| Phương pháp | Hạng TB (thấp = tốt) |", "|---|---:|"]
        for m, rk in sorted(zip(methods, ranks), key=lambda t: t[1]):
            lines.append(f"| {LABEL[m]} | {rk:.2f} |")
        raw = {}
        wtl = {}
        for m in methods:
            if m == best:
                continue
            x = [inst_mean(i, best) for i in complete]
            y = [inst_mean(i, m) for i in complete]
            raw[m], _ = wilcoxon(x, y)
            wtl[m] = (sum(a < b - 1e-9 for a, b in zip(x, y)), sum(abs(a - b) <= 1e-9 for a, b in zip(x, y)),
                      sum(a > b + 1e-9 for a, b in zip(x, y)))
        adj = holm(raw)
        lines += ["", f"Wilcoxon signed-rank cặp đôi so với phương pháp hạng tốt nhất (**{LABEL[best]}**), hiệu chỉnh Holm:", "",
                  f"| So với | {LABEL[best]} thắng/hòa/thua | p (Holm) |", "|---|---|---:|"]
        for m in sorted(adj, key=lambda k: adj[k]):
            w, t, l = wtl[m]
            lines.append(f"| {LABEL[m]} | {w}/{t}/{l} | {adj[m]:.2e} |")
        summary["friedman"] = {"chi2": chi2, "p": p, "ranks": dict(zip(methods, ranks)), "best": best,
                               "wilcoxon_holm": adj, "win_tie_loss": wtl}
        lines.append("")

        # HYB vs ILS per instance (seed level)
        if "hybrid" in methods and "ils" in methods:
            better = worse = same = 0
            for i in insts:
                h = {r["seed"]: r["objective"] for r in by.get((i, "hybrid"), [])}
                s = {r["seed"]: r["objective"] for r in by.get((i, "ils"), [])}
                shared_seeds = sorted(h.keys() & s.keys())
                if len(shared_seeds) < 5:
                    continue
                hyb_scores = [h[seed] for seed in shared_seeds]
                ils_scores = [s[seed] for seed in shared_seeds]
                p_i, _ = wilcoxon(hyb_scores, ils_scores)
                if p_i < 0.05:
                    if st.mean(hyb_scores) > st.mean(ils_scores):
                        better += 1
                    else:
                        worse += 1
                else:
                    same += 1
            tested = better + worse + same
            lines += [f"Wilcoxon theo từng instance cần tối thiểu 5 seed ghép cặp. Đã kiểm định {tested}/{len(insts)} instance.", ""]
            if tested:
                lines += [f"Với α = 0,05, HYB hơn ILS ở {better} instance, kém hơn ở {worse} và "
                          f"chưa thấy khác biệt có ý nghĩa ở {same}.", ""]
            summary["hyb_vs_ils_instances"] = {"better": better, "worse": worse, "same": same, "tested": tested}

        # anytime
        lines += ["### Anytime: gap TB (%) theo thời gian (lấy từ trace của lượt 5 s)", "",
                  "| Phương pháp | 0,5 s | 1 s | 2 s | 5 s |", "|---|---:|---:|---:|---:|"]
        anytime = {}
        for m in methods:
            row = []
            for c in ("0.5", "1.0", "2.0", "5.0"):
                vals = []
                for i in complete:
                    rs = by[i, m]
                    ref = reference(rs[0])
                    if ref:
                        vals.append(st.mean(100 * (ref - r["anytime"].get(c, r["objective"])) / ref for r in rs))
                row.append(st.mean(vals))
            anytime[m] = row
            lines.append(f"| {LABEL[m]} | " + " | ".join(f"{v:.2f}" for v in row) + " |")
        summary["anytime"] = anytime
        lines += ["", "Lưu ý: ILS/SA/Tabu-GLS/Memetic/HYB v2 tự chia pha khởi tạo/làm nguội theo ngân sách, "
                  "nên giá trị ở 0,5–2 s lấy từ trace của lượt 5 s chỉ xấp xỉ lượt chạy ngân sách ngắn hơn. "
                  "CP-SAT, MILP và CP-LNS đã nối trace khởi tạo Greedy; phần dựng mô hình đi ngang cho đến khi "
                  "backend tìm nghiệm tốt hơn (MILP qua MPSolver chỉ ghi mốc cuối sau khởi tạo).", ""]

        # csv
        with (OUT / "main_by_instance.csv").open("w", encoding="utf-8") as fh:
            fh.write("instance,family,reference,known_optimum," + ",".join(f"{m}_mean_K,{m}_gap" for m in methods) + "\n")
            for i in insts:
                ref = reference(by[i, methods[0]][0])
                cells = []
                for m in methods:
                    rs = by.get((i, m), [])
                    cells += [f"{st.mean(r['objective'] for r in rs):.2f}" if rs else "",
                              f"{inst_mean(i, m):.3f}" if rs else ""]
                fh.write(f"{i},{fam[i]},{ref},{known[i]}," + ",".join(cells) + "\n")

        # charts
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            charts = OUT / "charts"
            charts.mkdir(exist_ok=True)
            fig, ax = plt.subplots(figsize=(7, 4))
            xs = [0.5, 1, 2, 5]
            for m in methods:
                ax.plot(xs, anytime[m], marker="o", label=LABEL[m])
            ax.set_xscale("log")
            ax.set_xticks(xs, ["0.5", "1", "2", "5"])
            ax.set_xlabel("thời gian (s)")
            ax.set_ylabel("gap TB tới tham chiếu (%)")
            ax.set_title(f"Anytime trên {args.title} (main)")
            ax.grid(alpha=.3)
            ax.legend(fontsize=8)
            fig.tight_layout()
            fig.savefig(charts / "anytime_v2.png", dpi=150)
            plt.close(fig)
            fig, ax = plt.subplots(figsize=(8, 4))
            width = 0.8 / len(methods)
            for j, m in enumerate(methods):
                vals = []
                for f in families:
                    group = [inst_mean(i, m) for i in insts if fam[i] == f and inst_mean(i, m) is not None]
                    vals.append(st.mean(group) if group else 0)
                ax.bar([k + j * width for k in range(len(families))], vals, width, label=LABEL[m])
            ax.set_xticks([k + 0.4 - width / 2 for k in range(len(families))], families, rotation=20)
            ax.set_ylabel("gap TB (%)")
            ax.set_title("Gap theo họ dữ liệu (5 s)")
            ax.legend(fontsize=7)
            fig.tight_layout()
            fig.savefig(charts / "gap_by_family_v2.png", dpi=150)
            plt.close(fig)
        except Exception as exc:
            lines.append(f"(Không vẽ được biểu đồ: {exc})")

    # ---------------- long
    long_runs = [r for r in load("long") if r.get("valid")]
    if long_runs:
        by = defaultdict(list)
        for r in long_runs:
            by[r["instance"], r["method"]].append(r)
        insts = sorted({r["instance"] for r in long_runs})
        long_methods = [m for m in LABEL if any(r["method"] == m for r in long_runs)]
        header_cols = [f"{LABEL[m]} TB (min–max)" for m in long_methods]
        has_hyb_ils = "hybrid" in long_methods and "ils" in long_methods
        extra_h = ["p Wilcoxon HYB vs ILS"] if has_hyb_ils else []
        lines += ["## 3. Long (30 s, nhiều seed) trên các instance khó nhất", "",
                  "| Instance | Tham chiếu | " + " | ".join(header_cols + extra_h) + " |",
                  "|---|---:|" + "---:|" * (len(header_cols) + len(extra_h))]
        for i in insts:
            first_run = next(r for m in long_methods for r in by.get((i, m), []))
            ref = reference(first_run)

            def cell(m):
                ks = [r["objective"] for r in by.get((i, m), [])]
                return f"{st.mean(ks):.1f} ({min(ks)}–{max(ks)})" if ks else "–"

            cells = [cell(m) for m in long_methods]
            if has_hyb_ils and by.get((i, "hybrid")) and by.get((i, "ils")):
                hyb = [r["objective"] for r in sorted(by[i, "hybrid"], key=lambda r: r["seed"])]
                ils = [r["objective"] for r in sorted(by[i, "ils"], key=lambda r: r["seed"])]
                pv, _ = wilcoxon(hyb, ils)
                cells.append(f"{pv:.3f}")
            elif has_hyb_ils:
                cells.append("–")
            lines.append(f"| {i} | {ref} | " + " | ".join(cells) + " |")
        lines.append("")

    # ---------------- policy
    pol = [r for r in load("policy") if r.get("valid")]
    if pol:
        pol_methods = [m for m in LABEL if any(r["method"] == m for r in pol)]
        lines += ["## 4. Policy day / week (5 s)", "", "| Policy | Phương pháp | K TB tổng | Gap TB (%) |",
                  "|---|---|---:|---:|"]
        for policy in ("day", "week"):
            for m in pol_methods:
                rs = [r for r in pol if r["policy"] == policy and r["method"] == m]
                if rs:
                    per = defaultdict(list)
                    for r in rs:
                        per[r["instance"]].append(r)
                    k = sum(st.mean(x["objective"] for x in v) for v in per.values())
                    gp = st.mean(st.mean(gap(x) for x in v) for v in per.values())
                    lines.append(f"| {policy} | {LABEL[m]} | {k:.1f} | {gp:.2f} |")
        lines += ["", "Với policy day/week, tham chiếu của instance lớn chỉ là cận sức chứa (lỏng), nên gap ở đây "
                  "là cận trên thô.", ""]

    (OUT / "summary.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles default to cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
