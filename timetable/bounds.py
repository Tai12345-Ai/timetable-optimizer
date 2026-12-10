"""Upper bounds and exact special cases for the Topic 8 objective.

Three tools, each valid for the exact Topic 8 problem (one contiguous block,
one qualified teacher, no class/teacher overlap, maximize scheduled requests):

* ``capacity_bound``     - the original shared bound (per-class shortest-first
                           packing, pooled teacher time).
* ``relaxation_bound``   - drop the start times but keep teacher eligibility and,
                           for every class and every teacher separately, an exact
                           packing of the chosen blocks into the 10 sessions
                           (or 5 days) of the week. Any real timetable induces a
                           feasible point of this relaxation, so its proven CP-SAT
                           bound is a valid upper bound on K*.
* ``exact_uniform``      - when every schedulable request has the same duration
                           ``d`` (under "session", "day", or "week"), every class
                           and teacher fits at most ``(60 // span) * (span // d)``
                           blocks. Max-flow finds the optimal cardinality and
                           König's edge-colouring theorem maps colours to disjoint
                           valid slots, returning a provably optimal timetable.

The relaxation is the project's own derivation (configuration model of bin
packing, Peeters & Degraeve 2006, applied per resource). It is not a published
Topic 8 bound; tests check it against brute force on small instances.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
import math
import time

from timetable.core import (
    HORIZON, POLICIES, Assignment, Instance, Solution, cardinality_upper_bound,
    valid_starts,
)


def capacity_bound(instance: Instance, policy: str = "session") -> int:
    return cardinality_upper_bound(instance, policy)


@lru_cache(maxsize=64)
def _maximal_patterns(durations: tuple[int, ...], span: int) -> tuple[tuple[tuple[int, int], ...], ...]:
    """All maximal multisets of the given durations that fit in one block of ``span``.

    A multiset is returned as ((duration, count), ...). Only maximal ones are
    needed because the relaxation uses "at most" covering constraints.
    """
    values = sorted(set(durations))
    patterns = []

    def extend(index: int, remaining: int, chosen: list[int]) -> None:
        if index == len(values):
            if all(v > remaining for v in values):
                patterns.append(tuple(sorted(Counter(chosen).items())))
            return
        value = values[index]
        for count in range(remaining // value, -1, -1):
            extend(index + 1, remaining - count * value, chosen + [value] * count)

    extend(0, span, [])
    return tuple(sorted(set(patterns)))


def relaxation_bound(instance: Instance, policy: str = "session", time_limit: float = 10.0,
                     workers: int = 8, seed: int = 0, max_vars: int = 250_000) -> dict:
    """Return {"bound", "status", "wall_time", "capacity_bound", "patterns"}.

    ``bound`` is min(capacity bound, floor(proven CP-SAT bound)). When CP-SAT
    times out its best objective bound is still a valid upper bound.
    """
    from ortools.sat.python import cp_model

    began = time.perf_counter()
    capacity = capacity_bound(instance, policy)
    span = POLICIES[policy]
    blocks = HORIZON // span
    requests = [r for r in instance.requests if r.eligible_teachers and valid_starts(r.duration, policy)]
    if not requests:
        return {"bound": 0, "status": "TRIVIAL", "wall_time": 0.0, "capacity_bound": capacity, "patterns": 0}
    n_vars = sum(len(r.eligible_teachers) for r in requests)
    if n_vars > max_vars:
        return {"bound": capacity, "status": "SKIPPED_MODEL_LIMIT",
                "wall_time": time.perf_counter() - began, "capacity_bound": capacity, "patterns": 0}
    model = cp_model.CpModel()
    y = {}
    per_request = defaultdict(list)
    groups: dict[tuple[str, int], list[tuple[int, object]]] = defaultdict(list)
    for r in requests:
        for t in r.eligible_teachers:
            v = model.new_bool_var(f"y_{r.id}_{t}")
            y[r.id, t] = v
            per_request[r.id].append(v)
            groups["class", r.class_id].append((r.duration, v))
            groups["teacher", t].append((r.duration, v))
    for vs in per_request.values():
        model.add_at_most_one(vs)
    n_patterns = 0
    for (kind, _), items in groups.items():
        model.add(sum(d * v for d, v in items) <= HORIZON)
        if span == HORIZON:
            continue
        present = tuple(sorted({d for d, _ in items}))
        patterns = _maximal_patterns(present, span)
        n_patterns += len(patterns)
        use = [model.new_int_var(0, blocks, "") for _ in patterns]
        model.add(sum(use) <= blocks)
        for d in present:
            model.add(sum(v for dd, v in items if dd == d)
                      <= sum(dict(p).get(d, 0) * u for p, u in zip(patterns, use)))
        # Implied per-resource cardinality cut (cheap, helps the LP).
        model.add(sum(v for _, v in items) <= blocks * max(sum(c for _, c in p) for p in patterns))
    for c in range(instance.n_classes):
        class_items = groups.get(("class", c))
        if class_items:
            model.add(sum(v for _, v in class_items) <= _class_fit(instance, c, policy))
    model.add(sum(y.values()) <= capacity)
    model.maximize(sum(y.values()))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.05, float(time_limit))
    solver.parameters.num_search_workers = max(1, int(workers))
    solver.parameters.random_seed = int(seed)
    status = solver.solve(model)
    raw = solver.best_objective_bound
    bound = capacity
    # Only a solve that reached search (OPTIMAL/FEASIBLE) reports a meaningful
    # bound; UNKNOWN can report 0, which is not an upper bound.
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) and math.isfinite(raw):
        bound = min(capacity, int(math.floor(raw + 1e-6)))
    return {"bound": bound, "status": solver.status_name(status),
            "wall_time": time.perf_counter() - began, "capacity_bound": capacity,
            "patterns": n_patterns}


def _class_fit(instance: Instance, class_id: int, policy: str) -> int:
    durations = sorted(instance.durations[m] for m in instance.class_subjects[class_id]
                       if instance.eligible_teachers[m] and valid_starts(instance.durations[m], policy))
    used = count = 0
    for d in durations:
        if used + d > HORIZON:
            break
        used += d
        count += 1
    return count


# --------------------------------------------------------------------------
# Exact special cases: uniform block length (max flow + König edge colouring)
# --------------------------------------------------------------------------

def uniform_slot_length(instance: Instance, policy: str = "session") -> int | None:
    """Common duration ``d`` if all schedulable requests share one duration, else None.

    Under any policy with block size ``span`` dividing ``HORIZON = 60``, every
    class and teacher can fit at most ``(HORIZON // span) * (span // d)`` blocks
    of duration ``d``, and König's theorem constructs a matching optimal schedule
    using disjoint canonical slots inside each span block.
    """
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy!r}")
    lengths = {r.duration for r in instance.requests
               if r.eligible_teachers and valid_starts(r.duration, policy)}
    if not lengths:
        return 1
    if len(lengths) == 1:
        return next(iter(lengths))
    return None


def _edge_colour(edges: list[tuple[int, int]], n_left: int, n_right: int, colours: int) -> list[int]:
    """Proper edge colouring of a bipartite multigraph with max degree <= colours.

    Classic alternating-path (Kempe) algorithm; left = classes, right = teachers.
    """
    left = [dict() for _ in range(n_left)]    # colour -> edge index
    right = [dict() for _ in range(n_right)]
    colour = [-1] * len(edges)
    for e, (u, v) in enumerate(edges):
        a = next(c for c in range(colours) if c not in left[u])
        b = next(c for c in range(colours) if c not in right[v])
        if a != b:
            # Flip the a/b alternating path that starts at v with colour a.
            path = []
            side, node, want = 1, v, a
            while True:
                table = right[node] if side == 1 else left[node]
                if want not in table:
                    break
                edge = table[want]
                path.append(edge)
                eu, ev = edges[edge]
                node = eu if side == 1 else ev
                side = 1 - side
                want = b if want == a else a
            for edge in path:
                eu, ev = edges[edge]
                old = colour[edge]
                del left[eu][old]
                del right[ev][old]
            for edge in path:
                eu, ev = edges[edge]
                new = b if colour[edge] == a else a
                colour[edge] = new
                left[eu][new] = edge
                right[ev][new] = edge
        colour[e] = a
        left[u][a] = e
        right[v][a] = e
    return colour


def exact_uniform(instance: Instance, policy: str = "session") -> Solution | None:
    """Optimal solution for uniform-length instances, else None."""
    slot = uniform_slot_length(instance, policy)
    if slot is None:
        return None
    from ortools.graph.python import max_flow

    began = time.perf_counter()
    span = POLICIES[policy]
    per_span = span // slot
    capacity = (HORIZON // span) * per_span
    requests = [r for r in instance.requests if r.eligible_teachers and valid_starts(r.duration, policy)]
    flow = max_flow.SimpleMaxFlow()
    source, sink = 0, 1
    class_node = lambda c: 2 + c
    teacher_node = lambda t: 2 + instance.n_classes + t
    request_node = lambda i: 2 + instance.n_classes + instance.n_teachers + i
    for c in range(instance.n_classes):
        flow.add_arc_with_capacity(source, class_node(c), capacity)
    for t in range(instance.n_teachers):
        flow.add_arc_with_capacity(teacher_node(t), sink, capacity)
    arcs = []
    for i, r in enumerate(requests):
        flow.add_arc_with_capacity(class_node(r.class_id), request_node(i), 1)
        for t in r.eligible_teachers:
            arcs.append((flow.add_arc_with_capacity(request_node(i), teacher_node(t), 1), r, t))
    if requests and flow.solve(source, sink) != flow.OPTIMAL:
        raise RuntimeError("max flow failed")
    chosen = [(r, t) for arc, r, t in arcs if flow.flow(arc) > 0]
    colours = _edge_colour([(r.class_id, t) for r, t in chosen], instance.n_classes,
                           instance.n_teachers, capacity)
    assignments = {
        r.id: Assignment(t, (colour // per_span) * span + (colour % per_span) * slot)
        for (r, t), colour in zip(chosen, colours)
    }
    return Solution(assignments, "exact_flow", "OPTIMAL", time.perf_counter() - began,
                    len(assignments), 0, [], {"slot_length": slot, "capacity": capacity,
                                              "proof": "max-flow value with Konig edge colouring"})


def best_bound(instance: Instance, policy: str = "session", time_limit: float = 10.0,
               workers: int = 8) -> dict:
    """Tightest available bound plus an exact optimum when a special case applies."""
    exact = exact_uniform(instance, policy)
    if exact is not None:
        return {"bound": exact.objective, "status": "EXACT_FLOW", "optimum": exact.objective,
                "capacity_bound": capacity_bound(instance, policy), "wall_time": exact.wall_time}
    result = relaxation_bound(instance, policy, time_limit, workers)
    result["optimum"] = None
    return result
