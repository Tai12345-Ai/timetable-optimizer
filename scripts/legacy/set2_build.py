#!/usr/bin/env python3
"""Build data/legacy/set2_structured: instances, witnesses, reference optima / proven bounds.

Usage: python scripts/legacy/set2_build.py [--bound-time 15] [--workers 8]
Deterministic: the same command produces byte-identical instance files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from timetable.core import instance_text, parse_instance, solution_text, validate_solution  # noqa: E402
from timetable.bounds import best_bound, capacity_bound, exact_uniform  # noqa: E402
from timetable import generator_v2 as g  # noqa: E402

XML = ROOT / "data/external/extracted/XHSTT-2014A-f2f211e81586/XHSTT-2014A.xml"


def instances():
    for name, (text, note) in g.EDGE_CASES.items():
        inst = parse_instance(text, name)
        inst.metadata = g._meta(inst, "edge", note=note)
        yield inst, None
    for size, load in (("medium", 1.0), ("large", 1.2), ("xl", 1.0), ("xl", 1.3)):
        yield g.unit_instance(size, load, 0, slot=1), None
    for size, load in (("medium", 1.0), ("large", 1.2), ("xl", 1.1)):
        yield g.unit_instance(size, load, 0, slot=6), None
    for n, group, extra in ((10, 2, 0), (20, 4, 0), (20, 4, 5), (30, 5, 0), (50, 10, 0), (100, 20, 0)):
        yield g.tight_instance(n, group, 0, extra)
    for hid in ("Artificialhdtt4_XHSTT2014A", "Artificialhdtt5_XHSTT2014A", "Artificialhdtt6_XHSTT2014A",
                "Artificialhdtt7_XHSTT2014A", "Artificialhdtt8_XHSTT2014A"):
        for mode in ("unit2", "block2"):
            try:
                yield g.hdtt_instance(str(XML), hid, mode), None
            except ValueError as exc:
                print("skip", hid, mode, exc, flush=True)
    for size, loads in (("medium", (0.8, 1.0, 1.2)), ("large", (0.8, 1.0, 1.2)), ("xl", (1.0,))):
        for structure in g.STRUCTURES:
            for load in loads:
                yield g.sweep_instance(structure, size, load, 0), None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=ROOT / "data/legacy/set2_structured")
    ap.add_argument("--bound-time", type=float, default=15.0)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for inst, witness in instances():
        path = out / f"{inst.name}.txt"
        path.write_text(instance_text(inst), encoding="utf-8")
        meta = dict(inst.metadata)
        meta["file"] = path.name
        meta["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        reference = {}
        for policy in ("session", "day", "week"):
            began = time.perf_counter()
            if witness is not None and policy == "session":
                ref = {"bound": witness.objective, "optimum": witness.objective, "status": "PLANTED_WITNESS"}
            elif inst.n_requests > 400 and policy != "session":
                ref = {"bound": capacity_bound(inst, policy), "optimum": None, "status": "CAPACITY_ONLY"}
                exact = exact_uniform(inst, policy)
                if exact is not None:
                    ref = {"bound": exact.objective, "optimum": exact.objective, "status": "EXACT_FLOW"}
            else:
                ref = best_bound(inst, policy, args.bound_time, args.workers)
                ref = {k: ref[k] for k in ("bound", "optimum", "status")}
                if meta.get("known_optimum") is not None and policy == "session":
                    ref["optimum"] = meta["known_optimum"]
                    if ref["bound"] < ref["optimum"]:
                        raise AssertionError(f"{inst.name}: bound below planted optimum")
            ref["capacity_bound"] = capacity_bound(inst, policy)
            ref["seconds"] = round(time.perf_counter() - began, 3)
            reference[policy] = ref
        meta["reference"] = reference
        if witness is not None:
            wpath = out / f"{inst.name}.solution.txt"
            wpath.write_text(solution_text(inst, witness), encoding="utf-8")
            assert not validate_solution(inst, witness, "session")
            meta["witness"] = wpath.name
        exact = exact_uniform(inst, "session")
        if exact is not None:
            assert not validate_solution(inst, exact, "session")
            wpath = out / f"{inst.name}.solution.txt"
            wpath.write_text(solution_text(inst, exact), encoding="utf-8")
            meta["witness"] = wpath.name
        path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        manifest.append(meta)
        s = reference["session"]
        print(f"{inst.name:34s} T={inst.n_teachers:3d} N={inst.n_classes:3d} M={inst.n_subjects:3d} "
              f"L={inst.n_requests:5d} cap={s['capacity_bound']:5d} bound={s['bound']:5d} "
              f"opt={s['optimum']} {s['status']} {s['seconds']}s", flush=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(manifest)} instances to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
