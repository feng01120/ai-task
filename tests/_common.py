"""Shared helpers for the unittest suite (stdlib only)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def sample_task(template_id: str = "tech-survey", inputs: dict | None = None) -> dict:
    """Instantiate a task from a template using its sample_inputs by default."""
    from ai_task import template as template_mod

    tpl = template_mod.load_template(ROOT, template_id)
    return template_mod.instantiate(tpl, dict(inputs) if inputs is not None else dict(tpl["sample_inputs"]))