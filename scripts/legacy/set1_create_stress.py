#!/usr/bin/env python3
"""Create the maximal T=N=M=100 synthetic instance and an optimum witness.

Each class requests all 100 subjects. Teacher m alone teaches subject m, and
every subject lasts one period. The cyclic witness schedules 6,000 requests:
class c at period p studies subject (c+p) mod 100, taught by that subject's
teacher. This reaches the upper bound of 100 classes x 60 periods.

No optimization solver is run. Files are deterministic and regenerated from
this script; this is a synthetic Topic 8 stress case, not XHSTT/ITC data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from timetable.core import (  # noqa: E402
    Assignment, Instance, Solution, cardinality_upper_bound, instance_text,
    parse_instance, parse_solution, solution_text, validate_solution,
)


def create_stress(directory: str | Path) -> dict:
    """Write the official-format input, witness, metadata and one-row manifest."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    subject_ids = tuple(range(100))
    instance = Instance(
        n_teachers=100, n_classes=100, n_subjects=100,
        class_subjects=(subject_ids,) * 100,
        teacher_subjects=tuple((m,) for m in subject_ids),
        durations=(1,) * 100, name="max_size_sparse",
    )
    assignments = {}
    for class_id in range(100):
        for period in range(60):
            subject_id = (class_id + period) % 100
            rid = instance.pair_to_id[class_id, subject_id]
            assignments[rid] = Assignment(subject_id, period)
    witness = Solution(
        assignments, method="cyclic_constructive_witness", status="OPTIMAL", bound=6000,
        info={"proof": "The 6000-request cyclic witness meets the 100 x 60 class-capacity upper bound"},
    )
    if instance.n_requests != 10_000 or witness.objective != 6000:
        raise AssertionError("Unexpected stress instance/witness size")
    for policy in ("session", "day", "week"):
        errors = validate_solution(instance, witness, policy)
        if errors:
            raise AssertionError(errors)
        if cardinality_upper_bound(instance, policy) != witness.objective:
            raise AssertionError("Constructive witness did not match the global bound")

    input_path = directory / f"{instance.name}.txt"
    witness_path = directory / f"{instance.name}.solution.txt"
    input_path.write_text(instance_text(instance), encoding="utf-8")
    witness_path.write_text(solution_text(instance, witness), encoding="utf-8")
    # Validate the round trip too, so an output-format mistake cannot be hidden
    # by checking only the in-memory witness used during construction.
    reloaded = parse_instance(input_path.read_text(encoding="utf-8"), instance.name)
    reloaded_witness = parse_solution(witness_path.read_text(encoding="utf-8"), reloaded)
    errors = validate_solution(reloaded, reloaded_witness, "session")
    if errors:
        raise AssertionError(errors)

    metadata = {
        "schema_version": 1,
        "source": "synthetic_topic8",
        "family": "stress",
        "size": "max",
        "name": instance.name,
        "seed": None,
        "generator": "scripts/legacy/set1_create_stress.py",
        "policy": "session",
        "valid_policies": ["session", "day", "week"],
        "T": 100, "N": 100, "M": 100, "L": 10_000,
        "known_optimum": 6000,
        "optimum_proof": "cyclic_feasible_witness_matching_global_class_capacity_100_times_60",
        "proof_details": {
            "upper_bound": 6000,
            "upper_bound_reason": "Each of 100 classes can occupy at most 60 one-period lessons",
            "lower_bound": 6000,
            "witness_rule_zero_based": "For c=0..99 and p=0..59: subject=(c+p)%100, teacher=subject, start=p",
            "no_duplicate_class_subject": "For each class, 60 successive residues modulo 100 are distinct",
            "no_teacher_clash": "At each period, c -> (c+p)%100 is a permutation of all teachers",
        },
        "file": input_path.name,
        "sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "witness": witness_path.name,
        "witness_sha256": hashlib.sha256(witness_path.read_bytes()).hexdigest(),
        "witness_objective": reloaded_witness.objective,
        "witness_validation_errors": [],
        "external_benchmark": False,
    }
    metadata_path = input_path.with_suffix(".meta.json")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (directory / "manifest.json").write_text(
        json.dumps([metadata], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data" / "legacy" / "set1_stress")
    args = parser.parse_args()
    metadata = create_stress(args.output)
    print(json.dumps({
        "file": str(args.output / metadata["file"]),
        "requests": metadata["L"],
        "known_optimum": metadata["known_optimum"],
        "witness": str(args.output / metadata["witness"]),
        "sha256": metadata["sha256"],
        "validated": True,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
