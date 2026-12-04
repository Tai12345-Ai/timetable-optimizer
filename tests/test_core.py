from pathlib import Path
import pytest

from timetable.core import (Instance, Assignment, Solution, Schedule, parse_instance,
                            instance_text, parse_solution, solution_text, load_instance,
                            validate_solution, valid_starts, cardinality_upper_bound)
from timetable.generator import generate_instance

ROOT = Path(__file__).resolve().parents[1]


def tiny():
    return Instance(2, 2, 2, ((0, 1), (0,)), ((0, 1), (0,)), (2, 4))


def test_sample_and_text_roundtrip():
    instance = load_instance(ROOT / "data/examples/sample.txt")
    solution = parse_solution((ROOT / "data/examples/sample.solution.txt").read_text(), instance)
    assert solution.objective == 12
    assert not validate_solution(instance, solution)
    assert instance_text(parse_instance(instance_text(instance))) == instance_text(instance)
    assert parse_solution(solution_text(instance, solution), instance).assignments == solution.assignments


@pytest.mark.parametrize("text", ["", "1 1 1\n1 0\n1 0\n", "1 1 1\n1 1 0\n1 0\n2",
                                "1 1 1\n2 0\n1 0\n2", "1 1 1\n1 0\n1 0\n-2",
                                "1 1 1\n1 0\n1 0\n2 3", "101 1 1\n0\n0\n1"])
def test_invalid_input(text):
    with pytest.raises(ValueError):
        parse_instance(text)


def test_policy_boundaries():
    assert 4 in valid_starts(2, "session")
    assert 5 not in valid_starts(2, "session")
    assert 5 in valid_starts(2, "day")
    assert 11 not in valid_starts(2, "day")
    assert 11 in valid_starts(2, "week")
    assert valid_starts(7, "session") == ()
    assert valid_starts(61, "week") == ()
    assert valid_starts(60, "week") == (0,)


def test_occupancy_copy_remove_and_blockers():
    instance = tiny()
    schedule = Schedule(instance)
    schedule.place(0, 0, 0)
    assert not schedule.can_place(1, 0, 0)
    assert schedule.can_place(2, 1, 0)
    assert schedule.blockers(1, 0, 0) == {0}
    copied = schedule.copy()
    copied.remove(0)
    copied.place(1, 0, 0)
    assert schedule.assignments == {0: Assignment(0, 0)}
    assert copied.assignments == {1: Assignment(0, 0)}
    schedule.place(1, 0, 2)
    assert not validate_solution(instance, Solution(schedule.assignments))


def test_independent_validator_detects_all_violation_kinds():
    instance = tiny()
    assert any("Class collision" in e for e in validate_solution(instance, Solution({0: Assignment(0, 0), 1: Assignment(0, 0)})))
    assert any("Teacher collision" in e for e in validate_solution(instance, Solution({0: Assignment(0, 0), 2: Assignment(0, 0)})))
    assert any("qualification" in e for e in validate_solution(instance, Solution({1: Assignment(1, 0)})))
    assert any("boundary" in e for e in validate_solution(instance, Solution({1: Assignment(0, 4)})))
    assert any("horizon" in e for e in validate_solution(instance, Solution({0: Assignment(0, 59)})))
    assert any("request" in e.lower() for e in validate_solution(instance, Solution({99: Assignment(0, 0)})))


def test_duplicate_and_unknown_output():
    instance = tiny()
    for text in ("2\n1 1 1 1\n1 1 7 1", "1\n2 2 1 1", "1\n1 1 1"):
        with pytest.raises(ValueError):
            parse_solution(text, instance)
    assert parse_solution("0\n", instance).objective == 0


@pytest.mark.parametrize("size", ["small", "medium", "large"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_planted_generator_provides_optimum_certificate(size, seed):
    instance, witness = generate_instance(size, "planted", seed)
    assert not validate_solution(instance, witness)
    assert witness.objective == instance.n_requests
    assert instance.metadata["known_optimum"] == instance.n_requests
    again, witness2 = generate_instance(size, "planted", seed)
    assert instance_text(instance) == instance_text(again)
    assert witness.assignments == witness2.assignments
    assert cardinality_upper_bound(instance) == instance.n_requests


def test_zero_requests_and_impossible_subjects():
    empty = Instance(1, 1, 1, ((),), ((),), (2,))
    assert empty.n_requests == 0
    assert cardinality_upper_bound(empty) == 0
    impossible = Instance(1, 1, 2, ((0, 1),), ((1,),), (1, 7))
    assert cardinality_upper_bound(impossible, "session") == 0
    assert cardinality_upper_bound(impossible, "day") == 1

