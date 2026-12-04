"""Shared problem semantics. Internal identifiers and time starts are zero based.

Text input/output follows the supplied assignment and uses one-based identifiers.
The only optimized quantity is the count of fully scheduled class-subject pairs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property, lru_cache
import json
from pathlib import Path
from typing import Iterator

HORIZON = 60
POLICIES = {"session": 6, "day": 12, "week": 60}


@dataclass(frozen=True)
class Request:
    id: int
    class_id: int
    subject_id: int
    duration: int
    eligible_teachers: tuple[int, ...]


@dataclass
class Instance:
    n_teachers: int
    n_classes: int
    n_subjects: int
    class_subjects: tuple[tuple[int, ...], ...]
    teacher_subjects: tuple[tuple[int, ...], ...]
    durations: tuple[int, ...]
    name: str = "instance"
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.class_subjects = tuple(tuple(x) for x in self.class_subjects)
        self.teacher_subjects = tuple(tuple(x) for x in self.teacher_subjects)
        self.durations = tuple(self.durations)
        for key in ("n_teachers", "n_classes", "n_subjects"):
            n = getattr(self, key)
            if not isinstance(n, int) or not 1 <= n <= 100:
                raise ValueError(f"{key} must be an integer in 1..100; got {n!r}")
        if len(self.class_subjects) != self.n_classes:
            raise ValueError("Wrong number of class subject lists")
        if len(self.teacher_subjects) != self.n_teachers:
            raise ValueError("Wrong number of teacher subject lists")
        if len(self.durations) != self.n_subjects:
            raise ValueError("Wrong number of subject durations")
        if any(not isinstance(d, int) or d <= 0 for d in self.durations):
            raise ValueError("All durations must be positive integers")
        for kind, rows in (("class", self.class_subjects), ("teacher", self.teacher_subjects)):
            for idx, row in enumerate(rows):
                if len(row) != len(set(row)):
                    raise ValueError(f"Duplicate subject in {kind} {idx + 1}")
                if any(not isinstance(m, int) or not 0 <= m < self.n_subjects for m in row):
                    raise ValueError(f"Invalid subject in {kind} {idx + 1}")

    @cached_property
    def eligible_teachers(self) -> tuple[tuple[int, ...], ...]:
        return tuple(tuple(t for t, subjects in enumerate(self.teacher_subjects) if m in subjects)
                     for m in range(self.n_subjects))

    @cached_property
    def requests(self) -> tuple[Request, ...]:
        result = []
        for c, subjects in enumerate(self.class_subjects):
            for m in subjects:
                result.append(Request(len(result), c, m, self.durations[m], self.eligible_teachers[m]))
        return tuple(result)

    @cached_property
    def pair_to_id(self) -> dict[tuple[int, int], int]:
        return {(r.class_id, r.subject_id): r.id for r in self.requests}

    @property
    def n_requests(self) -> int:
        return len(self.requests)


@dataclass(frozen=True)
class Assignment:
    teacher: int
    start: int


@dataclass
class Solution:
    assignments: dict[int, Assignment] = field(default_factory=dict)
    method: str = "unknown"
    status: str = "FEASIBLE"
    wall_time: float = 0.0
    bound: float | None = None
    seed: int = 0
    trace: list[dict] = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def objective(self) -> int:
        return len(self.assignments)


@lru_cache(maxsize=256)
def valid_starts(duration: int, policy: str = "session") -> tuple[int, ...]:
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy!r}; choose session, day or week")
    span = POLICIES[policy]
    if duration <= 0 or duration > span:
        return ()
    return tuple(s for s in range(HORIZON - duration + 1) if s % span + duration <= span)


def mask_for(start: int, duration: int) -> int:
    if start < 0 or duration <= 0 or start + duration > HORIZON:
        raise ValueError("Interval lies outside the 60-period horizon")
    return ((1 << duration) - 1) << start


class Schedule:
    """Mutable feasible partial schedule using 60-bit occupancy per resource."""

    def __init__(self, instance: Instance, policy: str = "session",
                 assignments: dict[int, Assignment] | None = None):
        if policy not in POLICIES:
            raise ValueError(f"Unknown policy {policy}")
        self.instance = instance
        self.policy = policy
        self.assignments: dict[int, Assignment] = {}
        self.class_busy = [0] * instance.n_classes
        self.teacher_busy = [0] * instance.n_teachers
        for rid, a in (assignments or {}).items():
            self.place(rid, a.teacher, a.start)

    def can_place(self, rid: int, teacher: int, start: int) -> bool:
        if rid in self.assignments or not 0 <= rid < len(self.instance.requests):
            return False
        r = self.instance.requests[rid]
        if teacher not in r.eligible_teachers or start not in valid_starts(r.duration, self.policy):
            return False
        mask = mask_for(start, r.duration)
        return not (mask & (self.class_busy[r.class_id] | self.teacher_busy[teacher]))

    def place(self, rid: int, teacher: int, start: int) -> None:
        if not self.can_place(rid, teacher, start):
            raise ValueError(f"Infeasible placement: request={rid}, teacher={teacher}, start={start}")
        r = self.instance.requests[rid]
        mask = mask_for(start, r.duration)
        self.assignments[rid] = Assignment(teacher, start)
        self.class_busy[r.class_id] |= mask
        self.teacher_busy[teacher] |= mask

    def remove(self, rid: int) -> Assignment | None:
        a = self.assignments.pop(rid, None)
        if a is not None:
            r = self.instance.requests[rid]
            mask = mask_for(a.start, r.duration)
            self.class_busy[r.class_id] &= ~mask
            self.teacher_busy[a.teacher] &= ~mask
        return a

    def blockers(self, rid: int, teacher: int, start: int) -> set[int]:
        r = self.instance.requests[rid]
        mask = mask_for(start, r.duration)
        result = set()
        for other_id, a in self.assignments.items():
            if other_id == rid:
                continue
            other = self.instance.requests[other_id]
            if (other.class_id == r.class_id or a.teacher == teacher) and mask & mask_for(a.start, other.duration):
                result.add(other_id)
        return result

    def feasible_options(self, rid: int) -> Iterator[tuple[int, int]]:
        if rid in self.assignments:
            return
        r = self.instance.requests[rid]
        for t in r.eligible_teachers:
            busy = self.class_busy[r.class_id] | self.teacher_busy[t]
            for s in valid_starts(r.duration, self.policy):
                if not busy & mask_for(s, r.duration):
                    yield t, s

    def copy(self) -> Schedule:
        other = Schedule(self.instance, self.policy)
        other.assignments = self.assignments.copy()
        other.class_busy = self.class_busy.copy()
        other.teacher_busy = self.teacher_busy.copy()
        return other


def parse_instance(text: str, name: str = "instance") -> Instance:
    try:
        tokens = [int(x) for x in text.split()]
    except ValueError as e:
        raise ValueError("Input must contain integers only") from e
    if len(tokens) < 3:
        raise ValueError("Missing T N M header")
    t, n, m = tokens[:3]
    if any(not 1 <= x <= 100 for x in (t, n, m)):
        raise ValueError("T, N and M must lie in 1..100")
    pos = 3

    def read_row(label: str) -> tuple[int, ...]:
        nonlocal pos
        row = []
        while pos < len(tokens) and tokens[pos] != 0:
            v = tokens[pos]
            if not 1 <= v <= m:
                raise ValueError(f"Invalid subject {v} in {label}")
            row.append(v - 1)
            pos += 1
        if pos >= len(tokens):
            raise ValueError(f"Missing zero terminator in {label}")
        pos += 1
        return tuple(row)

    classes = tuple(read_row(f"class {i + 1}") for i in range(n))
    teachers = tuple(read_row(f"teacher {i + 1}") for i in range(t))
    durations = tuple(tokens[pos:pos + m])
    if len(durations) != m or pos + m != len(tokens):
        raise ValueError("Expected exactly M durations and no trailing tokens")
    return Instance(t, n, m, classes, teachers, durations, name=name)


def instance_text(instance: Instance) -> str:
    lines = [f"{instance.n_teachers} {instance.n_classes} {instance.n_subjects}"]
    for row in (*instance.class_subjects, *instance.teacher_subjects):
        lines.append(" ".join([*(str(m + 1) for m in row), "0"]))
    lines.append(" ".join(map(str, instance.durations)))
    return "\n".join(lines) + "\n"


def load_instance(path: str | Path) -> Instance:
    path = Path(path)
    instance = parse_instance(path.read_text(encoding="utf-8-sig"), path.stem)
    meta_path = path.with_suffix(".meta.json")
    if meta_path.exists():
        instance.metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    return instance


def solution_text(instance: Instance, solution: Solution) -> str:
    lines = [str(solution.objective)]
    for rid, a in sorted(solution.assignments.items()):
        r = instance.requests[rid]
        lines.append(f"{r.class_id + 1} {r.subject_id + 1} {a.start + 1} {a.teacher + 1}")
    return "\n".join(lines) + "\n"


def parse_solution(text: str, instance: Instance) -> Solution:
    try:
        tokens = [int(v) for v in text.split()]
    except ValueError as e:
        raise ValueError("Solution must contain integers only") from e
    if not tokens or tokens[0] < 0 or len(tokens) != 1 + 4 * tokens[0]:
        raise ValueError("Output must contain K followed by exactly K quadruples")
    assignments = {}
    for pos in range(1, len(tokens), 4):
        c, m, start, teacher = tokens[pos:pos + 4]
        rid = instance.pair_to_id.get((c - 1, m - 1))
        if rid is None:
            raise ValueError(f"Class-subject ({c},{m}) does not exist in input")
        if rid in assignments:
            raise ValueError(f"Duplicate class-subject ({c},{m}) in output")
        assignments[rid] = Assignment(teacher - 1, start - 1)
    return Solution(assignments, method="loaded")


def validate_solution(instance: Instance, solution: Solution, policy: str = "session") -> list[str]:
    """Independent period-array validator (does NOT reuse bitmask Schedule)."""
    if policy not in POLICIES:
        return [f"Unknown policy {policy}"]
    errors = []
    classes = [[None] * HORIZON for _ in range(instance.n_classes)]
    teachers = [[None] * HORIZON for _ in range(instance.n_teachers)]
    span = POLICIES[policy]
    for rid, a in solution.assignments.items():
        if not isinstance(rid, int) or not 0 <= rid < len(instance.requests):
            errors.append(f"Invalid request id {rid}")
            continue
        r = instance.requests[rid]
        if not isinstance(a.teacher, int) or not 0 <= a.teacher < instance.n_teachers:
            errors.append(f"Request {rid}: invalid teacher")
            continue
        if r.subject_id not in instance.teacher_subjects[a.teacher]:
            errors.append(f"Request {rid}: teacher lacks subject qualification")
        if not isinstance(a.start, int) or a.start < 0 or a.start + r.duration > HORIZON:
            errors.append(f"Request {rid}: interval outside horizon")
            continue
        if a.start // span != (a.start + r.duration - 1) // span:
            errors.append(f"Request {rid}: interval crosses {policy} boundary")
        for h in range(a.start, a.start + r.duration):
            if classes[r.class_id][h] is not None:
                errors.append(f"Class collision between {rid} and {classes[r.class_id][h]} at period {h + 1}")
            if teachers[a.teacher][h] is not None:
                errors.append(f"Teacher collision between {rid} and {teachers[a.teacher][h]} at period {h + 1}")
            classes[r.class_id][h] = rid
            teachers[a.teacher][h] = rid
    return errors


def cardinality_upper_bound(instance: Instance, policy: str = "session") -> int:
    """Valid global bound; relax teacher assignment and interval packing.

    For each class take the shortest schedulable requests fitting 60 periods;
    also pool all teachers' time. These relaxations can only overestimate K*.
    """
    feasible = [r for r in instance.requests if r.eligible_teachers and valid_starts(r.duration, policy)]
    by_class = [[] for _ in range(instance.n_classes)]
    for r in feasible:
        by_class[r.class_id].append(r.duration)

    def fit(durations: list[int], budget: int) -> int:
        used = count = 0
        for d in sorted(durations):
            if used + d > budget:
                break
            used += d
            count += 1
        return count

    return min(sum(fit(d, HORIZON) for d in by_class),
               fit([r.duration for r in feasible], HORIZON * instance.n_teachers))


def solution_dict(instance: Instance, solution: Solution, policy: str = "session") -> dict:
    rows = []
    for rid, a in sorted(solution.assignments.items()):
        r = instance.requests[rid]
        rows.append({"request_id": rid, "class": r.class_id + 1, "subject": r.subject_id + 1,
                     "teacher": a.teacher + 1, "start": a.start + 1, "duration": r.duration,
                     "day": a.start // 12 + 1, "session": (a.start % 12) // 6 + 1})
    return {"schema_version": 1, "instance": instance.name, "policy": policy,
            "T": instance.n_teachers, "N": instance.n_classes, "M": instance.n_subjects,
            "requests": instance.n_requests, "objective": solution.objective,
            "method": solution.method, "status": solution.status, "wall_time": solution.wall_time,
            "bound": solution.bound, "seed": solution.seed, "trace": solution.trace,
            "info": solution.info, "assignments": rows,
            "unscheduled": [{"class": r.class_id + 1, "subject": r.subject_id + 1,
                             "duration": r.duration, "eligible_teachers": [t + 1 for t in r.eligible_teachers]}
                            for r in instance.requests if r.id not in solution.assignments]}

