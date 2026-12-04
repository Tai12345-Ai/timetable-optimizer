import random
import pytest

from timetable.core import Instance, validate_solution
from timetable.solvers import solve


@pytest.mark.parametrize("method", ["greedy", "ils", "sa"])
@pytest.mark.parametrize("policy", ["session", "day", "week"])
def test_random_heuristic_feasibility_and_monotone_incumbent(method, policy):
    rng = random.Random(901)
    instance = Instance(4, 5, 10,
                        tuple(tuple(rng.sample(range(10), 7)) for _ in range(5)),
                        tuple(tuple(rng.sample(range(10), 6)) for _ in range(4)),
                        tuple(rng.choice([1, 2, 4, 6, 7, 13]) for _ in range(10)))
    solution = solve(instance, method, policy=policy, time_limit=.04, seed=101)
    assert not validate_solution(instance, solution, policy)
    assert 0 <= solution.objective <= solution.bound
    times = [item["time"] for item in solution.trace]
    values = [item["objective"] for item in solution.trace]
    assert times == sorted(times)
    assert values == sorted(values)
    assert values[-1] == solution.objective


@pytest.mark.parametrize("method", ["greedy", "ils", "sa", "lns", "cp_sat", "mip"])
def test_zero_budget_returns_valid_incumbent(method):
    instance = Instance(1, 1, 1, ((0,),), ((0,),), (2,))
    solution = solve(instance, method, time_limit=0)
    assert not validate_solution(instance, solution)
    assert solution.objective == 0
    assert solution.status != "OPTIMAL"

