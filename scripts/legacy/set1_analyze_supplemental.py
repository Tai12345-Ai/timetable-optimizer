#!/usr/bin/env python3
"""Analyze completed real repeat, warm/cold and maximal-size benchmark runs.

The planned experiment consists of main=360, repeats=72, cold_start=24 and
stress=6 runs. No summary is written while an environment receipt is pending,
rows are missing/invalid, or experiments disagree on code/data/configuration.
This script never runs a solver and never fills absent results with estimates.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_RUNS = {"main": 360, "repeats": 72, "cold_start": 24, "stress": 6}
METHODS = ("greedy", "cp_sat", "ils", "sa", "lns", "mip")
STOCHASTIC = ("ils", "sa", "lns")
EXACT = ("cp_sat", "mip")
SIZES = ("small", "medium", "large")
FAMILIES = ("planted", "mixed", "scarce", "overload")
LABELS = {"greedy": "Greedy", "cp_sat": "CP-SAT", "ils": "ILS", "sa": "SA", "lns": "CP-LNS", "mip": "MILP"}


class AnalysisError(Exception):
    """A required input is incomplete, inconsistent or invalid."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: str | float | int, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AnalysisError(f"Invalid numeric {label}: {value!r}") from exc
    if not math.isfinite(number):
        raise AnalysisError(f"Non-finite {label}: {value!r}")
    return number


def _integer(value: str | float | int, label: str) -> int:
    number = _finite(value, label)
    if not number.is_integer():
        raise AnalysisError(f"Expected integer {label}: {value!r}")
    return int(number)


def _load_group(directory: Path, name: str) -> dict:
    env_path = directory / "environment.json"
    csv_path = directory / "benchmark.csv"
    if not env_path.exists():
        raise AnalysisError(f"Pending group {name}: {env_path} is missing")
    environment = json.loads(env_path.read_text(encoding="utf-8"))
    if not environment.get("finished_utc"):
        raise AnalysisError(f"Pending group {name}: environment.json has no finished_utc")
    if not csv_path.exists():
        raise AnalysisError(f"Pending group {name}: benchmark.csv is missing")
    with csv_path.open(newline="", encoding="utf-8") as stream:
        raw_rows = list(csv.DictReader(stream))
    if len(raw_rows) != EXPECTED_RUNS[name]:
        raise AnalysisError(f"{name}: expected {EXPECTED_RUNS[name]} rows, found {len(raw_rows)}")
    if environment.get("n_runs") != len(raw_rows):
        raise AnalysisError(f"{name}: environment n_runs disagrees with CSV")
    if environment.get("failures") != 0:
        raise AnalysisError(f"{name}: environment reports validation/runtime failures")
    rows = []
    seen = set()
    for raw in raw_rows:
        run_label = f"{name}/{raw.get('instance')}/{raw.get('method')}/seed{raw.get('solver_seed')}"
        if raw.get("valid", "").strip().lower() not in {"true", "1"}:
            raise AnalysisError(f"{run_label}: row did not pass the independent validator")
        row = dict(raw)
        for column in ("T", "N", "M", "L", "objective", "solver_seed", "workers"):
            row[column] = _integer(raw.get(column), f"{run_label}:{column}")
        row["instance_seed"] = None if not raw.get("instance_seed") else _integer(raw["instance_seed"], "instance_seed")
        for column in ("time_budget", "wall_time", "measured_wall_time"):
            row[column] = _finite(raw.get(column), f"{run_label}:{column}")
        for column in ("bound", "known_optimum"):
            row[column] = None if raw.get(column) in (None, "") else _finite(raw[column], f"{run_label}:{column}")
        row["valid"] = True
        if row["method"] not in METHODS or not row["status"]:
            raise AnalysisError(f"{run_label}: missing/unknown method or status")
        if not 0 <= row["objective"] <= row["L"]:
            raise AnalysisError(f"{run_label}: objective outside 0..L")
        if min(row["time_budget"], row["wall_time"], row["measured_wall_time"]) < 0:
            raise AnalysisError(f"{run_label}: negative time")
        if row["bound"] is not None and row["bound"] < row["objective"]:
            raise AnalysisError(f"{run_label}: upper bound below incumbent")
        if row["known_optimum"] is not None and row["known_optimum"] < row["objective"]:
            raise AnalysisError(f"{run_label}: incumbent exceeds certified optimum")
        if row["status"] == "OPTIMAL" and row["bound"] != row["objective"]:
            raise AnalysisError(f"{run_label}: OPTIMAL without a matching global bound")
        key = row["instance"], row["method"], row["solver_seed"]
        if key in seen:
            raise AnalysisError(f"{run_label}: duplicate run key")
        seen.add(key)
        receipt_path = (directory / raw["result_json"]).resolve()
        if not receipt_path.is_relative_to(directory.resolve()) or not receipt_path.exists():
            raise AnalysisError(f"{run_label}: missing or invalid result receipt")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("validation_errors") != []:
            raise AnalysisError(f"{run_label}: JSON receipt contains validation errors")
        if receipt.get("objective") != row["objective"] or receipt.get("status") != row["status"]:
            raise AnalysisError(f"{run_label}: CSV and JSON objective/status differ")
        if receipt.get("code_sha256") != environment.get("code_sha256"):
            raise AnalysisError(f"{run_label}: receipt code hash differs from environment")
        input_hash = receipt.get("input_sha256")
        if not isinstance(input_hash, str) or len(input_hash) != 64:
            raise AnalysisError(f"{run_label}: input SHA-256 is missing")
        row["input_sha256"] = input_hash
        row["info"] = receipt.get("info", {})
        rows.append(row)
    return {
        "directory": str(directory), "environment": environment, "rows": rows,
        "environment_sha256": _sha256(env_path), "csv_sha256": _sha256(csv_path),
    }


def _check_experiment(groups: dict[str, dict]) -> None:
    baseline = groups["main"]["environment"]
    budget = _finite(baseline.get("time_limit"), "main time_limit")
    if budget <= 0:
        raise AnalysisError("Main experiment must use a positive time limit")
    if not baseline.get("code_sha256"):
        raise AnalysisError("Main experiment has no source-code hash")
    hashes_by_instance = {}
    instance_counts = {"main": 60, "repeats": 6, "cold_start": 12, "stress": 1}
    for name, group in groups.items():
        environment = group["environment"]
        if len({row["instance"] for row in group["rows"]}) != instance_counts[name]:
            raise AnalysisError(f"{name}: instance coverage differs from the planned design")
        for field in ("code_sha256", "policy", "python", "cpu_model", "machine"):
            if environment.get(field) != baseline.get(field):
                raise AnalysisError(f"{name}: {field} differs from the main experiment")
        if environment.get("versions", {}).get("ortools") != baseline.get("versions", {}).get("ortools"):
            raise AnalysisError(f"{name}: OR-Tools version differs from the main experiment")
        if environment.get("time_limit") != budget:
            raise AnalysisError(f"{name}: time limit differs from the main experiment ({budget:g}s)")
        if environment.get("workers_per_solver") != 1 or environment.get("parallel_runs") != 1:
            raise AnalysisError(f"{name}: this analysis expects sequential runs with one worker")
        if environment.get("gpu_used") is not False:
            raise AnalysisError(f"{name}: CPU-only setting was not recorded")
        expected_warm = name != "cold_start"
        if environment.get("warm_start_exact") is not expected_warm:
            raise AnalysisError(f"{name}: incorrect warm/cold-start setting")
        for row in group["rows"]:
            if row["policy"] != baseline["policy"] or row["time_budget"] != budget or row["workers"] != 1:
                raise AnalysisError(f"{name}/{row['instance']}: per-row configuration differs")
            previous_hash = hashes_by_instance.setdefault(row["instance"], row["input_sha256"])
            if previous_hash != row["input_sha256"]:
                raise AnalysisError(f"Input changed between experiments: {row['instance']}")
    main_design = {(r["family"], r["size"], r["instance_seed"], r["method"], r["solver_seed"])
                   for r in groups["main"]["rows"]}
    expected_main = {(family, size, seed, method, 0) for family in FAMILIES
                     for size in SIZES for seed in range(5) for method in METHODS}
    if main_design != expected_main:
        raise AnalysisError("Main design is incomplete: expected 4 families x 3 sizes x 5 instance seeds x 6 methods")


def _stats(values: list[int | float]) -> dict:
    return {"n": len(values), "mean": statistics.mean(values),
            "sample_std": statistics.stdev(values) if len(values) > 1 else 0.0,
            "min": min(values), "max": max(values)}


def _repeat_summary(groups: dict[str, dict]) -> list[dict]:
    reference = {(r["instance"], r["method"], r["solver_seed"]): r for r in groups["main"]["rows"]}
    repeated = defaultdict(list)
    for row in groups["repeats"]["rows"]:
        if (row["family"] not in ("mixed", "scarce") or row["size"] not in SIZES
                or row["instance_seed"] != 0 or row["method"] not in STOCHASTIC
                or row["solver_seed"] not in (1, 2, 3, 4)):
            raise AnalysisError("Repeat group contains a run outside the planned 6-instance, 3-method design")
        repeated[row["instance"], row["method"]].append(row)
    if len(repeated) != 18:
        raise AnalysisError("Repeat group must contain exactly 18 instance/method combinations")
    repeat_design = {(r["family"], r["size"], r["method"], r["solver_seed"])
                     for r in groups["repeats"]["rows"]}
    expected_repeat = {(family, size, method, seed) for family in ("mixed", "scarce")
                       for size in SIZES for method in STOCHASTIC for seed in (1, 2, 3, 4)}
    if repeat_design != expected_repeat:
        raise AnalysisError("Repeat family/size/seed coverage is incomplete")
    summaries = []
    for (instance, method), records in sorted(repeated.items()):
        if sorted(r["solver_seed"] for r in records) != [1, 2, 3, 4]:
            raise AnalysisError(f"{instance}/{method}: missing repeat seeds 1..4")
        seed_zero = reference.get((instance, method, 0))
        if seed_zero is None:
            raise AnalysisError(f"{instance}/{method}: main seed 0 is missing")
        records = [seed_zero, *sorted(records, key=lambda r: r["solver_seed"])]
        summaries.append({
            "instance": instance, "family": seed_zero["family"], "size": seed_zero["size"],
            "instance_seed": 0, "method": method, "L": seed_zero["L"],
            "solver_seeds": [0, 1, 2, 3, 4],
            "objective": _stats([r["objective"] for r in records]),
            "measured_wall_seconds": _stats([r["measured_wall_time"] for r in records]),
            "status_counts": dict(Counter(r["status"] for r in records)),
            "seed_results": [{"seed": r["solver_seed"], "objective": r["objective"],
                              "status": r["status"], "measured_wall_seconds": r["measured_wall_time"],
                              "source_group": "main" if r["solver_seed"] == 0 else "repeats",
                              "result_json": r["result_json"]} for r in records],
        })
    return summaries


def _warm_cold_summary(groups: dict[str, dict]) -> dict:
    reference = {(r["instance"], r["method"], r["solver_seed"]): r for r in groups["main"]["rows"]}
    pairs = []
    design = set()
    for cold in sorted(groups["cold_start"]["rows"], key=lambda r: (r["instance"], r["method"])):
        if (cold["family"] not in FAMILIES or cold["size"] not in SIZES or cold["instance_seed"] != 0
                or cold["method"] not in EXACT or cold["solver_seed"] != 0):
            raise AnalysisError("Cold-start group contains a run outside the planned design")
        design.add((cold["family"], cold["size"], cold["method"]))
        warm = reference.get((cold["instance"], cold["method"], 0))
        if warm is None:
            raise AnalysisError(f"Missing warm main comparison for {cold['instance']}/{cold['method']}")
        if warm["info"].get("initialization") != "greedy_hint" or cold["info"].get("initialization") != "cold":
            raise AnalysisError(f"Initialization receipt disagrees with warm/cold label: {cold['instance']}/{cold['method']}")
        pairs.append({
            "instance": cold["instance"], "family": cold["family"], "size": cold["size"],
            "method": cold["method"], "L": cold["L"], "solver_seed": 0,
            "warm_objective": warm["objective"], "cold_objective": cold["objective"],
            "delta_warm_minus_cold": warm["objective"] - cold["objective"],
            "warm_status": warm["status"], "cold_status": cold["status"],
            "warm_bound": warm["bound"], "cold_bound": cold["bound"],
            "warm_measured_wall_seconds": warm["measured_wall_time"],
            "cold_measured_wall_seconds": cold["measured_wall_time"],
            "warm_seed_objective": warm["info"].get("seed_objective"),
            "warm_seed_wall_seconds": warm["info"].get("seed_wall_time"),
        })
    expected_design = {(family, size, method) for family in FAMILIES for size in SIZES for method in EXACT}
    if design != expected_design:
        raise AnalysisError("Warm/cold design is incomplete: expected 4 families x 3 sizes x 2 methods")
    method_summaries = []
    for method in EXACT:
        selected = [pair for pair in pairs if pair["method"] == method]
        differences = [pair["delta_warm_minus_cold"] for pair in selected]
        method_summaries.append({
            "method": method, "n_pairs": len(selected),
            "objective_delta": _stats(differences),
            "warm_better": sum(d > 0 for d in differences),
            "equal": sum(d == 0 for d in differences), "cold_better": sum(d < 0 for d in differences),
            "warm_measured_wall_seconds": _stats([p["warm_measured_wall_seconds"] for p in selected]),
            "cold_measured_wall_seconds": _stats([p["cold_measured_wall_seconds"] for p in selected]),
            "warm_status_counts": dict(Counter(p["warm_status"] for p in selected)),
            "cold_status_counts": dict(Counter(p["cold_status"] for p in selected)),
        })
    return {"n_pairs": len(pairs), "delta_definition": "warm objective minus cold objective",
            "by_method": method_summaries, "pairs": pairs}


def _stress_summary(groups: dict[str, dict]) -> list[dict]:
    records = groups["stress"]["rows"]
    if set(r["method"] for r in records) != set(METHODS):
        raise AnalysisError("Stress group must contain one run for each of the six methods")
    summaries = []
    for method in METHODS:
        row = next(r for r in records if r["method"] == method)
        if (row["instance"] != "max_size_sparse" or row["L"] != 10_000
                or (row["T"], row["N"], row["M"]) != (100, 100, 100)
                or row["known_optimum"] != 6000):
            raise AnalysisError("Stress row does not describe the certified maximal-size fixture")
        skip = row["status"].startswith("SKIPPED")
        if skip:
            interpretation = "Search skipped by an explicit guard; K is a retained feasible initialization, not a completed optimizer run"
        elif row["status"] in {"BUILD_TIMEOUT", "UNKNOWN", "NOT_SOLVED"}:
            interpretation = "Returned feasible incumbent; optimizer did not complete/establish a solution status within its budget"
        else:
            interpretation = "Validated returned schedule; global optimality only when status is OPTIMAL"
        summaries.append({
            "method": method, "objective": row["objective"], "known_optimum": 6000,
            "gap_to_known_optimum_pct": 100 * (6000 - row["objective"]) / 6000,
            "relative_to_known_optimum_pct": 100 * row["objective"] / 6000,
            "status": row["status"], "bound": row["bound"],
            "measured_wall_seconds": row["measured_wall_time"], "time_budget": row["time_budget"],
            "valid": True, "skipped": skip,
            "initialization": row["info"].get("initialization"),
            "seed_objective": row["info"].get("seed_objective"),
            "model_variables": row["info"].get("model_variables"),
            "max_variables": row["info"].get("max_variables"),
            "termination": row["info"].get("termination"), "interpretation": interpretation,
        })
    return summaries


def _markdown(summary: dict, summary_link: str = "../results/legacy/set1/supplemental_summary.json") -> str:
    env = summary["environment"]
    budget = env["time_limit"]
    lines = [
        "# Kết quả thực nghiệm bổ sung", "",
        "Tài liệu này được tạo từ CSV và JSON của các lượt chạy **đã hoàn tất và vượt validator**. "
        "Không nội suy điểm cho lượt thiếu và không dùng số liệu minh họa.", "",
        "## 1. Phạm vi và cấu hình", "",
        f"Cùng phiên bản mã `{env['code_sha256']}`, policy `{env['policy']}`, "
        f"ngân sách **{budget:g} giây/lượt**, một worker, chạy tuần tự trên CPU; không dùng GPU. "
        f"Python {env['python']}, OR-Tools {env['ortools']}; CPU: {env['cpu_model']}.", "",
        "| Nhóm | Lượt chạy | Vai trò |", "|---|---:|---|",
        "| Main | 360 | 60 instance × 6 phương pháp, solver seed 0 |",
        "| Repeats | 72 | Mixed/scarce, mỗi size lấy generator seed 0; ILS/SA/LNS với solver seed 1–4 |",
        "| Cold start | 24 | CP-SAT/MILP trên 12 instance, không greedy hint |",
        "| Stress | 6 | Sáu phương pháp trên instance 10.000 yêu cầu có optimum 6.000 |", "",
        "Thời gian trong các bảng là `measured_wall_time`, bao gồm khởi tạo và dựng mô hình. "
        "Ngân sách là giới hạn mềm: overhead và kiểm tra deadline định kỳ có thể làm thời gian thực vượt mức yêu cầu. "
        "Trường `model_build_time` trong receipt là toàn bộ thời gian trước lần gọi native solver, "
        "bao gồm cả seed/setup; không cộng nó với `seed_wall_time` như hai giai đoạn tách biệt.", "",
        "## 2. Độ biến thiên theo năm seed", "",
        "Ghép solver seed 0 từ main với seed 1–4 từ repeats, thành **5 lần cho mỗi cặp instance–phương pháp**. "
        "SD là độ lệch chuẩn mẫu (`ddof=1`). Các con số K đều đếm lớp–môn, không đếm tiết.", "",
        "| Instance | Phương pháp | n | K trung bình | SD | K min–max | Thời gian TB (s) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in summary["repeats"]:
        score, timing = row["objective"], row["measured_wall_seconds"]
        lines.append(f"| {row['instance']} | {LABELS[row['method']]} | {score['n']} | "
                     f"{score['mean']:.2f} | {score['sample_std']:.2f} | {score['min']}–{score['max']} | {timing['mean']:.3f} |")
    lines.extend([
        "", "Sáu instance được chọn cho phần lặp không đại diện cho mọi dữ liệu của bài toán. "
        "Năm seed là một phép kiểm độ ổn định ban đầu; báo cáo không gán ý nghĩa thống kê hay khẳng định thứ hạng phổ quát. "
        "Cùng seed nhưng khác lịch CPU vẫn có thể chạy được số vòng khác nhau trong ngân sách wall time.", "",
        "## 3. Ablation greedy hint của CP-SAT/MILP", "",
        "Ghép đúng instance và phương pháp giữa warm main và cold start. Warm chạy trọn thứ tự greedy đầu tiên, "
        f"các thứ tự sau trong `min(1 giây, 20% ngân sách tổng)`, để tạo greedy hint; cả warm và cold vẫn có cùng ngân sách tổng {budget:g} giây. "
        "Đặt **ΔK = K_warm − K_cold**; số dương nghĩa warm tìm được nhiều yêu cầu hơn trong lần đo này.", "",
        "| Phương pháp | Số cặp | ΔK trung bình | Warm hơn / bằng / thấp | Thời gian warm TB (s) | Cold TB (s) |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for row in summary["warm_cold"]["by_method"]:
        lines.append(f"| {LABELS[row['method']]} | {row['n_pairs']} | {row['objective_delta']['mean']:.2f} | "
                     f"{row['warm_better']} / {row['equal']} / {row['cold_better']} | "
                     f"{row['warm_measured_wall_seconds']['mean']:.3f} | {row['cold_measured_wall_seconds']['mean']:.3f} |")
    lines.extend([
        "", "Đây là 24 so sánh ghép cặp với solver seed 0, không phải thử nghiệm nhiều seed cho mỗi cấu hình exact. "
        "Trạng thái và cận của từng cặp được giữ trong JSON; `UNKNOWN`/`NOT_SOLVED` có thể trả incumbent hợp lệ "
        "nhưng không được gọi là một chứng minh tối ưu. Nếu warm chạm cận bằng seed, chứng nhận đến từ cận toàn cục, "
        "không chứng minh native solver đã chạy nhanh hơn.", "",
        "## 4. Stress ở giới hạn T=N=M=100", "",
        "`max_size_sparse` có 10.000 yêu cầu, mỗi yêu cầu dài một tiết và mỗi môn có một giáo viên duy nhất. "
        "Optimum **6.000** có chứng nhận: 100 lớp × 60 tiết là cận trên và lịch cyclic đạt đúng cận. "
        "Đây là một instance tổng hợp có cấu trúc; không đại diện cho mọi instance cực đại.", "",
        "| Phương pháp | K / 6.000 | K/optimum (%) | Trạng thái | Thời gian thực (s) |",
        "|---|---:|---:|---|---:|",
    ])
    for row in summary["stress"]:
        lines.append(f"| {LABELS[row['method']]} | {row['objective']} / 6.000 | "
                     f"{row['relative_to_known_optimum_pct']:.2f} | `{row['status']}` | {row['measured_wall_seconds']:.3f} |")
    guarded = [row for row in summary["stress"] if row["skipped"]]
    if guarded:
        lines.extend(["", "**Các lượt bị guard:**", ""])
        for row in guarded:
            detail = ""
            if row["model_variables"] is not None and row["max_variables"] is not None:
                detail = f" Số biến dự kiến {row['model_variables']:,}, vượt ngưỡng {row['max_variables']:,}."
            lines.append(f"- {LABELS[row['method']]}: `{row['status']}`.{detail} "
                         f"K={row['objective']} là lịch khởi tạo còn giữ lại; không phải kết quả của lượt tìm kiếm đã hoàn tất.")
    lines.extend([
        "", "Lịch hợp lệ và trạng thái giải là hai thông tin khác nhau. Timeout, bỏ qua mô hình và thiếu chứng nhận tối ưu "
        "được giữ nguyên trong bảng; không loại các lượt đó để làm đẹp tỷ lệ kết quả.", "",
        "## 5. Dữ liệu truy vết", "",
        f"[supplemental_summary.json]({summary_link}) chứa từng seed, toàn bộ 24 cặp warm/cold, "
        "trạng thái stress, thời gian thực, SHA-256 của CSV/environment và thông tin môi trường. "
        "Các nguồn gốc là `main/`, `repeats/`, `cold_start/`, `stress/` dưới thư mục kết quả đã truyền vào script. "
        "Các số liệu ở đây chỉ áp dụng cho phiên bản mã, dữ liệu và ngân sách ghi trong receipt.", "",
    ])
    return "\n".join(lines)


def analyze(results_root: Path) -> dict:
    groups = {name: _load_group(results_root / name, name) for name in EXPECTED_RUNS}
    _check_experiment(groups)
    environment = groups["main"]["environment"]
    return {
        "schema_version": 1, "generated_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {"code_sha256": environment["code_sha256"], "policy": environment["policy"],
                        "python": environment["python"], "ortools": environment["versions"]["ortools"],
                        "cpu_model": environment["cpu_model"], "time_limit": environment["time_limit"],
                        "workers": 1, "parallel_runs": 1, "gpu_used": False},
        "inputs": {name: {"directory": group["directory"], "runs": len(group["rows"]),
                          "finished_utc": group["environment"]["finished_utc"],
                          "csv_sha256": group["csv_sha256"],
                          "environment_sha256": group["environment_sha256"]}
                   for name, group in groups.items()},
        "repeats": _repeat_summary(groups), "warm_cold": _warm_cold_summary(groups),
        "stress": _stress_summary(groups),
        "statistics_note": "Repeat standard deviations use n-1; warm/cold differences are paired by instance/method; measured wall time includes initialization",
        "limitations": ["Five stochastic seeds on six selected instances", "One seed per exact warm/cold configuration",
                        "One structured maximal-size stress instance", f"{environment['time_limit']:g}-second soft wall budget on a single CPU environment",
                        "No claim of universal algorithm ranking or statistical significance"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-root", type=Path, default=PROJECT_ROOT / "results/legacy/set1")
    parser.add_argument("--output-json", type=Path, default=PROJECT_ROOT / "results/legacy/set1/supplemental_summary.json")
    parser.add_argument("--output-md", type=Path, default=PROJECT_ROOT / "docs/legacy_supplemental_results.md")
    args = parser.parse_args()
    try:
        summary = analyze(args.results_root.resolve())
        summary_link = os.path.relpath(args.output_json.resolve(), args.output_md.resolve().parent).replace(os.sep, "/")
        markdown = _markdown(summary, summary_link)
        serialized = json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    except (AnalysisError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Supplemental analysis unavailable: {exc}. No output written.", file=sys.stderr)
        return 2
    # All input validation and statistics complete before creating either output.
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(serialized, encoding="utf-8")
    args.output_md.write_text(markdown, encoding="utf-8")
    print(f"Wrote {args.output_json} and {args.output_md}; "
          f"18 five-seed summaries, {summary['warm_cold']['n_pairs']} warm/cold pairs, 6 stress runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
