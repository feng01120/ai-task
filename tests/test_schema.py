"""Tests for the dependency-free JSON Schema validator and schema fixtures."""

from __future__ import annotations

import copy
import unittest

from tests._common import ROOT
from ai_task import miniyaml
from ai_task.errors import SchemaValidationError
from ai_task.schema import SCHEMA_NAMES, load_schema, validate_named, validate_or_raise
from ai_task.util import read_json


class SchemaTests(unittest.TestCase):
    def test_schema_registry_matches_files(self) -> None:
        registry = miniyaml.load_file(ROOT / "schemas" / "index.yaml")
        names = [entry["name"] for entry in registry["schemas"]]
        self.assertEqual(names, list(SCHEMA_NAMES))
        for entry in registry["schemas"]:
            self.assertTrue((ROOT / "schemas" / entry["file"]).is_file())
            self.assertEqual(load_schema(ROOT, entry["name"])["schema_version"], registry["schema_version"])

    def test_fixtures(self) -> None:
        base = ROOT / "fixtures" / "schema"
        seen: dict[str, set[str]] = {}
        for kind in SCHEMA_NAMES:
            kdir = base / kind
            self.assertTrue(kdir.is_dir(), f"missing {kdir}")
            valid = sorted(kdir.glob("valid_*.json"))
            invalid = sorted(kdir.glob("invalid_*.json"))
            self.assertTrue(valid, f"no valid fixtures for {kind}")
            self.assertTrue(invalid, f"no invalid fixtures for {kind}")
            seen[kind] = set()
            for path in valid:
                errs = validate_named(read_json(path), ROOT, kind)
                self.assertEqual(errs, [], f"{kind}/{path.name} should be valid")
                seen[kind].add(path.name)
            for path in invalid:
                errs = validate_named(read_json(path), ROOT, kind)
                self.assertTrue(errs, f"{kind}/{path.name} should be rejected")
        self.assertEqual(len(seen), len(SCHEMA_NAMES))

    def test_unknown_schema_name(self) -> None:
        with self.assertRaises(SchemaValidationError):
            validate_named({}, ROOT, "nope")

    def test_validate_or_raise_reports_errors(self) -> None:
        bad = read_json(ROOT / "fixtures" / "schema" / "task" / "invalid_missing_goal.json")
        with self.assertRaises(SchemaValidationError) as ctx:
            validate_or_raise(bad, ROOT, "task", label="demo task")
        self.assertIn("demo task", str(ctx.exception))
        self.assertIn("goal", str(ctx.exception))

    def test_date_time_format_is_checked(self) -> None:
        doc = read_json(ROOT / "fixtures" / "schema" / "run" / "valid_min.json")
        self.assertEqual(validate_named(doc, ROOT, "run"), [])
        broken = copy.deepcopy(doc)
        broken["created_at"] = "26/12/2026"
        errs = validate_named(broken, ROOT, "run")
        self.assertTrue(any("created_at" in e for e in errs), errs)

    def test_uri_format_is_checked(self) -> None:
        doc = read_json(ROOT / "fixtures" / "schema" / "evidence" / "valid_min.json")
        self.assertEqual(validate_named(doc, ROOT, "evidence"), [])
        broken = copy.deepcopy(doc)
        broken["sources"][0]["url"] = "ftp://example.org/x"
        errs = validate_named(broken, ROOT, "evidence")
        self.assertTrue(any("url" in e for e in errs), errs)

    def test_unique_items_is_checked(self) -> None:
        from ai_task.schema import validate

        schema = {"type": "object", "properties": {"xs": {"type": "array", "uniqueItems": True}}}
        self.assertEqual(validate({"xs": [1, 2]}, schema), [])
        self.assertTrue(validate({"xs": [1, 1]}, schema))


if __name__ == "__main__":
    unittest.main()