"""A warm-started solver never ends below the standalone Greedy result.

Regression for the 9-method preliminary run: on tight_n50 Greedy reached 1562
while CP-SAT, MILP (1533) and CP-LNS (1537-1545) ended lower, because their
hint came from a truncated Greedy portfolio.
"""
from __future__ import annotations

from pathlib import Path
import unittest

from timetable.core import load_instance, validate_solution
from timetable.solvers import solve

SUITE = Path(__file__).resolve().parents[1] / "data/suite"
CASES = ("B_exact/B_tight_n40_all_s0.txt", "D_mixed/D_c05_hetero_s0.txt", "C_structure/C_durations-bimodal_s0.txt")


@unittest.skipUnless(SUITE.exists(), "benchmark suite not built (python -m benchmarks.build all)")
class WarmStartTests(unittest.TestCase):
    def test_warm_start_at_least_greedy(self):
        for case in CASES:
            inst = load_instance(SUITE / case)
            greedy = solve(inst, "greedy", time_limit=5.0).objective
            for method in ("cp_sat", "mip", "lns"):
                with self.subTest(case=case, method=method):
                    sol = solve(inst, method, time_limit=5.0, seed=0, workers=1)
                    self.assertEqual([], validate_solution(inst, sol, "session"))
                    self.assertGreaterEqual(sol.objective, greedy)


if __name__ == "__main__":
    unittest.main()
