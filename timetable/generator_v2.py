"""Benchmark suite v2 for Topic 8: families chosen to cover the problem's cases.

Families (all in the official Topic 8 text format):

known optimum (exact certificate)
  unit_*        every subject lasts 1 period; optimum by max flow + Konig colouring
  fullblock_*   every subject lasts a whole 6-period session; same exact method
  tight_*       planted: every class AND every teacher busy all 60 periods with
                mixed block lengths 1..6; optimum = all requests (witness stored)
  hdttN_unit2   Abramson hdtt4-6 (OR-Library / XHSTT-2014A), rooms dropped,
                lectures split into unit requests and doubled to fill 60 periods;
                fixed teachers; optimum = all requests (Konig)
  edge_*        hand-made corner cases (d>6, d=60, unqualified subject, idle
                teacher, empty class, single request)

unknown optimum (compare with the relaxation bound in timetable/bounds.py)
  hdttN_block2  hdtt4-8 events kept as contiguous blocks, doubled to 60 periods
  sweep_<structure>_<size>_r<load>
                structure: mixed, short, long, scarce, teacherbound
                size: medium (T20 N30 M40), large (T50 N60 M80), xl (T100 N100 M100)
                load: mean class demand / 60 periods (0.8, 1.0, 1.2)

Derived XHSTT instances are NOT official XHSTT results: rooms and the original
30-period horizon are deliberately changed, as documented in each meta file.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import random
import xml.etree.ElementTree as ET

from .core import Assignment, Instance, Solution, validate_solution

SWEEP_SIZES = {"medium": (20, 30, 40), "large": (50, 60, 80), "xl": (100, 100, 100)}
STRUCTURES = ("mixed", "short", "long", "scarce", "teacherbound")
DURATION_WEIGHTS = {
    "mixed": [1, 2, 3, 3, 2, 1],
    "short": [5, 4, 1, 0, 0, 0],
    "long": [1, 1, 1, 3, 3, 3],
    "scarce": [1, 2, 3, 3, 2, 1],
    "teacherbound": [1, 2, 3, 3, 2, 1],
}
SESSION_PATTERNS = [
    (6,), (5, 1), (1, 5), (4, 2), (2, 4), (3, 3), (4, 1, 1), (1, 4, 1), (3, 2, 1),
    (1, 2, 3), (2, 3, 1), (2, 2, 2), (3, 1, 2), (2, 1, 2, 1), (1, 1, 2, 2), (1, 1, 1, 3),
    (2, 1, 1, 1, 1), (1, 1, 1, 1, 1, 1),
]


def _meta(instance: Instance, family: str, **extra) -> dict:
    loads = [sum(instance.durations[m] for m in row) for row in instance.class_subjects]
    elig = [len(instance.eligible_teachers[m]) for m in range(instance.n_subjects)]
    demand_per_teacher = sum(loads) / max(1, instance.n_teachers)
    meta = {"schema_version": 2, "source": "synthetic_topic8_v2", "family": family,
            "name": instance.name, "T": instance.n_teachers, "N": instance.n_classes,
            "M": instance.n_subjects, "L": instance.n_requests,
            "features": {"class_load_mean": sum(loads) / max(1, len(loads)) / 60,
                         "class_load_max": max(loads, default=0) / 60,
                         "teacher_demand_ratio": demand_per_teacher / 60,
                         "eligible_teachers_mean": sum(elig) / max(1, len(elig)),
                         "single_teacher_subjects": sum(1 for e in elig if e == 1),
                         "duration_hist": dict(sorted(Counter(instance.durations).items()))}}
    meta.update(extra)
    return meta


# ---------------------------------------------------------------- sweep family

def sweep_instance(structure: str, size: str, load: float, seed: int) -> Instance:
    rng = random.Random(f"{structure}-{size}-{load}-{seed}")
    t, n, m = SWEEP_SIZES[size]
    if structure == "teacherbound":
        t = max(3, t // 3)
    durations = tuple(rng.choices(range(1, 7), weights=DURATION_WEIGHTS[structure], k=m))
    teacher_subjects = [set() for _ in range(t)]
    scarce_subjects = set(range(m // 3)) if structure == "scarce" else set()
    for subject in range(m):
        if subject in scarce_subjects:
            teachers = [rng.randrange(max(1, t // 5))]          # few overloaded specialists
        else:
            teachers = rng.sample(range(t), rng.randint(1, min(t, 3)))
        for teacher in teachers:
            teacher_subjects[teacher].add(subject)
    for teacher in range(t):                                      # nobody idle
        if not teacher_subjects[teacher]:
            teacher_subjects[teacher].add(rng.randrange(m))
    classes = []
    for _ in range(n):
        target = 60 * load * rng.uniform(0.85, 1.15)
        order = list(range(m))
        rng.shuffle(order)
        if scarce_subjects:
            order.sort(key=lambda s: (s not in scarce_subjects) if rng.random() < 0.5 else 0)
        chosen, total = [], 0
        for subject in order:
            if total >= target:
                break
            chosen.append(subject)
            total += durations[subject]
        classes.append(tuple(sorted(chosen)))
    name = f"sweep_{structure}_{size}_r{int(round(load * 100)):03d}_s{seed}"
    inst = Instance(t, n, m, classes, [tuple(sorted(s)) for s in teacher_subjects], durations, name=name)
    inst.metadata = _meta(inst, "sweep", structure=structure, size=size, load=load, seed=seed,
                          known_optimum=None)
    return inst


# ---------------------------------------------------------------- exact families

def unit_instance(size: str, load: float, seed: int, slot: int = 1) -> Instance:
    """slot=1: unit durations; slot=6: every lesson fills a whole session."""
    rng = random.Random(f"unit-{size}-{load}-{seed}-{slot}")
    t, n, m = SWEEP_SIZES[size]
    capacity = 60 // slot
    teacher_subjects = [set() for _ in range(t)]
    for subject in range(m):
        for teacher in rng.sample(range(t), rng.randint(1, 3)):
            teacher_subjects[teacher].add(subject)
    for teacher in range(t):
        if not teacher_subjects[teacher]:
            teacher_subjects[teacher].add(rng.randrange(m))
    classes = []
    for _ in range(n):
        k = min(m, max(1, round(capacity * load * rng.uniform(0.85, 1.15))))
        classes.append(tuple(sorted(rng.sample(range(m), k))))
    prefix = "unit" if slot == 1 else "fullblock"
    name = f"{prefix}_{size}_r{int(round(load * 100)):03d}_s{seed}"
    inst = Instance(t, n, m, classes, [tuple(sorted(s)) for s in teacher_subjects], (slot,) * m, name=name)
    inst.metadata = _meta(inst, prefix, size=size, load=load, seed=seed,
                          optimum_proof="max flow + Konig edge colouring (timetable.bounds.exact_uniform)")
    return inst


def tight_instance(n: int, group: int, seed: int, extra_teachers: int = 0,
                   durations_allowed: tuple[int, ...] = (1, 2, 3, 4, 5, 6)) -> tuple[Instance, Solution]:
    """Planted 100%-load instance: every class and every teacher busy all 60 periods.

    All classes follow the same block pattern within a session, but in every
    block slot classes are matched to teachers by a (balanced) permutation, so
    teacher timetables never clash. Subjects are (teacher group, duration, j);
    eligible teachers = the whole group (plus ``extra_teachers`` decoys), which
    gives genuine teacher choice while keeping the witness valid.
    """
    rng = random.Random(f"tight-{n}-{group}-{seed}-{extra_teachers}")
    patterns = [p for p in SESSION_PATTERNS if set(p) <= set(durations_allowed)]
    groups = [list(range(g, min(n, g + group))) for g in range(0, n, group)]
    group_of = {t: gi for gi, members in enumerate(groups) for t in members}
    shifts = defaultdict(list)
    slots = []                                   # (start, duration)
    for session in range(10):
        start = session * 6
        for d in rng.choice(patterns):
            slots.append((start, d))
            start += d
    witness_rows = []                            # (class, teacher, start, duration)
    for start, d in slots:
        if not shifts[d]:
            shifts[d] = rng.sample(range(n), n)
        shift = shifts[d].pop()
        perm = rng.sample(range(n), n) if rng.random() < 0.3 else None
        for c in range(n):
            teacher = perm[c] if perm else (c + shift) % n
            witness_rows.append((c, teacher, start, d))
    subject_ids: dict[tuple[int, int, int], int] = {}
    used = Counter()
    class_rows = defaultdict(list)
    for c, teacher, start, d in witness_rows:
        key0 = (group_of[teacher], d)
        used[c, key0] += 1
        key = (*key0, used[c, key0] - 1)
        if key not in subject_ids:
            subject_ids[key] = len(subject_ids)
        class_rows[c].append((subject_ids[key], teacher, start))
    m = len(subject_ids)
    if m > 100:
        raise ValueError(f"tight instance needs M={m} > 100; use a larger group")
    durations = [0] * m
    teacher_subjects = [set() for _ in range(n + extra_teachers)]
    for (gi, d, _), sid in subject_ids.items():
        durations[sid] = d
        for teacher in groups[gi]:
            teacher_subjects[teacher].add(sid)
    for decoy in range(n, n + extra_teachers):
        for sid in rng.sample(range(m), min(m, 6)):
            teacher_subjects[decoy].add(sid)
    for teacher in range(n + extra_teachers):
        if not teacher_subjects[teacher]:
            teacher_subjects[teacher].add(rng.randrange(m))
    classes = [tuple(sorted(sid for sid, _, _ in class_rows[c])) for c in range(n)]
    name = f"tight_n{n}_g{group}_x{extra_teachers}_s{seed}"
    inst = Instance(n + extra_teachers, n, m, classes, [tuple(sorted(s)) for s in teacher_subjects],
                    durations, name=name)
    assignments = {}
    for c in range(n):
        for sid, teacher, start in class_rows[c]:
            assignments[inst.pair_to_id[c, sid]] = Assignment(teacher, start)
    witness = Solution(assignments, "planted_witness", "OPTIMAL", bound=inst.n_requests)
    errors = validate_solution(inst, witness, "session")
    if errors or witness.objective != inst.n_requests:
        raise AssertionError(errors[:3])
    inst.metadata = _meta(inst, "tight", n=n, group=group, seed=seed, extra_teachers=extra_teachers,
                          known_optimum=inst.n_requests,
                          optimum_proof="planted witness schedules every request")
    return inst, witness


# ---------------------------------------------------------------- hdtt (XHSTT-2014A)

def _hdtt_events(xml_path: str, instance_id: str) -> list[tuple[str, str, int]]:
    root = ET.parse(xml_path).getroot()
    for inst in root.iter("Instance"):
        if inst.get("Id") != instance_id:
            continue
        types = {}
        for r in inst.iter("Resource"):
            rt = r.find("ResourceType")
            types[r.get("Id")] = rt.get("Reference") if rt is not None else ""
        events = []
        for e in inst.find("Events").iter("Event"):
            cls = tea = None
            res = e.find("Resources")
            for r in (res.findall("Resource") if res is not None else []):
                ref = r.get("Reference") or ""
                kind = (types.get(ref) or "").lower()
                if "class" in kind:
                    cls = ref
                elif "teacher" in kind:
                    tea = ref
            if cls is None or tea is None:
                raise ValueError(f"{instance_id}: event without class/teacher")
            events.append((cls, tea, int(e.find("Duration").text)))
        return events
    raise KeyError(instance_id)


def hdtt_instance(xml_path: str, instance_id: str, mode: str) -> Instance:
    """mode 'unit2': unit lectures doubled (exact optimum = L); 'block2': blocks doubled."""
    events = _hdtt_events(xml_path, instance_id)
    classes = sorted({c for c, _, _ in events})
    teachers = sorted({t for _, t, _ in events})
    ci = {c: i for i, c in enumerate(classes)}
    ti = {t: i for i, t in enumerate(teachers)}
    items = []
    for c, t, d in events:
        if mode == "unit2":
            items += [(ci[c], ti[t], 1)] * (2 * d)
        elif mode == "block2":
            items += [(ci[c], ti[t], d)] * 2
        else:
            raise ValueError(mode)
    subject_ids: dict[tuple[int, int, int], int] = {}
    used = Counter()
    class_subjects = defaultdict(list)
    for c, t, d in items:
        used[c, t, d] += 1
        key = (t, d, used[c, t, d] - 1)
        if key not in subject_ids:
            subject_ids[key] = len(subject_ids)
        class_subjects[c].append(subject_ids[key])
    m = len(subject_ids)
    if m > 100:
        raise ValueError(f"{instance_id} {mode}: M={m} > 100")
    durations = [0] * m
    teacher_subjects = [set() for _ in teachers]
    for (t, d, _), sid in subject_ids.items():
        durations[sid] = d
        teacher_subjects[t].add(sid)
    short = instance_id.replace("Artificial", "").replace("_XHSTT2014A", "").lower()
    name = f"{short}_{mode}"
    inst = Instance(len(teachers), len(classes), m,
                    [tuple(sorted(class_subjects[c])) for c in range(len(classes))],
                    [tuple(sorted(s)) for s in teacher_subjects], durations, name=name)
    inst.metadata = _meta(inst, f"hdtt_{mode}", xhstt_id=instance_id,
                          derived_from_XHSTT_not_official=True,
                          changes=["rooms dropped", "30-period horizon mapped to Topic 8 60-period week",
                                   "every event duplicated to fill 60 periods",
                                   "unit2: events split into unit lectures" if mode == "unit2"
                                   else "block2: event duration kept as one contiguous block"],
                          known_optimum=inst.n_requests if mode == "unit2" else None,
                          optimum_proof="unit durations, all loads exactly 60: Konig" if mode == "unit2" else None)
    return inst


# ---------------------------------------------------------------- edge cases

EDGE_CASES = {
    # name: (text, note)
    "edge_single": ("1 1 1\n1 0\n1 0\n1\n", "one request"),
    "edge_long_block": ("1 1 2\n1 2 0\n1 2 0\n8 3\n", "d=8 impossible under session, ok under day"),
    "edge_full_week": ("1 1 1\n1 0\n1 0\n60\n", "d=60 only under week"),
    "edge_too_long": ("1 1 1\n1 0\n1 0\n61\n", "d=61 never schedulable"),
    "edge_unqualified": ("2 2 3\n1 2 0\n2 3 0\n1 0\n1 2 0\n2 2 2\n", "subject 3 has no teacher"),
    "edge_idle_teacher": ("3 1 2\n1 2 0\n0\n1 0\n2 0\n4 4\n", "teacher 1 teaches nothing"),
    "edge_empty_class": ("1 3 1\n0\n1 0\n0\n1 0\n5\n", "classes 1 and 3 study nothing"),
    "edge_teacher_bottleneck": ("1 12 1\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n1 0\n6\n",
                                "12 classes share one teacher: at most 10 blocks of 6"),
    "edge_class_overload": ("3 1 12\n1 2 3 4 5 6 7 8 9 10 11 12 0\n1 2 3 4 0\n5 6 7 8 0\n9 10 11 12 0\n"
                            "6 6 6 6 6 6 6 6 6 6 6 6\n", "one class wants 72 periods"),
}
