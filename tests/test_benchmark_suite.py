"""Checks on the benchmark suite generator (benchmarks/)."""
from __future__ import annotations

from collections import Counter
import itertools
import unittest

from timetable.core import instance_text, validate_solution

from benchmarks import catalog
from benchmarks import factors as f


class FactorGeneratorTests(unittest.TestCase):
    def test_deterministic(self):
        a = f.factor_instance("M", 1.3, 1.5, "scarce", "bimodal", "hetero", 1)
        b = f.factor_instance("M", 1.3, 1.5, "scarce", "bimodal", "hetero", 1)
        self.assertEqual(instance_text(a), instance_text(b))

    def test_replicates_differ(self):
        a = f.factor_instance("M", 1.0, 1.0, "normal", "mixed", "uniform", 0)
        b = f.factor_instance("M", 1.0, 1.0, "normal", "mixed", "uniform", 1)
        self.assertNotEqual(instance_text(a), instance_text(b))

    def test_every_factor_combination_meets_its_nominal_loads(self):
        for combo in itertools.product(f.SIZES, f.RHOS, f.TAUS, f.ELIGIBILITY, f.DURATIONS, f.SPREADS):
            inst = f.factor_instance(*combo[:3], combo[3], combo[4], combo[5], 0)
            self.assertEqual([], f.check_factors(inst), inst.name)

    def test_eligibility_regimes(self):
        single = f.factor_instance("L", 1.0, 1.0, "single", "mixed", "uniform", 0)
        flex = f.factor_instance("L", 1.0, 1.0, "flex", "mixed", "uniform", 0)
        self.assertEqual(1.0, single.metadata["features"]["single_teacher_share"])
        self.assertGreaterEqual(flex.metadata["features"]["eligible_teachers_mean"], 3.0)

    def test_planted_witness_schedules_every_request(self):
        inst, witness = f.planted_random("S", "bimodal", 0)
        self.assertEqual([], validate_solution(inst, witness, "session"))
        self.assertEqual(inst.n_requests, witness.objective)


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = {c: list(catalog.entries(c)) for c in catalog.CATEGORIES}

    def test_names_unique(self):
        names = [e.instance.name for es in self.entries.values() for e in es]
        self.assertEqual(len(names), len(set(names)))

    def test_levels_and_splits(self):
        for category, es in self.entries.items():
            for e in es:
                self.assertIn(e.level, (1, 2, 3, 4), e.instance.name)
                self.assertIn(e.split, ("sanity", "tune", "test", "ood"), e.instance.name)
        self.assertTrue(all(e.split == "test" for e in self.entries["E_hard"]))
        self.assertTrue(all(e.split == "ood" for e in self.entries["F_xhstt"]))

    def test_tune_and_test_never_share_an_instance(self):
        texts = {}
        for es in self.entries.values():
            for e in es:
                texts.setdefault(instance_text(e.instance), set()).add(e.split)
        for splits in texts.values():
            self.assertFalse({"tune", "test"} <= splits)

    def test_every_xhstt_file_has_a_decision(self):
        rows = catalog.xhstt_review()
        self.assertEqual(len(list(catalog.XHSTT_ALL.glob("*.xml"))), len(rows))
        for row in rows:
            self.assertIn(row["decision"], ("included", "excluded"), row["file"])
            if row["decision"] == "included":
                self.assertGreaterEqual(row["usable_share"], catalog.MIN_USABLE, row["file"])
                self.assertLessEqual(row["periods"], 60, row["file"])
                self.assertTrue(row["instances"], row["file"])

    def test_mixed_design_is_pairwise_balanced(self):
        configs = [e.info["config"] for e in self.entries["D_mixed"]]
        for a, b in itertools.combinations(f.FACTORS, 2):
            counts = Counter((c[a], c[b]) for c in configs)
            observed = [counts[x, y] for x in f.FACTORS[a] for y in f.FACTORS[b]]
            self.assertEqual(min(observed), max(observed), f"{a} x {b}")

    def test_mixed_split_is_balanced(self):
        splits = Counter(e.split for e in self.entries["D_mixed"])
        self.assertEqual(splits["tune"], splits["test"])

    def test_planted_witnesses_are_valid(self):
        for category in ("B_exact", "E_hard"):
            for e in self.entries[category]:
                if e.witness is not None:
                    self.assertEqual([], validate_solution(e.instance, e.witness, "session"), e.instance.name)
                    self.assertEqual(e.instance.n_requests, e.witness.objective)


if __name__ == "__main__":
    unittest.main()
