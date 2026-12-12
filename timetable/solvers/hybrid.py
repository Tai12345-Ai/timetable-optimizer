"""HYB v3: exact special cases + Tabu-GLS and ILS under a parameter-free controller.

Phase 0  If every schedulable request has the same duration, solve to proven
         optimality by max flow + Konig edge colouring (``bounds.exact_uniform``),
         as in v2. Such instances carry the ``uniform`` flag in data/suite and
         are reported separately, since no other method has this phase.
Phase 1  Initialization of standalone ILS: greedy portfolio (first order always
         completes) and one local search.
Phase 2  Each step applies one operator to the current schedule:
           tabu_gls  one Strategic Oscillation episode of standalone Tabu-GLS
                     (same target rule, 240 steps, same trade repair);
           ils       one step of standalone ILS (same destroy size and repair);
           kempe, mirror, window  optional moves kept from v2.
         Operator choice is Thompson sampling on improvement per second: for
         operator o with s_o improving steps out of n_o and t_o seconds used,
         draw p ~ Beta(1 + s_o, 1 + n_o - s_o) and take the largest
         p / ((t_o + step) / (n_o + 1)), where ``step`` is the shared per-step
         allowance acting as one prior use. An improving step raises K of the
         current schedule. Acceptance is the standalone ILS rule. (Restarting
         the evidence at each new best K was tried on TUNE and rejected:
         significantly worse, p = 0.005; results/suite_tune/hyb3_reset.)

Compared with v2 (``hybrid_v2``) the controller has no reward table, moving
average, weight floor, start-from-best probability, Tabu step cap of 180 or
absolute time caps: its only inputs are the uniform Beta(1, 1) prior and the
shared budget fractions of ``_budget``. Only feasible schedules are stored.
"""
from __future__ import annotations

from collections import defaultdict
import math
import random
import time

from timetable.core import POLICIES, Instance, Schedule, Solution
from timetable.solvers import _budget as budget
from timetable.solvers.greedy import _prepare, _record, _result
from timetable.solvers.hybrid_v2 import kempe_swap, mirror, window_repair  # noqa: F401  (re-exported)
from timetable.solvers.ils import _ils_accept, _improve, _initial_schedule, _perturb, _perturb_size
from timetable.solvers.tabu_gls import (
    _ConflictState, _oscillation_episode, _pick_target, _sync_state_to_schedule, _trade_repair,
)

OPERATORS = ("tabu_gls", "ils")


def _unit(policy: str) -> int | None:
    """Window length closed under every block (no block crosses it)."""
    return None if policy == "week" else POLICIES[policy]


class _Thompson:
    """Operator choice by Thompson sampling on improvements per second."""

    def __init__(self, operators: list[str], step: float, rng: random.Random):
        self.ops, self.step, self.rng = operators, step, rng
        self.stats = {op: {"tried": 0, "improved": 0, "seconds": 0.0} for op in operators}

    def pick(self) -> str:
        def score(op: str) -> float:
            s = self.stats[op]
            p = self.rng.betavariate(1 + s["improved"], 1 + s["tried"] - s["improved"])
            return p * (s["tried"] + 1) / (s["seconds"] + self.step)
        return max(self.ops, key=score)

    def update(self, op: str, improved: bool, seconds: float) -> None:
        s = self.stats[op]
        s["tried"] += 1
        s["improved"] += improved
        s["seconds"] += seconds


def solve(instance: Instance, time_limit: float = 5.0, seed: int = 0,
          policy: str = "session", **kwargs) -> Solution:
    started = time.perf_counter()
    seconds = max(0.0, float(time_limit))
    deadline = started + seconds
    rng = random.Random(seed)
    ctx = _prepare(instance, policy)
    trace = [{"time": 0.0, "objective": 0, "phase": "empty"}]
    info = {"version": "HYB v3", "bound_source": "shared capacity relaxation", "phase0_exact": False}

    # Phase 0: exact special case for a uniform duration, plus optional relaxation bound.
    from timetable.bounds import exact_uniform, relaxation_bound
    if seconds > 0 and kwargs.get("exact_special_cases", True):
        exact = exact_uniform(instance, policy)
        if exact is not None:
            info.update(bound_source="exact max-flow (uniform durations)", phase0_exact=True,
                        slot_length=exact.info.get("slot_length"), proof=exact.info.get("proof"))
            ctx.upper_bound = exact.objective
            return _result(Schedule(instance, policy, exact.assignments), ctx, "hybrid", started, seed,
                           trace, info)
    bound_share = float(kwargs.get("bound_share", 0.0))
    if bound_share > 0 and seconds > 0.3 and ctx.upper_bound > 0:
        rb = relaxation_bound(instance, policy, time_limit=seconds * bound_share, workers=1, seed=seed)
        if rb["bound"] < ctx.upper_bound:
            ctx.upper_bound = rb["bound"]
            info.update(bound_source="configuration relaxation (timetable.bounds)", relaxation_status=rb["status"])

    # Phase 1: standalone ILS initialization.
    init_end = min(deadline, started + budget.share(seconds, budget.INIT))
    current = _initial_schedule(ctx, init_end, started, trace, hard_deadline=deadline)
    if time.perf_counter() < deadline and len(current.assignments) < ctx.upper_bound:
        local_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.FIRST_LOCAL))
        _improve(current, ctx, local_end, rng, started, trace, depth=2, randomized=False)
    best = current.copy()

    # Phase 2: Thompson-sampled operators on the current schedule.
    unit = _unit(policy)
    operators = [op for op in kwargs.get("operators", OPERATORS)
                 if unit or op not in ("kempe", "mirror", "window")] or ["ils"]
    step = budget.share(seconds, budget.STEP)
    chooser = _Thompson(operators, step, rng)
    acceptance = kwargs.get("acceptance", "ils")
    breakout = bool(kwargs.get("breakout", False))
    fails = defaultdict(int)
    req_pen = [0] * instance.n_requests
    tabu_state: _ConflictState | None = None
    calls = defaultdict(int)
    stagnant = iterations = 0
    search_start = time.perf_counter()
    t_hot, t_cold = -1.0 / math.log(0.70), -1.0 / math.log(0.01)  # standalone SA defaults

    while time.perf_counter() < deadline and len(best.assignments) < ctx.upper_bound:
        missing = [rid for rid in ctx.valid_ids if rid not in current.assignments]
        if not missing:
            break
        iterations += 1
        op = chooser.pick()
        calls[op] += 1
        began = time.perf_counter()
        step_end = min(deadline, began + step)

        if op == "tabu_gls":
            if tabu_state is None:
                tabu_state = _ConflictState.from_schedule(current)
            else:
                _sync_state_to_schedule(tabu_state, current)
            target = _pick_target(missing, ctx, rng, fails)
            outcome, _, dirty_c, dirty_t = _oscillation_episode(tabu_state, ctx, target, rng, step_end,
                                                                req_pen=req_pen)
            if outcome == "traded":
                repair_end = min(deadline, time.perf_counter() + budget.share(seconds, budget.REPAIR))
                _trade_repair(tabu_state, ctx, dirty_c, dirty_t, repair_end)
            elif outcome == "failed":
                fails[target] += 1
            candidate = tabu_state.to_schedule()
        else:
            candidate = current.copy()
            target = rng.choices(missing, weights=[1 + fails[r] for r in missing])[0] if breakout else None
            dirty_c: set[int] | None = None
            dirty_t: set[int] | None = None
            if op == "ils":
                dirty_c, dirty_t = set(), set()
                _, perturb_target, _ = _perturb(candidate, ctx, rng,
                                                _perturb_size(stagnant, len(candidate.assignments)),
                                                calls[op], dirty_classes=dirty_c, dirty_teachers=dirty_t)
                target = target if breakout else perturb_target
            elif op == "kempe":
                for _ in range(1 + rng.randrange(3)):
                    kempe_swap(candidate, rng, unit, target)
            elif op == "mirror":
                mirror(candidate, rng, unit, target)
            elif op == "window" and target is not None and deadline - time.perf_counter() > 0.05:
                window_repair(candidate, rng, unit, target, missing, 0.5 * step)
            _improve(candidate, ctx, step_end, rng, started, trace,
                     priority=() if target is None else (target,), depth=2,
                     randomized=calls[op] % 3 != 0, attempts=16,
                     dirty_classes=dirty_c, dirty_teachers=dirty_t)
            if breakout:
                for rid in missing:
                    if rid not in candidate.assignments:
                        fails[rid] += 1

        k, kc = len(candidate.assignments), len(current.assignments)
        chooser.update(op, k > kc, time.perf_counter() - began)
        if k > len(best.assignments):
            best = candidate.copy()
            stagnant = 0
            _record(trace, started, k, f"hybrid_{op}")
        else:
            stagnant += 1
        if acceptance == "sa":
            progress = min(1.0, (time.perf_counter() - search_start) / max(1e-9, deadline - search_start))
            temperature = t_hot * (t_cold / t_hot) ** progress
            if k >= kc or rng.random() < math.exp((k - kc) / temperature):
                current = candidate
        else:
            current, _ = _ils_accept(candidate, current, best, stagnant)

    info.update(iterations=iterations, operators=chooser.stats, upper_bound_used=ctx.upper_bound,
                feasible_states_only=True)
    return _result(best, ctx, "hybrid", started, seed, trace, info)
