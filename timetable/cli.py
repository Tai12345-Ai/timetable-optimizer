"""Command-line tools; solution stdout is always the official text format."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .core import (load_instance, parse_solution, solution_text, solution_dict,
                   validate_solution, cardinality_upper_bound)
from .solvers import METHODS, solve


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Topic 8: teacher assignment and timetabling")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("solve", help="Solve an instance")
    run.add_argument("input")
    run.add_argument("--method", choices=METHODS, default="cp_sat")
    run.add_argument("--time-limit", type=float, default=10)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--policy", choices=("session", "day", "week"), default="session")
    run.add_argument("--workers", type=int, default=1)
    run.add_argument("--cold-start", action="store_true", help="Disable the CP/MIP greedy warm start")
    run.add_argument("--output", help="Official text output path; otherwise stdout")
    run.add_argument("--json", dest="json_path", help="Detailed JSON and search trace")
    check = sub.add_parser("validate", help="Validate an official-format output independently")
    check.add_argument("input")
    check.add_argument("solution")
    check.add_argument("--policy", choices=("session", "day", "week"), default="session")
    gen = sub.add_parser("generate", help="Generate a reproducible 60-instance suite")
    gen.add_argument("--output", default="data/generated")
    gen.add_argument("--seeds", type=int, default=5)
    gen.add_argument("--policy", choices=("session", "day", "week"), default="session")
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            from .generator import write_suite
            if args.seeds < 1:
                raise ValueError("seeds must be positive")
            rows = write_suite(args.output, tuple(range(args.seeds)), args.policy)
            print(f"Wrote {len(rows)} instances to {args.output}")
            return 0
        instance = load_instance(args.input)
        if args.command == "validate":
            sol = parse_solution(Path(args.solution).read_text(encoding="utf-8-sig"), instance)
            errors = validate_solution(instance, sol, args.policy)
            print(json.dumps({"valid": not errors, "objective": sol.objective,
                              "requests": instance.n_requests, "errors": errors}, ensure_ascii=False, indent=2))
            return 1 if errors else 0
        if args.time_limit <= 0 or args.workers < 1:
            raise ValueError("time-limit and workers must be positive")
        sol = solve(instance, method=args.method, time_limit=args.time_limit,
                    seed=args.seed, policy=args.policy, workers=args.workers,
                    warm_start=not args.cold_start)
        errors = validate_solution(instance, sol, args.policy)
        if errors:
            raise RuntimeError("Solver returned an invalid solution: " + "; ".join(errors[:5]))
        text = solution_text(instance, sol)
        if args.output:
            target = Path(args.output)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        details = solution_dict(instance, sol, args.policy)
        details["capacity_upper_bound"] = cardinality_upper_bound(instance, args.policy)
        if args.json_path:
            target = Path(args.json_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{args.method}: K={sol.objective}/{instance.n_requests}, status={sol.status}, "
              f"wall={sol.wall_time:.3f}s, bound={sol.bound}", file=sys.stderr)
        failed = (sol.status.startswith(("SKIPPED", "ERROR", "MODEL_"))
                  or sol.status in {"DEPENDENCY_MISSING", "BACKEND_UNAVAILABLE", "ABNORMAL"})
        return 2 if failed else 0
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

