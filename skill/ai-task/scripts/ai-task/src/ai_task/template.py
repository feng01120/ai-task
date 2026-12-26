"""Task template loading, validation and instantiation."""

from __future__ import annotations

import copy
import os
import string
from pathlib import Path
from typing import Any

from . import miniyaml
from .errors import NotFoundError, ValidationError
from .util import hash_obj, utc_now
from .version import SCHEMA_VERSION


REQUIRED_TEMPLATE_FIELDS = (
    "schema_version",
    "id",
    "name",
    "description",
    "goal",
    "inputs",
    "constraints",
    "steps",
    "checklist",
    "evidence_required",
    "skills_allowed",
    "acceptance",
    "output_format",
    "sample_inputs",
)


def _index_file(root: os.PathLike | str) -> Path:
    return Path(root) / "templates" / "index.yaml"


def load_index(root: os.PathLike | str) -> list[dict]:
    data = miniyaml.load_file(_index_file(root)) or {}
    entries = data.get("templates") or []
    if not isinstance(entries, list):
        raise ValidationError("templates/index.yaml: 'templates' must be a list")
    return entries


def load_template(root: os.PathLike | str, template_id: str) -> dict:
    for entry in load_index(root):
        if entry.get("id") == template_id:
            path = Path(root) / "templates" / entry["file"]
            if not path.is_file():
                raise NotFoundError(f"template file missing: {path}")
            tpl = miniyaml.load_file(path)
            tpl["_file"] = entry["file"]
            return tpl
    known = ", ".join(e.get("id", "?") for e in load_index(root))
    raise NotFoundError(f"unknown template: {template_id!r} (available: {known})")


def load_all_templates(root: os.PathLike | str) -> list[dict]:
    return [load_template(root, e["id"]) for e in load_index(root)]


def validate_template(tpl: dict, filename: str | None = None) -> list[str]:
    errors: list[str] = []
    for field in REQUIRED_TEMPLATE_FIELDS:
        if field not in tpl:
            errors.append(f"missing field: {field}")
    if errors:
        return errors
    if tpl.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION!r}, got {tpl.get('schema_version')!r}")
    if filename and tpl["id"] != filename:
        errors.append(f"id {tpl['id']!r} does not match filename {filename!r}")
    for key in ("id", "name", "description", "goal", "output_format"):
        if not isinstance(tpl[key], str) or not tpl[key].strip():
            errors.append(f"field {key!r} must be a non-empty string")
    if not isinstance(tpl["inputs"], list) or not tpl["inputs"]:
        errors.append("'inputs' must be a non-empty list")
    else:
        for i, item in enumerate(tpl["inputs"]):
            if not isinstance(item, dict) or not item.get("name"):
                errors.append(f"inputs[{i}] must be an object with a 'name'")
    for key in ("steps", "checklist", "evidence_required", "skills_allowed"):
        value = tpl[key]
        if not isinstance(value, list) or not value:
            errors.append(f"field {key!r} must be a non-empty list")
        elif not all(isinstance(x, str) and x.strip() for x in value):
            errors.append(f"field {key!r} must contain non-empty strings")
    if not isinstance(tpl["constraints"], list):
        errors.append("'constraints' must be a list")
    if not isinstance(tpl["sample_inputs"], dict) or not tpl["sample_inputs"]:
        errors.append("'sample_inputs' must be a non-empty object")
    else:
        for inp in tpl["inputs"] if isinstance(tpl["inputs"], list) else []:
            name = inp.get("name")
            if inp.get("required") and name not in tpl["sample_inputs"]:
                errors.append(f"sample_inputs is missing required input {name!r}")
    acceptance = tpl["acceptance"]
    if not isinstance(acceptance, list) or not acceptance:
        errors.append("'acceptance' must be a non-empty list")
    else:
        has_check = False
        for i, item in enumerate(acceptance):
            if not isinstance(item, dict) or not item.get("id") or not item.get("criterion"):
                errors.append(f"acceptance[{i}] must have 'id' and 'criterion'")
                continue
            if item.get("check"):
                has_check = True
        if not has_check:
            errors.append("at least one acceptance item must define a machine-checkable 'check'")
    # placeholders used in goal must be declared inputs
    declared = {i.get("name") for i in tpl["inputs"] if isinstance(i, dict)}
    for field in (tpl["goal"], tpl["name"]):
        for _lit, fld, _spec, _conv in string.Formatter().parse(field):
            if fld is None:
                continue
            key = fld.split(".")[0].split("[")[0]
            if key not in declared:
                errors.append(f"placeholder {{{key}}} in template text is not a declared input")
    return errors


def validate_all(root: os.PathLike | str) -> dict[str, list[str]]:
    report: dict[str, list[str]] = {}
    for entry in load_index(root):
        tid = entry.get("id", "")
        try:
            tpl = load_template(root, tid)
            report[tid] = validate_template(tpl, filename=tid)
        except Exception as exc:  # noqa: BLE001 - report, do not crash validation
            report[tid] = [f"failed to load: {exc}"]
    return report


def render_text(text: str, inputs: dict) -> str:
    """Substitute ``{name}`` placeholders whose names exist in inputs.

    Unknown placeholders are left verbatim (they may be filled later).
    """
    if not isinstance(text, str):
        return text
    try:
        parsed = list(string.Formatter().parse(text))
    except ValueError:
        return text
    out: list[str] = []
    for literal, field, spec, conv in parsed:
        out.append(literal)
        if field is None:
            continue
        key = field.split(".")[0].split("[")[0]
        if key in inputs and inputs[key] is not None:
            out.append(str(inputs[key]))
        else:
            raw = "{" + field
            if conv:
                raw += "!" + conv
            if spec:
                raw += ":" + spec
            raw += "}"
            out.append(raw)
    return "".join(out)


def instantiate(template: dict, inputs: dict, name: str | None = None) -> dict:
    """Create a task instance (task.schema.json shape, status=draft)."""
    if not isinstance(inputs, dict):
        raise ValidationError("inputs must be an object")

    missing = [
        i["name"]
        for i in template.get("inputs", [])
        if i.get("required") and (i["name"] not in inputs or inputs[i["name"]] in (None, ""))
    ]
    if missing:
        raise ValidationError(f"missing required input(s): {', '.join(missing)}")

    sanitized_inputs = dict(inputs)
    for spec in template.get("inputs", []):
        key = spec["name"]
        if key not in sanitized_inputs and "default" in spec:
            sanitized_inputs[key] = spec["default"]

    task_name = render_text(name or template["name"], sanitized_inputs)
    goal = render_text(template["goal"], sanitized_inputs)
    acceptance = []
    for item in template["acceptance"]:
        entry = {"id": item["id"], "criterion": render_text(item["criterion"], sanitized_inputs)}
        if item.get("check"):
            entry["check"] = item["check"]
        acceptance.append(entry)

    seed = {"template_id": template["id"], "inputs": sanitized_inputs, "name": task_name}
    task_id = f"task-{template['id']}-{hash_obj(seed)[:8]}"
    now = utc_now()
    task = {
        "schema_version": SCHEMA_VERSION,
        "task_id": task_id,
        "template_id": template["id"],
        "name": task_name,
        "goal": goal,
        "inputs": sanitized_inputs,
        "constraints": [render_text(x, sanitized_inputs) for x in template["constraints"]],
        "steps": [render_text(x, sanitized_inputs) for x in template["steps"]],
        "checklist": [render_text(x, sanitized_inputs) for x in template["checklist"]],
        "evidence_required": [render_text(x, sanitized_inputs) for x in template["evidence_required"]],
        "skills_allowed": list(template["skills_allowed"]),
        "acceptance": acceptance,
        "output_format": template["output_format"],
        "status": "draft",
        "created_at": now,
        "updated_at": now,
        "evidence_ref": None,
        "run_id": None,
        "blocked_reason": None,
    }
    return task