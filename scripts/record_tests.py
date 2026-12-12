"""Run the test suite and write a receipt for the report.

Usage: python scripts/record_tests.py

Writes results/test_receipt.json (counts, code hash, time) and results/test_log.txt
(the full pytest output). scripts/report/build_report.py cites the receipt.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "suite"))
from evaluate import code_digest  # noqa: E402


def main() -> int:
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = proc.stdout + proc.stderr
    (ROOT / "results" / "test_log.txt").write_text(out, encoding="utf-8", newline="\n")
    tail = out.strip().splitlines()[-1] if out.strip() else ""
    count = lambda word: int(m.group(1)) if (m := re.search(rf"(\d+) {word}", tail)) else 0  # noqa: E731
    receipt = {
        "passed": count("passed"),
        "failed": count("failed") + count("error"),
        "skipped": count("skipped"),
        "subtests_passed": count("subtests passed"),
        "exit_code": proc.returncode,
        "command": "python -m pytest -q",
        "summary_line": tail,
        "code_sha256": code_digest(),
        "python": platform.python_version(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "test_log": "results/test_log.txt",
    }
    (ROOT / "results" / "test_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(tail)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
