#!/usr/bin/env python3
"""Run the documented experiment groups sequentially on the current machine.

Use a new --output directory to keep the delivered measurements intact.
This script does not install dependencies and never uses a GPU.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/reproduced")
    parser.add_argument("--time-limit", type=float, default=2.0)
    parser.add_argument("--supplemental", action="store_true", help="Also run seed repeats, cold starts and max-size stress")
    parser.add_argument("--resume", action="store_true", help="Reuse completed runs only when code and settings match")
    args = parser.parse_args()
    if args.time_limit <= 0:
        parser.error("time-limit must be positive")
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()) and not args.resume:
        parser.error("Output is not empty; choose a new directory or explicitly use --resume")
    common = [sys.executable, str(ROOT / "scripts/legacy/set1_benchmark.py"), "--time-limit", str(args.time_limit)]
    if args.resume:
        common.append("--resume")
    groups = [("main", ["--seeds", "0"])]
    if args.supplemental:
        groups += [
            ("repeats", ["--families", "mixed", "scarce", "--instance-seeds", "0",
                         "--methods", "ils", "sa", "lns", "--seeds", "1,2,3,4"]),
            ("cold_start", ["--instance-seeds", "0", "--methods", "cp_sat", "mip",
                            "--cold-start", "--seeds", "0"]),
            ("stress", ["--data", str(ROOT / "data/legacy/set1_stress"), "--seeds", "0"]),
        ]
    for name, options in groups:
        print(f"Running {name}...", flush=True)
        subprocess.run([*common, "--output", str(output / name), *options], cwd=ROOT, check=True)
    subprocess.run([sys.executable, str(ROOT / "scripts/legacy/set1_analyze.py"),
                    "--results", str(output / "main"), "--charts", str(output / "charts")],
                   cwd=ROOT, check=True)
    if args.supplemental:
        subprocess.run([sys.executable, str(ROOT / "scripts/legacy/set1_analyze_supplemental.py"),
                        "--results-root", str(output),
                        "--output-json", str(output / "supplemental_summary.json"),
                        "--output-md", str(output / "supplemental_results.md")],
                       cwd=ROOT, check=True)
    print(f"Finished. Measurements are in {output}")
    print("Wall-clock stopping makes exact numerical reproduction machine-dependent; compare using the saved environment receipts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
