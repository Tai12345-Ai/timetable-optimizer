"""Checks for the instances derived from XHSTT-2014 school data."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_benchmark_real as real  # noqa: E402
from timetable.core import instance_text, load_instance  # noqa: E402

DATA = ROOT / "data/benchmark_real"
pytestmark = pytest.mark.skipif(not real.XML.exists(), reason="XHSTT-2014 archive not downloaded")


@pytest.fixture(scope="module")
def xml_root():
    return ET.parse(real.XML).getroot()


def loads(inst):
    return [sum(inst.durations[m] for m in row) for row in inst.class_subjects]


@pytest.mark.parametrize("source_id", list(real.SOURCES))
def test_native_conversion_keeps_class_and_teacher_workloads(xml_root, source_id):
    lessons = real.read_lessons(xml_root, source_id)
    inst = real.convert(lessons, source_id, "x", "native")
    classes, teachers = Counter(), Counter()
    for c, t, d in lessons:
        classes[c] += d
        teachers[t] += d
    assert inst.n_requests == len(lessons)
    assert sorted(loads(inst)) == sorted(classes.values())
    # fixed teachers: every subject has exactly one, so workloads are determined
    assert all(len(r.eligible_teachers) == 1 for r in inst.requests)
    got = Counter()
    for r in inst.requests:
        got[r.eligible_teachers[0]] += r.duration
    assert sorted(got.values()) == sorted(teachers.values())


@pytest.mark.parametrize("source_id", ["BR-SA-00", "BR-SM-00", "BR-SN-00"])
def test_full_variant_fills_without_exceeding_the_week(xml_root, source_id):
    lessons = real.read_lessons(xml_root, source_id)
    filled = real.fill_week(lessons)
    assert filled[:len(lessons)] == lessons
    assert set(filled) == set(lessons)
    classes, teachers = Counter(), Counter()
    for c, t, d in filled:
        classes[c] += d
        teachers[t] += d
    assert max(classes.values()) <= 60 and max(teachers.values()) <= 60
    # nothing more fits
    assert all(classes[c] + d > 60 or teachers[t] + d > 60 for c, t, d in lessons)


@pytest.mark.parametrize("source_id,variant", [("BR-SM-00", "full"), ("FI-WP-06", "stretch2")])
def test_teacher_pool_only_adds_choice(xml_root, source_id, variant):
    lessons = real.read_lessons(xml_root, source_id)
    fixed = real.convert(lessons, source_id, "x", variant)
    pooled = real.convert(lessons, source_id, "x", variant + "_pool3")
    assert pooled.n_requests == fixed.n_requests
    assert sorted(loads(pooled)) == sorted(loads(fixed))
    assert all(1 <= len(r.eligible_teachers) <= 3 for r in pooled.requests)
    assert any(len(r.eligible_teachers) == 3 for r in pooled.requests)


def test_files_on_disk_match_a_fresh_build():
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    built = {inst.name: inst for inst in real.instances()}
    assert [m["file"] for m in manifest] == [f"{name}.txt" for name in built]
    for meta in manifest:
        path = DATA / meta["file"]
        inst = load_instance(path)
        assert path.read_text(encoding="utf-8") == instance_text(built[inst.name])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["sha256"]
        assert meta["derived_from_XHSTT_not_official"] is True
        assert meta["reference"]["session"]["bound"] <= inst.n_requests
