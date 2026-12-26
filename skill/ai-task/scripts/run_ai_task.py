#!/usr/bin/env python3
"""Run the bundled ai-task CLI from any working directory.

The skill ships its own self-contained ai-task runtime under ``scripts/ai-task``
(``src/``, ``config/``, ``templates/``, ``skills/``, ``schemas/``, ``fixtures/``).
This wrapper points ``AI_TASK_HOME`` at that runtime and delegates to the normal
CLI, so relative paths given on the command line (``--input-file``,
``--out``, ``--file``, ``run_dir``) still resolve against the caller's working
directory. Pass the global ``--root <dir>`` to use another ai-task data root.

Usage:
    python run_ai_task.py <command> [options]
    python run_ai_task.py --version
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent / "ai-task"
SRC = RUNTIME / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
os.environ.setdefault("AI_TASK_HOME", str(RUNTIME))

from ai_task.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())