"""Skill index loading, validation and deterministic routing.

Routing order (docs/skills.md):
  1. task.skills_allowed filter
  2. when_not_to_use (disable) filter
  3. preconditions filter
  4. permissions + cost filter
  5. keyword recall (English words + CJK bigrams) and trigger phrases
  6. Top-K candidates, each with a rationale
  7. risk gate: high-risk skills are never auto-activated
  8. confirmation is recorded separately (see run.confirm_skills)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from . import miniyaml
from .errors import NotFoundError
from .schema import validate_named
from .util import token_set

COST_RANK = {"low": 1, "medium": 2, "high": 3}
DEFAULT_PERMISSIONS = frozenset({"read", "local"})


def _index_file(root: os.PathLike | str) -> Path:
    return Path(root) / "skills" / "index.yaml"


def load_index(root: os.PathLike | str) -> list[dict]:
    data = miniyaml.load_file(_index_file(root)) or {}
    entries = data.get("skills") or []
    return entries


def load_skills(root: os.PathLike | str) -> list[dict]:
    skills: list[dict] = []
    for entry in load_index(root):
        path = Path(root) / "skills" / entry["file"]
        if not path.is_file():
            raise NotFoundError(f"skill file missing: {path}")
        skill = miniyaml.load_file(path)
        skill["_file"] = entry["file"]
        skills.append(skill)
    return skills


def validate_skills(root: os.PathLike | str) -> dict[str, list[str]]:
    report: dict[str, list[str]] = {}
    seen: set[str] = set()
    for entry in load_index(root):
        sid = entry.get("id", "")
        try:
            skill = miniyaml.load_file(Path(root) / "skills" / entry["file"])
        except Exception as exc:  # noqa: BLE001
            report[sid] = [f"failed to load: {exc}"]
            continue
        errs = validate_named(skill, root, "skill")
        if sid != skill.get("id"):
            errs.append(f"index id {sid!r} != file id {skill.get('id')!r}")
        if sid in seen:
            errs.append("duplicate skill id")
        seen.add(sid)
        report[sid] = errs
    return report


# ---------------------------------------------------------------------------
# Text assembly
# ---------------------------------------------------------------------------

def _flatten(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(_flatten(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_flatten(v) for v in value)
    if value is None:
        return ""
    return str(value)


def task_text(task: dict) -> str:
    parts = [
        str(task.get("name", "")),
        str(task.get("goal", "")),
        _flatten(task.get("inputs", {})),
        " ".join(task.get("steps", []) or []),
        " ".join(task.get("constraints", []) or []),
        " ".join(task.get("checklist", []) or []),
        " ".join(task.get("evidence_required", []) or []),
    ]
    return "\n".join(p for p in parts if p)


def skill_text(skill: dict) -> str:
    parts = [
        str(skill.get("name", "")),
        str(skill.get("description", "")),
        " ".join(skill.get("when_to_use", []) or []),
    ]
    return "\n".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------

def _preconditions_ok(preconditions: list[str], task: dict, evidence_present: bool) -> tuple[bool, str]:
    inputs = task.get("inputs") or {}
    for pre in preconditions or []:
        if pre.startswith("input:"):
            key = pre.split(":", 1)[1].strip()
            if not inputs.get(key):
                return False, f"missing input {key!r}"
        elif pre == "evidence_pack":
            if not evidence_present:
                return False, "evidence_pack required"
        elif pre in ("", "always", "true"):
            continue
        else:
            return False, f"unknown precondition {pre!r}"
    return True, ""


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

def route(
    task: dict,
    skills: list[dict],
    topk: int = 3,
    offline: bool = True,
    budget: str = "high",
    evidence_present: bool = False,
    permissions_granted: set[str] | None = None,
    allow_high_risk: bool = False,
) -> dict:
    """Return routing result: candidates (TopK) + excluded skills with reasons."""
    if permissions_granted is None:
        permissions_granted = set(DEFAULT_PERMISSIONS)
        if not offline:
            permissions_granted.add("network")

    text = task_text(task)
    text_l = text.lower()
    task_tokens = token_set(text)
    allowed = set(task.get("skills_allowed") or [])

    excluded: list[dict] = []
    scored: list[dict] = []

    for skill in skills:
        sid = skill["id"]

        if allowed and sid not in allowed:
            excluded.append({"skill_id": sid, "reason": "not listed in task.skills_allowed"})
            continue

        disabled = [p for p in (skill.get("when_not_to_use") or []) if p and p.lower() in text_l]
        if disabled:
            excluded.append({"skill_id": sid, "reason": f"when_not_to_use: {disabled[0]}"})
            continue

        ok, why = _preconditions_ok(skill.get("preconditions") or [], task, evidence_present)
        if not ok:
            excluded.append({"skill_id": sid, "reason": f"precondition: {why}"})
            continue

        missing_perm = [p for p in (skill.get("permissions") or []) if p not in permissions_granted]
        if missing_perm:
            excluded.append({"skill_id": sid, "reason": f"permission: {missing_perm[0]}"})
            continue

        if COST_RANK.get(skill.get("cost", "low"), 1) > COST_RANK.get(budget, 3):
            excluded.append({"skill_id": sid, "reason": "cost exceeds budget"})
            continue

        skill_tokens = token_set(skill_text(skill))
        overlap = sorted(task_tokens & skill_tokens)
        phrase_hits = [p for p in (skill.get("when_to_use") or []) if len(p) >= 2 and p.lower() in text_l]
        score = len(overlap) + 3 * len(phrase_hits)
        if score <= 0:
            excluded.append({"skill_id": sid, "reason": "no keyword match"})
            continue

        rationale_parts = []
        if phrase_hits:
            rationale_parts.append("触发短语: " + "；".join(phrase_hits))
        if overlap:
            rationale_parts.append("命中关键词: " + ", ".join(overlap[:10]))
        risk = skill.get("risk", "low")
        scored.append({
            "skill_id": sid,
            "name": skill.get("name", sid),
            "score": score,
            "matched_tokens": overlap,
            "matched_phrases": phrase_hits,
            "rationale": " | ".join(rationale_parts),
            "cost": skill.get("cost", "low"),
            "risk": risk,
            "activatable": not (risk == "high" and not allow_high_risk),
        })

    scored.sort(key=lambda c: (-c["score"], c["skill_id"]))
    candidates = scored[:topk]
    return {
        "schema_version": "1.0.0",
        "task_id": task.get("task_id"),
        "top_k": topk,
        "offline": offline,
        "candidates": candidates,
        "excluded": excluded,
        "high_risk_candidates": [c["skill_id"] for c in candidates if not c["activatable"]],
        "confirmation_required": True,
    }


def build_selection(route_result: dict, confirm: bool, selected_ids: list[str] | None = None,
                    confirmed_by: str = "user", override_reason: str = "",
                    high_risk_confirm: bool = False) -> dict:
    """Turn a routing result into the ``skills_used.yaml`` record.

    ``confirm=False`` records candidates only and leaves ``confirmed`` false.
    ``selected_ids`` is a manual override (recorded with override_reason).
    High-risk candidates are never selected unless ``high_risk_confirm=True``
    (explicit human confirmation, recorded in the selection).
    """
    candidates = route_result.get("candidates", [])
    by_id = {c["skill_id"]: c for c in candidates}
    high_risk = set(route_result.get("high_risk_candidates", []))
    blocked = set() if high_risk_confirm else set(high_risk)

    if selected_ids:
        selected = [s for s in selected_ids if s in by_id and s not in blocked]
        override = True
    else:
        selected = [c["skill_id"] for c in candidates if c["skill_id"] not in blocked]
        override = False

    return {
        "schema_version": "1.0.0",
        "task_id": route_result.get("task_id"),
        "generated_at": route_result.get("generated_at"),
        "candidates": candidates,
        "selected": selected if confirm else [],
        "confirmed": bool(confirm),
        "confirmed_by": confirmed_by if confirm else None,
        "override": override,
        "override_reason": override_reason if override else "",
        "high_risk_candidates": sorted(high_risk),
        "high_risk_confirmed": bool(high_risk_confirm),
        "excluded": route_result.get("excluded", []),
    }