"""Factor-controlled instance generator for the benchmark suite.

Every synthetic instance of categories C (structure), D (mixed) and E (hard),
and the fragmented planted instances of category B, come from one generator
with six independently controlled factors:

  size          number of classes N (M = 100 subjects for every size, so a
                class can always reach its load even with short blocks)
                S (N10)  M (N25)  L (N40)  XL (N55)
  rho           class load: mean requested periods per class / 60
                0.8  1.0  1.3  1.6
  tau           teacher load: total requested periods / (60 * T)
                0.9 (slack)  1.0  1.5  2.5 (severe teacher shortage)
                T is derived from tau, not from size
  eligibility   how many teachers may teach a subject
                flex (3-6)  normal (1-3)  scarce (a third of the subjects
                belong to a few specialists)  single (exactly one, as in
                real school data)
  durations     block-length profile over 1..6 periods
                short  mixed  long  bimodal (1-2 periods or 5-6 periods)
  spread        spread of class loads around rho
                uniform (x0.85..1.15)  hetero (x0.5..1.5)

Why T is derived from tau: in benchmark v2 the teacher count was fixed per
size, so teacher overload grew as size shrank (medium instances had teacher
load 1.27-1.87 even at class load 0.8). Size and teacher pressure were
confounded. Here they are separate factors.

Sizes stop at N=55 so that T <= 100 for every (rho, tau) pair: the hardest
pair, rho=1.6 with tau=0.9, needs T = 55*1.6/0.9 = 98 teachers. Larger
instances (N=80-100) live in categories B and E, which do not cross all
factors. The tau range reaches 2.5 because the old suites contained severe
teacher shortage (v2 teacherbound: 3.1-6.0, v1: up to 4.2) and that region
separates methods strongly; the rho range reaches 1.6 for the same reason
(v1 overload: up to 1.7).

The generator records the achieved factor values; ``check_factors`` rejects
an instance whose achieved class load or teacher load misses its nominal
level by more than 10 %, so a nominal level is never reported for an
instance that does not have it (v2 short_medium_r120 had load 1.03, not 1.2).
"""
from __future__ import annotations

from collections import Counter
import random
import statistics

from timetable.core import Instance, Schedule, Solution, validate_solution

SIZES = {"S": (10, 100), "M": (25, 100), "L": (40, 100), "XL": (55, 100)}
RHOS = (0.8, 1.0, 1.3, 1.6)
TAUS = (0.9, 1.0, 1.5, 2.5)
ELIGIBILITY = ("flex", "normal", "scarce", "single")
DURATIONS = {
    "short": (5, 4, 1, 0, 0, 0),
    "mixed": (1, 2, 3, 3, 2, 1),
    "long": (1, 1, 1, 3, 3, 3),
    "bimodal": (3, 1, 0, 0, 1, 3),
}
SPREADS = {"uniform": (0.85, 1.15), "hetero": (0.5, 1.5)}
BASE = {"size": "M", "rho": 1.0, "tau": 1.0, "eligibility": "normal", "durations": "mixed",
        "spread": "uniform"}
FACTORS = {"size": tuple(SIZES), "rho": RHOS, "tau": TAUS, "eligibility": ELIGIBILITY,
           "durations": tuple(DURATIONS), "spread": tuple(SPREADS)}
TOLERANCE = 0.10


def features(instance: Instance) -> dict:
    """Instance-space features, computed from the instance alone."""
    loads = [sum(instance.durations[m] for m in row) for row in instance.class_subjects]
    used = Counter(m for row in instance.class_subjects for m in row)
    elig = [len(instance.eligible_teachers[m]) for m in used]
    demand = sum(loads)
    req_durations = [instance.durations[m] for row in instance.class_subjects for m in row]
    return {
        "T": instance.n_teachers, "N": instance.n_classes, "M": instance.n_subjects,
        "L": instance.n_requests,
        "class_load_mean": demand / max(1, len(loads)) / 60,
        "class_load_cv": (statistics.pstdev(loads) / statistics.mean(loads)) if loads and statistics.mean(loads) else 0.0,
        "class_load_max": max(loads, default=0) / 60,
        "teacher_load": demand / max(1, 60 * instance.n_teachers),
        "eligible_teachers_mean": statistics.mean(elig) if elig else 0.0,
        "single_teacher_share": (sum(1 for e in elig if e == 1) / len(elig)) if elig else 0.0,
        "duration_mean": statistics.mean(req_durations) if req_durations else 0.0,
        "duration_cv": (statistics.pstdev(req_durations) / statistics.mean(req_durations))
        if req_durations else 0.0,
        "duration_hist": {str(k): v for k, v in sorted(Counter(req_durations).items())},
    }


def factor_instance(size: str, rho: float, tau: float, eligibility: str, durations: str,
                    spread: str, replicate: int, name: str | None = None) -> Instance:
    key = f"factor|{size}|{rho}|{tau}|{eligibility}|{durations}|{spread}|{replicate}"
    rng = random.Random(key)
    n, m = SIZES[size]
    lengths = tuple(rng.choices(range(1, 7), weights=DURATIONS[durations], k=m))
    scarce = set(range(m // 3)) if eligibility == "scarce" else set()

    # Classes: add subjects in random order while that brings the load closer
    # to the class target (no systematic overshoot).
    # Stratified multipliers (evenly spaced, shuffled): their mean is exactly 1,
    # so the achieved class load does not drift on small N.
    lo, hi = SPREADS[spread]
    multipliers = [lo + (hi - lo) * (i + 0.5) / n for i in range(n)]
    rng.shuffle(multipliers)
    classes = []
    for multiplier in multipliers:
        target = 60 * rho * multiplier
        order = list(range(m))
        rng.shuffle(order)
        if scarce:                         # about half the classes need specialists first
            if rng.random() < 0.5:
                order.sort(key=lambda s: s not in scarce)
        chosen, total = [], 0
        for subject in order:
            d = lengths[subject]
            if abs(total + d - target) < abs(total - target):
                chosen.append(subject)
                total += d
        classes.append(tuple(sorted(chosen)))
    demand = sum(lengths[s] for row in classes for s in row)
    t = max(2, min(100, round(demand / (60 * tau))))

    teacher_subjects = [set() for _ in range(t)]
    specialists = list(range(max(1, t // 5)))
    used = sorted({s for row in classes for s in row})
    single_owner = {}
    if eligibility == "single":
        # Deal the used subjects round-robin first, so every teacher owns one
        # and no subject needs a second teacher to keep a teacher busy.
        dealt = list(used)
        rng.shuffle(dealt)
        single_owner = {s: (i if i < t else rng.randrange(t)) for i, s in enumerate(dealt)}
    for subject in range(m):
        if subject in scarce:
            teachers = [rng.choice(specialists)]
        elif eligibility == "flex":
            teachers = rng.sample(range(t), min(t, rng.randint(3, 6)))
        elif eligibility == "single":
            teachers = [single_owner.get(subject, rng.randrange(t))]
        else:                              # normal, and the non-scarce part of scarce
            teachers = rng.sample(range(t), min(t, rng.randint(1, 3)))
        for teacher in teachers:
            teacher_subjects[teacher].add(subject)
    for teacher in range(t):               # nobody idle: give an idle teacher a used subject
        if not teacher_subjects[teacher]:
            teacher_subjects[teacher].add(rng.choice(used))

    config = {"size": size, "rho": rho, "tau": tau, "eligibility": eligibility,
              "durations": durations, "spread": spread, "replicate": replicate}
    inst = Instance(t, n, m, classes, [tuple(sorted(s)) for s in teacher_subjects], lengths,
                    name=name or _default_name(config))
    inst.metadata = {"config": config, "features": features(inst)}
    return inst


def _default_name(config: dict) -> str:
    return ("f_{size}_r{r:03d}_t{t:03d}_{eligibility}_{durations}_{spread}_s{replicate}"
            .format(r=round(config["rho"] * 100), t=round(config["tau"] * 100), **config))


def check_factors(inst: Instance) -> list[str]:
    """Problems with the achieved factor values (empty list = instance accepted)."""
    config, feats = inst.metadata["config"], inst.metadata["features"]
    problems = []
    if abs(feats["class_load_mean"] - config["rho"]) > TOLERANCE * config["rho"]:
        problems.append(f"class load {feats['class_load_mean']:.3f} vs nominal {config['rho']}")
    if abs(feats["teacher_load"] - config["tau"]) > TOLERANCE * config["tau"]:
        problems.append(f"teacher load {feats['teacher_load']:.3f} vs nominal {config['tau']}")
    return problems


def planted_random(size: str, durations: str, replicate: int, rho: float = 1.2, tau: float = 1.0,
                   eligibility: str = "normal", packed: bool = True) -> tuple[Instance, Solution]:
    """Known optimum by construction, with an irregular (non-pattern) structure.

    Start from an overloaded factor instance, place requests in random order at
    a random feasible (teacher, start), then keep only the requests that were
    placed. Every kept request is scheduled by that witness, so optimum = L.
    Random start times leave fragmented gaps, so constructive heuristics that
    pack left-to-right do not simply retrace the witness.
    """
    base = factor_instance(size, rho, tau, eligibility, durations, "uniform", replicate)
    rng = random.Random(f"planted-random|{size}|{durations}|{replicate}")
    partial = Schedule(base, "session")
    order = list(range(base.n_requests))
    rng.shuffle(order)
    for rid in order:
        options = list(partial.feasible_options(rid))
        if not options:
            continue
        if packed:
            # Prefer positions that touch existing blocks of the same class or
            # teacher (dense witness), then pick at random among the best three.
            r = base.requests[rid]
            cb = partial.class_busy[r.class_id]

            def contact(option, d=r.duration, cb=cb):
                teacher, start = option
                tb = partial.teacher_busy[teacher]
                edges = [start - 1, start + d]
                return sum(1 for h in edges if 0 <= h < 60 for mask in (cb, tb) if (mask >> h) & 1)
            rng.shuffle(options)
            options.sort(key=contact, reverse=True)
            options = options[:3]
        teacher, start = rng.choice(options)
        partial.place(rid, teacher, start)
    kept = [set() for _ in range(base.n_classes)]
    placed = {}
    for rid, a in partial.assignments.items():
        r = base.requests[rid]
        kept[r.class_id].add(r.subject_id)
        placed[r.class_id, r.subject_id] = a
    name = f"planted_{'packed' if packed else 'random'}_{size}_{durations}_s{replicate}"
    inst = Instance(base.n_teachers, base.n_classes, base.n_subjects,
                    [tuple(sorted(s)) for s in kept], base.teacher_subjects, base.durations, name=name)
    witness = Solution({r.id: placed[r.class_id, r.subject_id] for r in inst.requests},
                       "planted_witness", "OPTIMAL", bound=inst.n_requests)
    errors = validate_solution(inst, witness, "session")
    if errors or witness.objective != inst.n_requests:
        raise AssertionError(errors[:3])
    inst.metadata = {"config": {"size": size, "rho_before_planting": rho, "tau_before_planting": tau,
                                "eligibility": eligibility, "durations": durations,
                                "replicate": replicate},
                     "features": features(inst)}
    return inst, witness
