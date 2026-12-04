#!/usr/bin/env python3
"""Build data/benchmark_real: Topic 8 instances derived from real school data.

Source: XHSTT-2014 (University of Twente HSTT archive), three Brazilian and two
Finnish schools. Every lesson of these five datasets names exactly one class and
one teacher. Datasets that need more than 100 subjects after conversion, or that
rely on joint classes / lessons without a class, are not converted.

Mapping (same for every variant)
  class, teacher   kept
  lesson (event)   one class-subject request = one contiguous block of its
                   duration (XHSTT may split an event; here it is never split)
  subject          synthetic id for (teacher, duration, k-th such lesson of a
                   class), because Topic 8 allows each subject once per class
  dropped          soft constraints, spread rules, teacher unavailability,
                   rooms, the original 25/35-period week

Variants
  native    lessons unchanged (class load about 25 of 60 periods)
  x2        every lesson twice                                    (Brazil)
  full      lessons of a class repeated until the class has 60 periods or the
            teacher is full                                       (Brazil)
  stretch2  every duration doubled                                (Finland)
  *_pool3   additionally, teachers are put in random groups of three and any
            member may teach the group's lessons. THE GROUPS ARE INVENTED; the
            source data fixes one teacher per lesson.

These are derived instances. They are not XHSTT results and cannot be compared
with published XHSTT costs.

Usage: python scripts/build_benchmark_real.py [--bound-time 10] [--workers 8]
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from timetable.core import HORIZON, Instance, instance_text  # noqa: E402
from timetable.bounds import best_bound, capacity_bound  # noqa: E402
from timetable import generator_v2 as g  # noqa: E402

XML = ROOT / "data/external/extracted/XHSTT-2014-b8ab5d4fcea1/XHSTT-2014.xml"
SOURCES = {
    # XHSTT id: (short name, variants)
    "BR-SA-00": ("brazil2", ("native", "x2", "full", "full_pool3")),
    "BR-SM-00": ("brazil4", ("native", "x2", "full", "full_pool3")),
    "BR-SN-00": ("brazil6", ("native", "x2", "full", "full_pool3")),
    "FI-WP-06": ("finland_high", ("native", "stretch2", "stretch2_pool3")),
    "FI-MP-06": ("finland_secondary", ("native", "stretch2", "stretch2_pool3")),
}


def read_lessons(root: ET.Element, instance_id: str) -> list[tuple[str, str, int]]:
    """(class, teacher, duration) per event; refuses anything it cannot map."""
    for inst in root.iter("Instance"):
        if inst.get("Id") != instance_id:
            continue
        kinds = {r.get("Id"): r.find("ResourceType").get("Reference")
                 for r in inst.find("Resources").findall("Resource")}
        lessons = []
        for event in inst.find("Events").findall("Event"):
            found = defaultdict(list)
            resources = event.find("Resources")
            for r in (resources.findall("Resource") if resources is not None else []):
                if r.get("Reference"):
                    found[kinds[r.get("Reference")]].append(r.get("Reference"))
            if len(found["Class"]) != 1 or len(found["Teacher"]) != 1:
                raise ValueError(f"{instance_id}/{event.get('Id')}: needs exactly one class and one teacher")
            lessons.append((found["Class"][0], found["Teacher"][0], int(event.findtext("Duration"))))
        return lessons
    raise KeyError(instance_id)


def fill_week(lessons: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """Repeat each class's own lessons, round robin, while class and teacher fit 60."""
    result = list(lessons)
    class_load, teacher_load = Counter(), Counter()
    own = defaultdict(list)
    for c, t, d in lessons:
        class_load[c] += d
        teacher_load[t] += d
        own[c].append((c, t, d))
    cursor = Counter()
    progress = True
    while progress:
        progress = False
        for c in sorted(own):
            rows = own[c]
            for step in range(len(rows)):
                j = (cursor[c] + step) % len(rows)
                _, t, d = rows[j]
                if class_load[c] + d <= HORIZON and teacher_load[t] + d <= HORIZON:
                    result.append(rows[j])
                    class_load[c] += d
                    teacher_load[t] += d
                    cursor[c] = j + 1
                    progress = True
                    break
    return result


def convert(lessons: list[tuple[str, str, int]], source_id: str, short: str, variant: str) -> Instance:
    base, _, pool = variant.partition("_")
    if base == "native":
        items = list(lessons)
    elif base == "x2":
        items = list(lessons) * 2
    elif base == "full":
        items = fill_week(lessons)
    elif base == "stretch2":
        items = [(c, t, 2 * d) for c, t, d in lessons]
    else:
        raise ValueError(variant)
    classes = sorted({c for c, _, _ in items})
    teachers = sorted({t for _, t, _ in items})
    if pool:
        size = int(pool.removeprefix("pool"))
        order = list(teachers)
        random.Random(f"{source_id}-{variant}").shuffle(order)
        group_of = {t: i // size for i, t in enumerate(order)}
    else:
        group_of = {t: i for i, t in enumerate(teachers)}
    members = defaultdict(list)
    for t in teachers:
        members[group_of[t]].append(t)
    subject_ids: dict[tuple[int, int, int], int] = {}
    used = Counter()
    class_subjects = defaultdict(list)
    for c, t, d in items:
        key0 = (c, group_of[t], d)
        key = (group_of[t], d, used[key0])
        used[key0] += 1
        if key not in subject_ids:
            subject_ids[key] = len(subject_ids)
        class_subjects[c].append(subject_ids[key])
    durations = [0] * len(subject_ids)
    teacher_subjects = {t: set() for t in teachers}
    for (group, d, _), sid in subject_ids.items():
        durations[sid] = d
        for t in members[group]:
            teacher_subjects[t].add(sid)
    inst = Instance(len(teachers), len(classes), len(subject_ids),
                    [tuple(sorted(class_subjects[c])) for c in classes],
                    [tuple(sorted(teacher_subjects[t])) for t in teachers],
                    durations, name=f"{short}_{variant}")
    changes = ["soft constraints, spread rules, unavailability and rooms dropped",
               "original week replaced by the Topic 8 week of 60 periods",
               "each event kept as one contiguous block"]
    changes += {"native": [], "x2": ["every lesson duplicated"],
                "full": ["lessons repeated until class or teacher reaches 60 periods"],
                "stretch2": ["every duration doubled"]}[base]
    if pool:
        changes.append("teacher groups of three are INVENTED to create teacher choice")
    inst.metadata = g._meta(inst, f"real_{variant}", xhstt_id=source_id, variant=variant,
                            derived_from_XHSTT_not_official=True, changes=changes, known_optimum=None)
    inst.metadata["source"] = "derived_from_XHSTT-2014"
    return inst


def instances():
    root = ET.parse(XML).getroot()
    for source_id, (short, variants) in SOURCES.items():
        lessons = read_lessons(root, source_id)
        for variant in variants:
            yield convert(lessons, source_id, short, variant)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=ROOT / "data/benchmark_real")
    ap.add_argument("--bound-time", type=float, default=10.0)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for inst in instances():
        path = out / f"{inst.name}.txt"
        path.write_text(instance_text(inst), encoding="utf-8")
        meta = dict(inst.metadata, file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        reference = {}
        for policy in ("session", "day", "week"):
            began = time.perf_counter()
            ref = best_bound(inst, policy, args.bound_time, args.workers)
            ref = {k: ref[k] for k in ("bound", "optimum", "status")}
            ref["capacity_bound"] = capacity_bound(inst, policy)
            ref["seconds"] = round(time.perf_counter() - began, 3)
            reference[policy] = ref
        meta["reference"] = reference
        path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        manifest.append(meta)
        s, f = reference["session"], meta["features"]
        print(f"{inst.name:34s} T={inst.n_teachers:3d} N={inst.n_classes:3d} M={inst.n_subjects:3d} "
              f"L={inst.n_requests:4d} load={f['class_load_mean']:.2f}/{f['class_load_max']:.2f} "
              f"bound={s['bound']:4d} opt={s['optimum']} {s['status']}", flush=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(manifest)} instances to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
