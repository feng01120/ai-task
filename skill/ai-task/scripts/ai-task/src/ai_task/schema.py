"""A small, dependency-free JSON Schema (draft 2020-12 subset) validator.

Supported keywords: type, required, properties, additionalProperties, items,
enum, const, pattern, minLength, maxLength, minimum, maximum, minItems,
maxItems, uniqueItems, format (date-time / date / uri), $ref (#/$defs/...),
allOf, anyOf, oneOf.

Unknown keywords are ignored so the schema files can carry documentation
fields such as ``schema_version`` and ``compatibility``.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from .errors import SchemaValidationError
from .util import read_json

SCHEMA_NAMES = ("task", "skill", "evidence", "run")

_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def schema_path(root: os.PathLike | str, name: str) -> Path:
    return Path(root) / "schemas" / f"{name}.schema.json"


def load_schema(root: os.PathLike | str, name: str) -> dict:
    if name not in SCHEMA_NAMES:
        raise SchemaValidationError(f"unknown schema name: {name!r} (expected one of {SCHEMA_NAMES})")
    return read_json(schema_path(root, name))


def validate(instance: Any, schema: dict, root_schema: dict | None = None) -> list[str]:
    """Validate ``instance`` against ``schema``; return a list of error strings."""
    root_schema = root_schema if root_schema is not None else schema
    errors: list[str] = []
    _validate(instance, schema, root_schema, "$", errors)
    return errors


def validate_named(instance: Any, root: os.PathLike | str, name: str) -> list[str]:
    schema = load_schema(root, name)
    return validate(instance, schema, schema)


def validate_or_raise(instance: Any, root: os.PathLike | str, name: str, label: str = "document") -> None:
    errors = validate_named(instance, root, name)
    if errors:
        head = "\n  - ".join(errors[:12])
        more = f"\n  ... and {len(errors) - 12} more" if len(errors) > 12 else ""
        raise SchemaValidationError(f"{label} failed {name} schema validation:\n  - {head}{more}")


def _type_of(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return _type_of(value) == expected


def _resolve_ref(ref: str, root_schema: dict) -> dict:
    if not ref.startswith("#/"):
        raise SchemaValidationError(f"unsupported $ref: {ref!r}")
    node: Any = root_schema
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[part]
    return node


def _fmt_ok(value: str, fmt: str) -> bool:
    if fmt == "date-time":
        return bool(_DATETIME_RE.match(value))
    if fmt == "date":
        return bool(_DATE_RE.match(value))
    if fmt == "uri":
        return value.startswith(("http://", "https://", "file://", "repo://"))
    return True


def _validate(value: Any, schema: dict, root_schema: dict, path: str, errors: list[str]) -> None:
    if not isinstance(schema, dict):
        return

    if "$ref" in schema:
        _validate(value, _resolve_ref(schema["$ref"], root_schema), root_schema, path, errors)
        return

    if "type" in schema:
        expected = schema["type"]
        allowed = expected if isinstance(expected, list) else [expected]
        if not any(_matches_type(value, t) for t in allowed):
            errors.append(f"{path}: expected type {expected}, got {_type_of(value)}")
            return

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: string longer than maxLength {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: string {value!r} does not match pattern {schema['pattern']!r}")
        if "format" in schema and not _fmt_ok(value, schema["format"]):
            errors.append(f"{path}: value {value!r} is not a valid {schema['format']}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} > maximum {schema['maximum']}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: array has {len(value)} items, minItems is {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: array has {len(value)} items, maxItems is {schema['maxItems']}")
        if schema.get("uniqueItems"):
            seen = {json.dumps(v, sort_keys=True, ensure_ascii=False) for v in value}
            if len(seen) != len(value):
                errors.append(f"{path}: array items are not unique")
        if "items" in schema:
            for i, item in enumerate(value):
                _validate(item, schema["items"], root_schema, f"{path}[{i}]", errors)

    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required property {req!r}")
        props = schema.get("properties", {})
        for key, sub in props.items():
            if key in value:
                _validate(value[key], sub, root_schema, f"{path}.{key}", errors)
        additional = schema.get("additionalProperties", True)
        for key in value:
            if key in props:
                continue
            if additional is False:
                errors.append(f"{path}: additional property {key!r} is not allowed")
            elif isinstance(additional, dict):
                _validate(value[key], additional, root_schema, f"{path}.{key}", errors)

    if "allOf" in schema:
        for sub in schema["allOf"]:
            _validate(value, sub, root_schema, path, errors)

    if "anyOf" in schema:
        if not any(not validate(value, sub, root_schema) for sub in schema["anyOf"]):
            errors.append(f"{path}: value does not match any of the anyOf schemas")

    if "oneOf" in schema:
        matches = sum(1 for sub in schema["oneOf"] if not validate(value, sub, root_schema))
        if matches != 1:
            errors.append(f"{path}: value matches {matches} of the oneOf schemas (expected exactly 1)")