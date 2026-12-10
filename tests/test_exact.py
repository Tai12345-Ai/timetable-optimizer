"""Small independent optima and modeling edge cases for exact/repair solvers."""
from __future__ import annotations

import random
import unittest

from timetable.core import Assignment, Instance, Solution, validate_solution
from timetable.solvers.cp_sat import solve as solve_cp
from timetable.solvers.mip import solve as solve_mip
from timetable.solvers.lns import solve as solve_lns


def whole_week_oracle(instance: Instance) -> int:
    """Exhaust every skip/teacher choice; use neither Schedule nor solver code.

    Every request lasts all 60 periods. Consequently a selected pair consumes
    its class and teacher for the entire week. This special case exposes both
    qualification mistakes and erroneous exactly-one assignment constraints.
    """
    pairs = [(class_id, subject_id)
             for class_id, subjects in enumerate(instance.class_subjects)
             for subject_id in subjects]
    assert len(pairs) <= 8 and all(d == 60 for d in instance.durations)
    optimum = 0

    def visit(index: int, used_classes: set[int], used_teachers: set[int], count: int) -> None:
        nonlocal optimum
        if index == len(pairs):
            optimum = max(optimum, count)
            return
        class_id, subject_id = pairs[index]
        visit(index + 1, used_classes, used_teachers, count)
        if class_id in used_classes:
            return
        for teacher, subjects in enumerate(instance.teacher_subjects):
            if subject_id in subjects and teacher not in used_teachers:
                visit(index + 1, used_classes | {class_id}, used_teachers | {teacher}, count + 1)

    visit(0, set(), set(), 0)
    return optimum


class ExactSolverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # The first OR-Tools call pays a one-off import/initialisation cost
        # (about 1.4 s measured on Windows), which otherwise eats most of the
        # 2 s budget of whichever test happens to run first and makes it flaky.
        warm = Instance(1, 1, 1, ((0,),), ((0,),), (1,))
        solve_cp(warm, time_limit=5.0, warm_start=False)
        solve_mip(warm, time_limit=5.0, warm_start=False)

    def assert_valid(self, instance: Instance, solution: Solution, policy: str) -> None:
        self.assertEqual([], validate_solution(instance, solution, policy))

    def test_both_solvers_match_independent_enumeration(self) -> None:
        for seed in range(10):
            rng = random.Random(seed)
            n_teachers, n_classes, n_subjects = rng.randint(1, 4), rng.randint(1, 3), rng.randint(1, 3)
            classes = [tuple(m for m in range(n_subjects) if rng.random() < 0.7)
                       for _ in range(n_classes)]
            if sum(map(len, classes)) > 8:
                classes[-1] = classes[-1][:-1]
            teachers = tuple(tuple(m for m in range(n_subjects) if rng.random() < 0.5)
                             for _ in range(n_teachers))
            instance = Instance(n_teachers, n_classes, n_subjects, tuple(classes), teachers,
                                (60,) * n_subjects, name=f"oracle_{seed}")
            optimum = whole_week_oracle(instance)
            for method in (solve_cp, solve_mip):
                for warm_start in (True, False):
                    with self.subTest(seed=seed, method=method.__module__, warm_start=warm_start):
                        solution = method(instance, time_limit=2.0, seed=seed, policy="week",
                                          warm_start=warm_start)
                        self.assert_valid(instance, solution, "week")
                        self.assertEqual(optimum, solution.objective)
                        self.assertEqual("OPTIMAL", solution.status)
                        self.assertEqual(optimum, solution.bound)
                        self.assertEqual("greedy_hint" if warm_start else "cold",
                                         solution.info["initialization"])

    def test_session_fragmentation_changes_known_optimum(self) -> None:
        # Each 6-period session can hold only one 4-period request: 10 total.
        # With week boundaries alone all 12 fit into 48 of the 60 periods.
        instance = Instance(1, 1, 12, (tuple(range(12)),), (tuple(range(12)),), (4,) * 12)
        for policy, optimum in (("session", 10), ("week", 12)):
            for method in (solve_cp, solve_mip):
                with self.subTest(policy=policy, method=method.__module__):
                    solution = method(instance, time_limit=2.0, policy=policy)
                    self.assert_valid(instance, solution, policy)
                    self.assertEqual(optimum, solution.objective)
                    self.assertGreaterEqual(solution.bound, optimum)
                    if solution.status == "OPTIMAL":
                        self.assertEqual(optimum, solution.bound)

    def test_missing_qualification_and_invalid_duration_allow_zero(self) -> None:
        # Subject 0 has no teacher; subjects 1 and 2 cannot fit in one session.
        instance = Instance(1, 1, 3, ((0, 1, 2),), ((1, 2),), (2, 7, 61))
        for method in (solve_cp, solve_mip):
            with self.subTest(method=method.__module__):
                session = method(instance, time_limit=1.0, policy="session")
                self.assertEqual(0, session.objective)
                self.assertEqual("OPTIMAL", session.status)
                self.assertEqual(0, session.bound)
                self.assert_valid(instance, session, "session")
                day = method(instance, time_limit=1.0, policy="day")
                self.assertEqual(1, day.objective)
                self.assertEqual("OPTIMAL", day.status)
                self.assert_valid(instance, day, "day")

    def test_restricted_repair_has_no_global_optimality_claim(self) -> None:
        instance = Instance(1, 12, 1, ((0,),) * 12, ((0,),), (6,))
        hint = Solution({0: Assignment(0, 0)})
        solution = solve_cp(instance, time_limit=1.0, hint=hint, movable={1, 2})
        self.assert_valid(instance, solution, "session")
        self.assertEqual(3, solution.objective)
        self.assertEqual(hint.assignments[0], solution.assignments[0])
        self.assertIsNone(solution.bound)
        self.assertEqual("FEASIBLE", solution.status)
        self.assertEqual("OPTIMAL", solution.info["solver_status"])
        self.assertFalse(solution.info["full_problem"])
        self.assertEqual("provided", solution.info["initialization"])

    def test_lns_includes_unscheduled_requests_and_improves_partial_seed(self) -> None:
        instance = Instance(1, 12, 1, ((0,),) * 12, ((0,),), (6,))
        initial = Solution({0: Assignment(0, 0)})
        solution = solve_lns(instance, time_limit=2.0, seed=0, initial=initial, max_requests=12)
        self.assert_valid(instance, solution, "session")
        self.assertEqual(10, solution.objective)
        self.assertEqual("OPTIMAL", solution.status)
        self.assertEqual(10, solution.bound)
        self.assertGreaterEqual(solution.info["iterations"], 1)
        self.assertEqual(1, solution.info["seed_objective"])

    def test_mip_model_limit_is_an_explicit_skip(self) -> None:
        instance = Instance(1, 2, 1, ((0,), (0,)), ((0,),), (1,))
        solution = solve_mip(instance, time_limit=1.0, max_variables=1, warm_start=False)
        self.assertEqual("SKIPPED_MODEL_LIMIT", solution.status)
        self.assertFalse(solution.info["solved"])
        self.assert_valid(instance, solution, "session")

    def test_linear_programming_backend_cannot_masquerade_as_mip(self) -> None:
        instance = Instance(1, 2, 1, ((0,), (0,)), ((0,),), (1,))
        solution = solve_mip(instance, time_limit=1.0, backend="GLOP", warm_start=False)
        self.assertEqual("BACKEND_UNAVAILABLE", solution.status)
        self.assertFalse(solution.info["solved"])

    def test_invalid_hint_is_rejected(self) -> None:
        instance = Instance(1, 2, 1, ((0,), (0,)), ((0,),), (6,))
        hint = Solution({0: Assignment(0, 0), 1: Assignment(0, 0)})
        for method in (solve_cp, solve_mip):
            with self.subTest(method=method.__module__):
                with self.assertRaises(ValueError):
                    method(instance, time_limit=1.0, hint=hint)

    def test_provided_hint_overrides_automatic_warm_start(self) -> None:
        instance = Instance(1, 12, 1, ((0,),) * 12, ((0,),), (6,))
        hint = Solution({0: Assignment(0, 0)})
        for method in (solve_cp, solve_mip):
            with self.subTest(method=method.__module__):
                solution = method(instance, time_limit=1.0, hint=hint)
                self.assertEqual("provided", solution.info["initialization"])
                self.assertEqual(1, solution.info["seed_objective"])
                self.assertEqual(0.0, solution.info["seed_wall_time"])
                self.assertGreaterEqual(solution.objective, hint.objective)
                self.assert_valid(instance, solution, "session")


if __name__ == "__main__":
    unittest.main()
