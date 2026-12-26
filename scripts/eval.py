#!/usr/bin/env python3
"""Run the public evaluation set (thin wrapper around `ai-task eval`).

Usage:
    python scripts/eval.py
    python scripts/eval.py --update-baseline
    python scripts/eval.py --out /tmp/ai-task-eval
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_task.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["--root", str(ROOT), "eval", *sys.argv[1:]]))