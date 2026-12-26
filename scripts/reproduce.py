#!/usr/bin/env python3
"""Reproduce one recorded run offline (thin wrapper around `ai-task reproduce`).

Usage:
    python scripts/reproduce.py technical-survey
    python scripts/reproduce.py runs/sample-tech-survey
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
    raise SystemExit(main(["--root", str(ROOT), "reproduce", *sys.argv[1:]]))