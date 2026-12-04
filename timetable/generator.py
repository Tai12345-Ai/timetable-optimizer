"""Reproducible synthetic benchmarks for the exact Topic 8 input format.

This generator does not claim its instances are original XHSTT/ITC data.
Planted instances contain an independently validated full witness schedule.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import random

from .core import Instance, Schedule, Solution, instance_text, solution_text, validate_solution

SIZES = {
    "small": (4, 8, 16, 9),
    "medium": (9, 22, 30, 13),
    "large": (18, 44, 48, 18),
}
FAMILIES = ("planted", "mixed", "scarce", "overload")


def generate_instance(size: str = "small", family: str = "mixed", seed: int = 0,
                      policy: str = "session") -> tuple[Instance, Solution | None]:
    if size not in SIZES or family not in FAMILIES:
        raise ValueError("Unknown size or family")
    rng = random.Random(seed)
    t, n, m, per_class = SIZES[size]
    durations = tuple(rng.choices([1, 2, 3, 4, 5, 6], weights=[1, 2, 3, 3, 2, 1], k=m))
    if family == "overload":
        per_class = min(m, per_class + max(3, per_class // 2))
    teacher_subjects = [set() for _ in range(t)]
    for subject in range(m):
        if family == "scarce" and subject < max(2, m // 3):
            teachers = [subject % max(1, t // 5)]
        else:
            count = rng.randint(1, min(t, 4 if family == "planted" else 3))
            teachers = rng.sample(range(t), count)
        for teacher in teachers:
            teacher_subjects[teacher].add(subject)
    classes = []
    for _ in range(n):
        count = min(m, max(1, per_class + rng.randint(-2, 2)))
        if family == "scarce":
            scarce = list(range(max(2, m // 3)))
            rng.shuffle(scarce)
            chosen = scarce[:min(len(scarce), (count + 1) // 2)]
            remaining = [s for s in range(m) if s not in chosen]
            chosen += rng.sample(remaining, count - len(chosen))
            classes.append(tuple(sorted(chosen)))
        else:
            classes.append(tuple(sorted(rng.sample(range(m), count))))
    name = f"{family}_{size}_s{seed:03d}"
    instance = Instance(t, n, m, tuple(classes),
                        tuple(tuple(sorted(s)) for s in teacher_subjects), durations, name=name)
    witness = None
    if family == "planted":
        partial = Schedule(instance, policy)
        order = list(range(instance.n_requests))
        rng.shuffle(order)
        for rid in order:
            options = list(partial.feasible_options(rid))
            if options:
                teacher, start = rng.choice(options)
                partial.place(rid, teacher, start)
        kept = [set() for _ in range(n)]
        old_by_pair = {}
        for rid, assignment in partial.assignments.items():
            r = instance.requests[rid]
            kept[r.class_id].add(r.subject_id)
            old_by_pair[r.class_id, r.subject_id] = assignment
        instance = Instance(t, n, m, tuple(tuple(sorted(s)) for s in kept),
                            instance.teacher_subjects, durations, name=name)
        witness = Solution({r.id: old_by_pair[r.class_id, r.subject_id] for r in instance.requests},
                           method="planted_witness", status="OPTIMAL", bound=instance.n_requests,
                           seed=seed, info={"proof": "All requested class-subject pairs are scheduled"})
        errors = validate_solution(instance, witness, policy)
        if errors:
            raise AssertionError(errors)
    instance.metadata = {"schema_version": 1, "source": "synthetic_topic8",
                         "family": family, "size": size, "seed": seed,
                         "policy": policy, "known_optimum": instance.n_requests if witness else None,
                         "optimum_proof": "full_feasible_witness" if witness else None,
                         "T": t, "N": n, "M": m, "L": instance.n_requests}
    return instance, witness


def write_suite(directory: str | Path, seeds: tuple[int, ...] = tuple(range(5)),
                policy: str = "session") -> list[dict]:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for size in SIZES:
        for family in FAMILIES:
            for seed in seeds:
                instance, witness = generate_instance(size, family, seed, policy)
                path = directory / f"{instance.name}.txt"
                path.write_text(instance_text(instance), encoding="utf-8")
                meta = dict(instance.metadata)
                meta["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                meta["file"] = path.name
                if witness:
                    witness_path = path.with_suffix(".solution.txt")
                    witness_path.write_text(solution_text(instance, witness), encoding="utf-8")
                    meta["witness"] = witness_path.name
                path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
                rows.append(meta)
    (directory / "manifest.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    return rows

