"""HYB v3, the frozen HYB v2 baseline, budget fractions, Memetic ablation, LNS guard."""
from __future__ import annotations

from pathlib import Path
import time
import unittest

from timetable.core import load_instance, validate_solution
from timetable.solvers import METHODS, solve
from timetable.solvers import _budget as budget

SUITE = Path(__file__).resolve().parents[1] / "data/suite"
CASE = SUITE / "D_mixed/D_c05_hetero_s0.txt"


class RedesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inst = load_instance(CASE)

    def test_v2_baseline_is_registered_and_valid(self):
        self.assertIn("hybrid_v2", METHODS)
        sol = solve(self.inst, "hybrid_v2", time_limit=1.0, seed=0)
        self.assertEqual(sol.method if hasattr(sol, "method") else "hybrid_v2", "hybrid_v2")
        self.assertFalse(validate_solution(self.inst, sol, "session"))

    def test_v3_reports_its_controller_and_stays_feasible(self):
        for policy in ("session", "day", "week"):
            sol = solve(self.inst, "hybrid", time_limit=1.0, seed=1, policy=policy)
            self.assertFalse(validate_solution(self.inst, sol, policy))
            self.assertEqual(sol.info["version"], "HYB v3")
            self.assertFalse(sol.info["phase0_exact"])
            stats = sol.info["operators"]
            self.assertEqual(set(stats), {"tabu_gls", "ils"})
            self.assertTrue(all(s["improved"] <= s["tried"] for s in stats.values()))
            objectives = [p["objective"] for p in sol.trace]
            self.assertEqual(objectives, sorted(objectives))

    def test_budget_fractions_match_the_old_caps_at_five_seconds(self):
        old_at_5s = {budget.INIT: 1.0, budget.POP_INIT: 1.5, budget.FIRST_LOCAL: 0.35, budget.AUGMENT: 0.30,
                     budget.STEP: 0.25, budget.POLISH: 0.20, budget.MOVE: 0.15, budget.REFILL: 0.10,
                     budget.REPAIR: 0.05}
        for fraction, seconds in old_at_5s.items():
            self.assertAlmostEqual(budget.share(5.0, fraction), seconds)

    def test_memetic_without_crossover_and_budget_driven_population(self):
        sol = solve(self.inst, "memetic", time_limit=1.0, seed=0, crossover=False)
        self.assertFalse(validate_solution(self.inst, sol, "session"))
        self.assertFalse(sol.info["crossover"])
        self.assertEqual(sol.info["crossovers"], {})
        self.assertTrue(4 <= sol.info["pop_size_target"] <= 8)

    def test_lns_respects_the_budget_after_its_first_repair(self):
        began = time.perf_counter()
        sol = solve(self.inst, "lns", time_limit=2.0, seed=0, workers=1)
        self.assertFalse(validate_solution(self.inst, sol, "session"))
        self.assertLess(time.perf_counter() - began, 3.0)


if __name__ == "__main__":
    unittest.main()
