#!/usr/bin/env python3
"""Repository-local launcher for the ai-task CLI.

Usage: python scripts/ai-task.py <command> [options]

Adds ``../src`` to sys.path so the CLI can run from a plain checkout without
installing the package.  ``pip install -e .`` also exposes an ``ai-task``
console script (see pyproject.toml).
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
    raise SystemExit(main())