"""Solvers share the same objective, validator, and time-boundary policy."""
from importlib import import_module

METHODS = ("greedy", "cp_sat", "mip", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2")


def solve(instance, method="greedy", **kwargs):
    if method not in METHODS:
        raise ValueError(f"Unknown method {method}; choose from {METHODS}")
    return import_module(f"timetable.solvers.{method}").solve(instance, **kwargs)

