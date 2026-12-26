#!/usr/bin/env python3
"""Environment bootstrap check for ai-task.

Verifies the interpreter version and repository layout, prints the version and
root, and shows the three commands that exercise the framework.  It installs
nothing and changes nothing: ai-task has no third-party dependencies.

Usage:
    python scripts/bootstrap.py
    python scripts/bootstrap.py --run-check   # also run scripts/check.py
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_task import __version__  # noqa: E402
from ai_task.util import find_repo_root  # noqa: E402

MIN_PYTHON = (3, 11)

REQUIRED = [
    "schemas/task.schema.json", "templates/index.yaml", "skills/index.yaml",
    "config/default.yaml", "fixtures/corpus", "eval/tasks.yaml", "scripts/ai-task.py",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ai-task bootstrap check")
    parser.add_argument("--run-check", action="store_true", help="also run scripts/check.py")
    args = parser.parse_args(argv)

    problems: list[str] = []
    if sys.version_info < MIN_PYTHON:
        problems.append(f"Python {sys.version_info.major}.{sys.version_info.minor} < {MIN_PYTHON[0]}.{MIN_PYTHON[1]}")
    for rel in REQUIRED:
        if not (ROOT / rel).exists():
            problems.append(f"missing {rel}")
    try:
        detected = find_repo_root(ROOT)
        if detected != ROOT:
            problems.append(f"repo root mismatch: {detected}")
    except FileNotFoundError as exc:
        problems.append(str(exc))

    print(f"ai-task {__version__}")
    print(f"python  {sys.version.split()[0]} ({sys.executable})")
    print(f"root    {ROOT}")
    print(f"deps    stdlib only (no pip install required)")

    if problems:
        print("\nbootstrap FAILED:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\nbootstrap OK — repository is ready\n")
    print("Try it:")
    print("  python scripts/ai-task.py template list")
    print("  python scripts/ai-task.py demo --force")
    print("  python scripts/eval.py")
    print("  python scripts/check.py")

    if args.run_check:
        print("\n--- running scripts/check.py ---")
        return subprocess.call([sys.executable, str(ROOT / "scripts" / "check.py")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())