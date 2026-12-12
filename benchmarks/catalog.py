"""The benchmark suite: six categories, each built as a ladder of levels (bac 1-4).

Category   Purpose                                     Optimum known?   Split
---------  ------------------------------------------  ---------------  -------------------
A_sanity   corner cases, every policy; correctness     yes (small)      sanity (not ranked)
B_exact    true gap: planted and uniform instances     yes, all         rep 0 tune, rep 1 test
C_structure one factor at a time around a base point   bound only*      rep 0 tune, rep 1-2 test
D_mixed    all six factors crossed (Graeco-Latin)      bound only*      rep 0 tune, rep 1 test
E_hard     extreme cases fixed before any run          some (planted)   test only
F_xhstt    derived from XHSTT (real schools + artificial) bound only*     ood (test only)

* small instances get a proven optimum when CP-SAT closes them during the
  build, or when a greedy solution meets the bound.

Levels. A level is a structural position, fixed before any solver run:
  B: 1 planted (packed, load ~0.8)  2 uniform durations / larger planted
     3 planted 100 % load, N 20-40  4 planted 100 % load, N 60-80
  C: index of the factor value along its ladder (see LADDERS)
  D: size S, M, L, XL = 1..4
  E: always 4
  F: by number of requests (<150, <300, <600, larger)
Whether difficulty grows with the level is checked afterwards with a neutral
baseline (Greedy), never with the methods being compared.

Split. "tune" instances are the only ones a method may be designed or tuned
on. "test" and "ood" are for reporting. Replicates differ only in the random
seed of the generator, so tune and test share a distribution; F_xhstt and
E_hard are out of the tuning distribution on purpose.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from timetable import generator_v2 as g2
from timetable.core import Instance, Solution, parse_instance

from benchmarks import factors as f

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ("A_sanity", "B_exact", "C_structure", "D_mixed", "E_hard", "F_xhstt")

# C ladders: (factor, values in ladder order). Level = 1-based position.
LADDERS = {
    "size": ("S", "M", "L", "XL"),
    "rho": f.RHOS,
    "tau": f.TAUS,
    "eligibility": ("flex", "normal", "scarce", "single"),
    "durations": ("short", "mixed", "long", "bimodal"),
    "spread": ("uniform", "hetero"),
}

# GF(4) multiplication by 2 and by 3: lines a*i + j (a = 1, 2, 3) give three
# mutually orthogonal Latin squares of order 4.
_MUL = {1: (0, 1, 2, 3), 2: (0, 2, 3, 1), 3: (0, 3, 1, 2)}

# E_hard: fixed before any run (combinations of the hardest factor levels).
HARD_FACTOR = (
    ("XL", 1.6, 2.5, "scarce", "bimodal", "hetero"),
    ("XL", 1.6, 1.5, "single", "long", "hetero"),
    ("L", 1.6, 1.5, "flex", "short", "hetero"),
    ("XL", 1.3, 2.5, "scarce", "long", "hetero"),
)
TIGHT_DURATIONS = {"all": (1, 2, 3, 4, 5, 6), "short": (1, 2, 3), "long": (2, 3, 4, 6)}


@dataclass
class Entry:
    instance: Instance
    category: str
    subfamily: str
    level: int
    split: str
    witness: Solution | None = None
    info: dict = field(default_factory=dict)


def _factor(config: dict, name: str) -> Instance:
    inst = f.factor_instance(config["size"], config["rho"], config["tau"], config["eligibility"],
                             config["durations"], config["spread"], config["replicate"], name=name)
    problems = f.check_factors(inst)
    if problems:
        raise ValueError(f"{name}: {problems}")
    return inst


# ------------------------------------------------------------------ A sanity

def category_a():
    for name, (text, note) in g2.EDGE_CASES.items():
        inst = parse_instance(text, "A_" + name.removeprefix("edge_"))
        yield Entry(inst, "A_sanity", "edge", 1, "sanity", info={"note": note})
    # Largest legal size: T = N = M = 100, 6000 unit requests, optimum 6000.
    subjects = tuple(range(100))
    inst = Instance(100, 100, 100, (subjects,) * 100, tuple((m,) for m in subjects), (1,) * 100,
                    name="A_max_size")
    yield Entry(inst, "A_sanity", "scale", 1, "sanity", info={"note": "T=N=M=100, unit durations"})


# ------------------------------------------------------------------ B exact

def _tight(n: int, group: int, durations: str, rep: int, level: int, split: str):
    inst, witness = g2.tight_instance(n, group, rep, 0, durations_allowed=TIGHT_DURATIONS[durations])
    inst.name = f"B_tight_n{n}_{durations}_s{rep}"
    return Entry(inst, "B_exact", "planted_tight", level, split, witness,
                 {"config": {"n": n, "group": group, "durations": durations, "replicate": rep}})


def category_b():
    for rep, split in ((0, "tune"), (1, "test")):
        for size in ("S", "M"):
            for durations in ("mixed", "bimodal"):
                inst, witness = f.planted_random(size, durations, rep, rho=1.4, tau=1.5)
                inst.name = f"B_packed_{size}_{durations}_s{rep}"
                yield Entry(inst, "B_exact", "planted_packed", 1, split, witness)
        for durations in ("short", "long"):
            inst, witness = f.planted_random("L", durations, rep, rho=1.4, tau=1.5)
            inst.name = f"B_packed_L_{durations}_s{rep}"
            yield Entry(inst, "B_exact", "planted_packed", 2, split, witness)
        for n, group in ((20, 4), (40, 8)):
            for durations in TIGHT_DURATIONS:
                yield _tight(n, group, durations, rep, 3, split)
        for n, group in ((60, 10), (80, 16)):
            for durations in TIGHT_DURATIONS:
                yield _tight(n, group, durations, rep, 4, split)
    # Uniform durations: solved exactly by max flow; HYB has this as phase 0,
    # so these are reported separately ("uniform" flag), test split only.
    for size, load, slot in (("medium", 1.0, 1), ("large", 1.2, 1), ("medium", 1.0, 6), ("large", 1.2, 6)):
        inst = g2.unit_instance(size, load, 0, slot=slot)
        inst.name = f"B_uniform_d{slot}_{size}_r{round(load * 100):03d}"
        yield Entry(inst, "B_exact", "uniform", 2, "test", info={"uniform": True})


# ------------------------------------------------------------------ C structure

def category_c():
    base = dict(f.BASE)
    configs = [("base", base["size"], base)]
    for factor, values in LADDERS.items():
        for value in values:
            if value == base[factor]:
                continue
            configs.append((factor, value, {**base, factor: value}))
    for rep in (0, 1, 2):
        for factor, value, config in configs:
            config = {**config, "replicate": rep}
            label = "base" if factor == "base" else f"{factor}-{value}"
            name = f"C_{label}_s{rep}".replace(".", "")
            ladder_factor = None if factor == "base" else factor
            level = LADDERS[factor].index(value) + 1 if ladder_factor else LADDERS["size"].index("M") + 1
            inst = _factor(config, name)
            yield Entry(inst, "C_structure", f"ladder_{factor}", level, "tune" if rep == 0 else "test",
                        info={"config": config, "ladder": factor})


# ------------------------------------------------------------------ D mixed

def d_cells():
    """16 cells: rows = size, columns = eligibility, three orthogonal squares."""
    sizes, eligs = LADDERS["size"], LADDERS["eligibility"]
    durations = LADDERS["durations"]
    cells = []
    for i in range(4):
        for j in range(4):
            cells.append({"size": sizes[i], "eligibility": eligs[j],
                          "rho": f.RHOS[_MUL[1][i] ^ j], "tau": f.TAUS[_MUL[2][i] ^ j],
                          "durations": durations[_MUL[3][i] ^ j]})
    return cells


def category_d():
    for rep, split in ((0, "tune"), (1, "test")):
        for k, cell in enumerate(d_cells()):
            for spread in ("uniform", "hetero"):
                config = {**cell, "spread": spread, "replicate": rep}
                inst = _factor(config, f"D_c{k:02d}_{spread}_s{rep}")
                yield Entry(inst, "D_mixed", "graeco_latin", LADDERS["size"].index(cell["size"]) + 1, split,
                            info={"config": config, "cell": k})


# ------------------------------------------------------------------ E hard

def category_e():
    for k, (size, rho, tau, elig, durations, spread) in enumerate(HARD_FACTOR):
        for rep in (0, 1):
            config = {"size": size, "rho": rho, "tau": tau, "eligibility": elig,
                      "durations": durations, "spread": spread, "replicate": rep}
            inst = _factor(config, f"E_h{k + 1}_{size}_{elig}_{durations}_s{rep}")
            yield Entry(inst, "E_hard", "extreme_factor", 4, "test", info={"config": config})
    for n, group, durations, rep in ((100, 20, "all", 0), (100, 20, "short", 0), (100, 20, "long", 0),
                                     (80, 16, "all", 2)):
        entry = _tight(n, group, durations, rep, 4, "test")
        entry.category, entry.subfamily = "E_hard", "extreme_planted"
        entry.instance.name = entry.instance.name.replace("B_", "E_")
        yield entry


# ------------------------------------------------------------------ F xhstt
#
# Source: ALL_INSTANCES (University of Twente HSTT archive, version 16 Nov 2022,
# "all latest versions of the contributed instances", 48 datasets). Every file
# is reviewed with the same rules; ``xhstt_review`` records the decision and
# the reason for each one (written to data/suite/F_xhstt/source_review.json).
#
# Rules
#   R1  at least 90 % of the events name exactly one class and one teacher
#       (events with joint classes, several teachers or no class are dropped,
#       and a school that would lose more than 10 % of them is not used)
#   R2  the original week has at most 60 periods (the Topic 8 week); longer
#       weeks cannot be mapped without compressing the timetable
#   R3  after conversion T, N, M <= 100 (Topic 8 limits)
# Variants per accepted school (first that fits in each row):
#   base      native            | native_pool3
#   loaded    full | full_pool3 | stretch2 | stretch2_pool3
#   choice    pool3 version of "loaded" when "loaded" has fixed teachers
# ``full`` repeats each class's lessons until class or teacher reaches 60
# periods, ``stretch2`` doubles every duration, ``pool3`` puts teachers in
# INVENTED groups of three (teacher choice). Artificial instances (hdtt,
# Abramson) are kept apart as subfamily "artificial".

XHSTT_ALL = next((ROOT / "data/external/extracted").glob("ALL_INSTANCES-*"), None)
MIN_USABLE = 0.90
SHORT_NAMES = {**{f"BrazilInstance{k}": f"brazil{k}" for k in range(1, 8)},
               "FinlandHighSchool": "finland_high", "FinlandSecondarySchool": "finland_secondary",
               "FinlandSecondarySchool2": "finland_secondary2", "FinlandCollege": "finland_college",
               "FinlandElementarySchool": "finland_elementary",
               "GreeceWesternGreeceUniversityInstance3": "greece_wgu3",
               "GreeceWesternGreeceUniversityInstance5": "greece_wgu5",
               "ArtificialAbramson15": "abramson15", "ArtificialSudoku4x4": "sudoku4x4"}


def _short(stem: str) -> str:
    if stem in SHORT_NAMES:
        return SHORT_NAMES[stem]
    out = "".join("_" + ch.lower() if ch.isupper() else ch for ch in stem).strip("_")
    return out.replace("instance", "").replace("__", "_").replace("greece_western_greece_university", "greece_wgu")


def _lenient_lessons(root: ET.Element, instance_id: str) -> tuple[list[tuple[str, str, int]], int]:
    """Keep events with exactly one class and one teacher; drop the rest."""
    for inst in root.iter("Instance"):
        if inst.get("Id") != instance_id:
            continue
        kinds = {r.get("Id"): r.find("ResourceType").get("Reference")
                 for r in inst.find("Resources").findall("Resource")}
        lessons, total = [], 0
        for event in inst.find("Events").findall("Event"):
            total += 1
            found = defaultdict(list)
            resources = event.find("Resources")
            for r in (resources.findall("Resource") if resources is not None else []):
                if r.get("Reference"):
                    found[kinds[r.get("Reference")]].append(r.get("Reference"))
            if len(found["Class"]) == 1 and len(found["Teacher"]) == 1:
                lessons.append((found["Class"][0], found["Teacher"][0], int(event.findtext("Duration"))))
        return lessons, total
    raise KeyError(instance_id)


def _real_level(inst: Instance) -> int:
    n = inst.n_requests
    return 1 if n < 150 else 2 if n < 300 else 3 if n < 600 else 4


def _try(real, lessons, source_id, short, variant):
    try:
        return real.convert(lessons, source_id, short, variant)
    except ValueError:
        return None


def xhstt_review() -> list[dict]:
    """Decision for every file of ALL_INSTANCES, plus the converted instances."""
    from benchmarks import xhstt as real

    if XHSTT_ALL is None:
        raise FileNotFoundError("run: python scripts/fetch_external_data.py --dataset ALL_INSTANCES --extract")
    rows = []
    for path in sorted(XHSTT_ALL.glob("*.xml")):
        root = ET.parse(path).getroot()
        xml_inst = next(root.iter("Instance"))
        source_id = xml_inst.get("Id")
        times = len(xml_inst.find("Times").findall("Time"))
        lessons, total = _lenient_lessons(root, source_id)
        usable = len(lessons) / total if total else 0.0
        artificial = path.stem.startswith("Artificial")
        row = {"file": path.name, "id": source_id, "events": total, "usable_events": len(lessons),
               "usable_share": round(usable, 3), "periods": times,
               "subfamily": "artificial" if artificial else "real_school", "instances": []}
        if usable < MIN_USABLE:
            row.update(decision="excluded", reason=f"R1: only {100 * usable:.0f} % of events are one class + one teacher")
        elif times > 60:
            row.update(decision="excluded", reason=f"R2: original week has {times} periods (> 60)")
        else:
            short = _short(path.stem)
            if path.stem.startswith("ArtificialORLibrary-hdtt"):
                made = []
                for mode in ("block2", "unit2"):
                    try:
                        made.append((f"hdtt_{mode}", g2.hdtt_instance(str(path), source_id, mode)))
                    except ValueError:
                        pass
            else:
                base = _try(real, lessons, source_id, short, "native") or \
                    _try(real, lessons, source_id, short, "native_pool3")
                loaded = None
                for v in ("full", "full_pool3", "stretch2", "stretch2_pool3"):
                    loaded = _try(real, lessons, source_id, short, v)
                    if loaded is not None:
                        break
                made = [(None, inst) for inst in (base, loaded) if inst is not None]
                if loaded is not None and not loaded.name.endswith("_pool3"):
                    choice = _try(real, lessons, source_id, short, loaded.name.rsplit("_", 1)[-1] + "_pool3")
                    if choice is not None:
                        made.append((None, choice))
            if not made:
                row.update(decision="excluded", reason="R3: more than 100 subjects or teachers after conversion")
            else:
                row.update(decision="included", reason="R1-R3 met")
                for sub, inst in made:
                    meta = dict(inst.metadata)
                    if len(lessons) < total:
                        meta["changes"] = meta.get("changes", []) + [
                            f"events with joint classes, several teachers or no class dropped: "
                            f"kept {len(lessons)} of {total}"]
                    meta["source_archive"] = "XHSTT ALL_INSTANCES (version 16 Nov 2022)"
                    inst.name = "F_" + inst.name
                    row["instances"].append({"name": inst.name, "T": inst.n_teachers, "N": inst.n_classes,
                                             "M": inst.n_subjects, "L": inst.n_requests,
                                             "_instance": inst, "_meta": meta, "_sub": sub})
        rows.append(row)
    return rows


def category_f():
    for row in xhstt_review():
        for item in row["instances"]:
            inst = item["_instance"]
            subfamily = item["_sub"] or row["subfamily"]
            uniform = len(set(inst.durations)) == 1
            yield Entry(inst, "F_xhstt", subfamily, _real_level(inst), "ood",
                        info={"source": item["_meta"], "uniform": uniform, "xhstt_file": row["file"]})


BUILDERS = {"A_sanity": category_a, "B_exact": category_b, "C_structure": category_c,
            "D_mixed": category_d, "E_hard": category_e, "F_xhstt": category_f}


def entries(category: str):
    yield from BUILDERS[category]()


def balance(category: str) -> dict:
    """Count of every factor level within one category (for the balance table)."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for e in entries(category):
        config = e.info.get("config") or {}
        for factor in f.FACTORS:
            if factor in config:
                counts[factor][str(config[factor])] += 1
        counts["level"][e.level] += 1
        counts["split"][e.split] += 1
    return {k: dict(v) for k, v in counts.items()}
