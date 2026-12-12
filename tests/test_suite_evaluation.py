"""Evaluation protocol on data/suite: job lists and the analysis statistics."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "suite"))

import analyze as an  # noqa: E402
import evaluate as ev  # noqa: E402


class JobListTests(unittest.TestCase):
    def test_main_covers_every_ranked_instance_and_method(self):
        jobs = ev.jobs_for("main", seeds=5)
        ranked = {m["name"] for m in ev.manifest() if m["split"] != "sanity"}
        self.assertEqual({j["instance"] for j in jobs}, ranked)
        per = Counter((j["instance"], j["method"]) for j in jobs)
        for (_, method), n in per.items():
            self.assertEqual(n, 5 if method in ev.STOCHASTIC else 1)
        self.assertEqual(len(set(map(ev.key, jobs))), len(jobs))

    def test_long_set_is_fixed_by_structure(self):
        names = {j["instance"] for j in ev.jobs_for("long", seeds=5)}
        for m in ev.manifest():
            expected = m["category"] == "E_hard" or (
                m["category"] in ("B_exact", "D_mixed") and m["level"] == 4 and m["split"] == "test")
            self.assertEqual(m["name"] in names, expected, m["name"])

    def test_policy_group_uses_day_and_week_on_d_test(self):
        jobs = ev.jobs_for("policy", seeds=5)
        self.assertEqual({j["policy"] for j in jobs}, {"day", "week"})
        self.assertTrue(all(j["category"] == "D_mixed" and j["split"] == "test" for j in jobs))


class StatisticsTests(unittest.TestCase):
    def test_chi2_tail_matches_tables(self):
        self.assertAlmostEqual(an.chi2_sf(15.507, 8), 0.05, places=3)
        self.assertAlmostEqual(an.chi2_sf(3.841, 1), 0.05, places=3)
        self.assertAlmostEqual(an.chi2_sf(9.488, 4), 0.05, places=3)

    def test_wilcoxon_direction_and_ties(self):
        rnd = random.Random(3)
        a = [rnd.random() for _ in range(40)]
        b = [x + 0.2 for x in a]
        p, r, wins, ties, losses = an.wilcoxon(a, b)
        self.assertLess(p, 1e-6)
        self.assertEqual((r, wins, ties, losses), (1.0, 40, 0, 0))
        self.assertEqual(an.wilcoxon(a, a)[:2], (1.0, 0.0))

    def test_friedman_ranks_and_holm(self):
        ranks, stat, p = an.friedman({"x": [0, 0, 0, 0], "y": [1, 1, 1, 1], "z": [1, 1, 1, 1]})
        self.assertEqual(ranks, {"x": 1.0, "y": 2.5, "z": 2.5})
        self.assertLess(p, 0.05)
        self.assertEqual(an.holm({"a": 0.01, "b": 0.04, "c": 0.03}), {"a": 0.03, "c": 0.06, "b": 0.06})


class AnalysisTests(unittest.TestCase):
    def test_best_known_gap_and_proven_flag(self):
        meta = {m["name"]: m for m in ev.manifest()}
        name = next(n for n, m in meta.items() if m["category"] == "B_exact")
        ref = meta[name]["reference"]["session"]
        runs = [{"group": "main", "instance": name, "policy": "session", "method": method, "seed": 0,
                 "valid": True, "objective": k, "budget": 5.0, "wall": 5.0}
                for method, k in (("greedy", ref["best_known"] - 10), ("hybrid", ref["best_known"]))]
        best = an.best_known(meta, runs)
        rows = {r["method"]: r for r in an.annotate(meta, runs, best)}
        self.assertEqual(rows["hybrid"]["gap"], 0.0)
        self.assertTrue(rows["hybrid"]["hit"])
        self.assertEqual(rows["hybrid"]["proven"], ref["best_known"] == ref["bound"])
        self.assertAlmostEqual(rows["greedy"]["gap"], 1000 / ref["best_known"])

    def test_best_known_respects_policy_nesting(self):
        meta = {m["name"]: m for m in ev.manifest()}
        name = next(n for n, m in meta.items() if m["category"] == "D_mixed" and m["split"] == "test")
        session_ref = meta[name]["reference"]["session"]["best_known"]
        runs = [{"group": "policy", "instance": name, "policy": pol, "method": "ils", "seed": 0,
                 "valid": True, "objective": k, "budget": 5.0, "wall": 5.0}
                for pol, k in (("day", session_ref - 7), ("week", session_ref - 9))]
        best = an.best_known(meta, runs)
        # a session timetable is feasible under day and week, so neither K* may fall below it
        self.assertEqual(best[name, "day"], session_ref)
        self.assertEqual(best[name, "week"], session_ref)
        rows = {r["policy"]: r for r in an.annotate(meta, runs, best)}
        self.assertAlmostEqual(rows["day"]["gap"], 700 / session_ref)


if __name__ == "__main__":
    unittest.main()
