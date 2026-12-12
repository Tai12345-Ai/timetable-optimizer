"""Validate the persisted maximal-size witness, without running any solver."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

from timetable.core import load_instance, parse_solution, validate_solution


class MaximalStressWitnessTests(unittest.TestCase):
    def test_persisted_input_witness_and_checksums(self) -> None:
        directory = Path(__file__).resolve().parents[1] / "data" / "legacy" / "set1_stress"
        input_path = directory / "max_size_sparse.txt"
        metadata = json.loads(input_path.with_suffix(".meta.json").read_text(encoding="utf-8"))
        instance = load_instance(input_path)
        witness_path = directory / metadata["witness"]
        witness = parse_solution(witness_path.read_text(encoding="utf-8"), instance)
        self.assertEqual((100, 100, 100), (instance.n_teachers, instance.n_classes, instance.n_subjects))
        self.assertEqual(10_000, instance.n_requests)
        self.assertTrue(all(row == tuple(range(100)) for row in instance.class_subjects))
        self.assertTrue(all(row == (t,) for t, row in enumerate(instance.teacher_subjects)))
        self.assertEqual((1,) * 100, instance.durations)
        self.assertEqual(6000, witness.objective)
        self.assertEqual(6000, metadata["known_optimum"])
        self.assertEqual([], validate_solution(instance, witness, "session"))
        self.assertEqual("synthetic_topic8", metadata["source"])
        self.assertFalse(metadata["external_benchmark"])
        self.assertEqual(metadata["sha256"], hashlib.sha256(input_path.read_bytes()).hexdigest())
        self.assertEqual(metadata["witness_sha256"], hashlib.sha256(witness_path.read_bytes()).hexdigest())
        # An independent class capacity argument bounds every possible answer.
        self.assertEqual(instance.n_classes * 60, witness.objective)


if __name__ == "__main__":
    unittest.main()
