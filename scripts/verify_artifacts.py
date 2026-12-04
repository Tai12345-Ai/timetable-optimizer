#!/usr/bin/env python3
"""Check delivered data hashes, witness schedules and serialized run outputs.

This check does not solve any instance and never downloads anything.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from timetable.core import (cardinality_upper_bound, load_instance, parse_solution,
                            solution_dict, validate_solution)
from timetable.solvers import METHODS

VALID_RUN_STATUSES = {
    "OPTIMAL", "FEASIBLE", "UNKNOWN", "NOT_SOLVED", "BUILD_TIMEOUT", "SKIPPED_MODEL_LIMIT",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Modules added for benchmark v2 (bounds, v2 generator, HYB solver). The v1
# receipts were produced without them, so they are excluded from the v1 code
# digest; v2 results are produced and checked by scripts/eval_v2.py instead.
V2_ONLY_MODULES = {"timetable/bounds.py", "timetable/generator_v2.py", "timetable/solvers/hybrid.py"}


def code_digest() -> str:
    code_hash = hashlib.sha256()
    for code_path in sorted((ROOT / "timetable").rglob("*.py")):
        if code_path.relative_to(ROOT).as_posix() in V2_ONLY_MODULES:
            continue
        code_hash.update(code_path.relative_to(ROOT).as_posix().encode())
        code_hash.update(code_path.read_bytes())
    return code_hash.hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify_run(receipt_path: Path, receipt: dict, instance, policy: str) -> None:
    recorded = receipt["benchmark_record"]
    require(recorded["valid"] is True and receipt["status"] in VALID_RUN_STATUSES
            and not receipt["validation_errors"], f"Failed run: {receipt_path}")
    for field in ("instance", "method", "status", "objective", "bound", "T", "N", "M", "wall_time"):
        require(receipt[field] == recorded[field], f"JSON/record {field} mismatch: {receipt_path}")
    require(receipt["policy"] == recorded["policy"] == policy and receipt["seed"] == recorded["solver_seed"],
            f"JSON/record policy or seed mismatch: {receipt_path}")
    require(receipt["requests"] == recorded["L"] == instance.n_requests
            and (receipt["T"], receipt["N"], receipt["M"]) ==
            (instance.n_teachers, instance.n_classes, instance.n_subjects),
            f"JSON/input dimensions mismatch: {receipt_path}")
    text_path = receipt_path.with_suffix(".solution.txt")
    solution = parse_solution(text_path.read_text(encoding="utf-8-sig"), instance)
    errors = validate_solution(instance, solution, policy)
    require(not errors, f"Invalid output {text_path}: {errors[:5]}")
    expected = solution_dict(instance, solution, policy)
    require(expected["assignments"] == receipt["assignments"]
            and expected["unscheduled"] == receipt["unscheduled"]
            and solution.objective == receipt["objective"], f"TXT/JSON schedule mismatch: {receipt_path}")
    bound = receipt["bound"]
    upper = cardinality_upper_bound(instance, policy)
    require(recorded["capacity_upper_bound"] == upper and solution.objective <= upper,
            f"Capacity upper bound mismatch: {receipt_path}")
    require(bound is None or solution.objective <= bound <= upper, f"Invalid upper bound: {receipt_path}")
    if receipt["status"] == "OPTIMAL":
        require(bound == solution.objective, f"Unclosed bound for OPTIMAL: {receipt_path}")
    known = recorded["known_optimum"]
    require(known is None or solution.objective <= known <= upper,
            f"Known optimum contradicted by saved run: {receipt_path}")
    require(known is None or bound is None or known <= bound,
            f"Run bound contradicts known optimum: {receipt_path}")


def verify(results_root: Path = ROOT / "results") -> dict:
    counts = {"course_pdfs": 0, "sample_outputs": 0, "synthetic_instances": 0,
              "witnesses": 0, "benchmark_outputs": 0}
    current_code_sha256 = code_digest()
    # The course PDFs are not published with the repository: check whichever are
    # present and report the count instead of failing on a public clone.
    for row in json.loads((ROOT / "references/course_materials/manifest.json").read_text(encoding="utf-8")):
        path = ROOT / "references/course_materials" / row["file"]
        if path.exists():
            require(sha256(path) == row["sha256"], f"Course source hash mismatch: {path}")
            counts["course_pdfs"] += 1
    spec = ROOT / "_reference/project topic (1).pdf"
    cited = ROOT / "references/course_materials/01-project-topic-1-.pdf"
    if spec.exists() and cited.exists():
        require(sha256(spec) == sha256(cited), "The assignment and the cited PDF differ")
    sample = load_instance(ROOT / "data/examples/sample.txt")
    sample_solution = parse_solution((ROOT / "data/examples/sample.solution.txt").read_text(encoding="utf-8"), sample)
    require(sample_solution.objective == sample.n_requests == 12
            and not validate_solution(sample, sample_solution), "Invalid assignment example")
    counts["sample_outputs"] = 1
    instances = {}
    for dirname in ("generated", "stress", "stress_dense"):
        folder = ROOT / "data" / dirname
        if not (folder / "manifest.json").exists():
            # stress_dense is optional: it was planned but never generated.
            continue
        for row in json.loads((folder / "manifest.json").read_text(encoding="utf-8")):
            path = folder / row["file"]
            require(sha256(path) == row["sha256"], f"Input hash mismatch: {path}")
            instance = load_instance(path)
            require(instance.name not in instances, f"Duplicate input name: {path}")
            require((instance.n_teachers, instance.n_classes, instance.n_subjects, instance.n_requests)
                    == (row["T"], row["N"], row["M"], row["L"]), f"Incorrect metadata dimensions: {path}")
            instances[instance.name] = (path, instance)
            counts["synthetic_instances"] += 1
            if row.get("witness"):
                witness = folder / row["witness"]
                solution = parse_solution(witness.read_text(encoding="utf-8"), instance)
                for policy in row.get("valid_policies", [row["policy"]]):
                    require(not validate_solution(instance, solution, policy), f"Invalid witness {witness} under {policy}")
                    require(solution.objective == row["known_optimum"] == cardinality_upper_bound(instance, policy),
                            f"Witness does not close the capacity bound: {witness}")
                if row.get("witness_sha256"):
                    require(sha256(witness) == row["witness_sha256"], f"Witness hash mismatch: {witness}")
                counts["witnesses"] += 1
    groups = {}
    group_names = ["main", "repeats", "cold_start", "stress"]
    if (results_root / "stress_dense").exists():
        group_names.append("stress_dense")
    for group in group_names:
        folder = results_root / group
        environment = json.loads((folder / "environment.json").read_text(encoding="utf-8"))
        require(bool(environment.get("finished_utc")), f"Experiment {group} is incomplete")
        require(environment.get("failures") == 0, f"Experiment {group} contains failed runs")
        require(environment["code_sha256"] == current_code_sha256,
                f"Delivered solver code differs from the measured version in {group}")
        with (folder / "benchmark.csv").open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        methods, seeds = environment["methods"], environment["solver_seeds"]
        names = {row["instance"] for row in rows}
        require(len(names) == environment["n_instances"] and len(rows) == environment["n_runs"]
                and all(method in METHODS for method in methods), f"Wrong run dimensions in {group}")
        expected = {f"runs/{name}__{method}__s{seed}.json" for name in names for method in methods
                    for seed in (seeds if method in {"ils", "sa", "lns"} else seeds[:1])}
        require(len(expected) == len(rows) and expected == {row["result_json"] for row in rows},
                f"Incomplete or duplicate run matrix in {group}")
        for row in rows:
            path, instance = instances[row["instance"]]
            run_path = f"runs/{instance.name}__{row['method']}__s{row['solver_seed']}.json"
            require(row["result_json"] == run_path, f"CSV identifies a different run: {run_path}")
            receipt_path = folder / run_path
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            require(receipt["input_sha256"] == sha256(path), f"Run used a different input: {receipt_path}")
            require(receipt["code_sha256"] == current_code_sha256, f"Mixed code versions: {receipt_path}")
            if "protocol_sha256" in environment:
                require(receipt["protocol_sha256"] == environment["protocol_sha256"]
                        and receipt["metadata_sha256"] == sha256(path.with_suffix(".meta.json")),
                        f"Run protocol or input metadata differs: {receipt_path}")
            recorded = receipt["benchmark_record"]
            require(row["instance"] == receipt["instance"] and recorded["time_budget"] == environment["time_limit"],
                    f"Run policy or budget mismatch: {receipt_path}")
            require(all(value == ("" if recorded[col] is None else str(recorded[col])) for col, value in row.items()),
                    f"CSV and run receipt differ: {receipt_path}")
            verify_run(receipt_path, receipt, instance, environment["policy"])
            counts["benchmark_outputs"] += 1
        groups[group] = len(rows)
    return {"status": "PASSED", "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "checks": counts, "experiment_groups": groups,
            "current_code_sha256": current_code_sha256,
            "note": "Validated saved schedules and reconciled them with JSON/CSV. Native solver proofs were not replayed."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/artifact_verification.json")
    parser.add_argument("--results-root", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    try:
        result = verify(args.results_root)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"Artifact verification failed: {exc}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
