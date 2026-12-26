"""Tests for the dependency-free YAML subset parser/serializer."""

from __future__ import annotations

import unittest

from tests import _common  # noqa: F401  (adds src/ to sys.path)
from ai_task import miniyaml
from ai_task.miniyaml import YamlError

SAMPLE = """
# a comment line
name: "demo"
count: 3
ratio: 0.5
flag: true
none: null
tags: [alpha, beta, "gamma"]
nums: [1, 2, 3]
items:
  - id: a
    when: "x: y"
  - id: b
nested:
  a: 1
  b:
    - z
text: |
  line1
  line2
""".strip()


class MiniYamlTests(unittest.TestCase):
    def test_scalars_mapping_sequence(self) -> None:
        d = miniyaml.load(SAMPLE)
        self.assertEqual(d["name"], "demo")
        self.assertEqual(d["count"], 3)
        self.assertEqual(d["ratio"], 0.5)
        self.assertIs(d["flag"], True)
        self.assertIsNone(d["none"])
        self.assertEqual(d["items"][0], {"id": "a", "when": "x: y"})
        self.assertEqual(d["items"][1], {"id": "b"})
        self.assertEqual(d["nested"]["b"], ["z"])
        self.assertEqual(d["text"], "line1\nline2\n")

    def test_flow_sequences(self) -> None:
        d = miniyaml.load(SAMPLE)
        self.assertEqual(d["tags"], ["alpha", "beta", "gamma"])
        self.assertEqual(d["nums"], [1, 2, 3])

    def test_flow_sequence_unquoted_and_quoted_items(self) -> None:
        d = miniyaml.load('skills: [comparison-matrix, local-corpus-search, "fact-check"]\nempty: []\n')
        self.assertEqual(d["skills"], ["comparison-matrix", "local-corpus-search", "fact-check"])
        self.assertEqual(d["empty"], [])

    def test_single_quoted_string_escape(self) -> None:
        d = miniyaml.load("msg: 'it''s fine'\n")
        self.assertEqual(d["msg"], "it's fine")

    def test_comments_after_values(self) -> None:
        d = miniyaml.load("a: 1  # trailing comment\nb: \"x # not a comment\"\n")
        self.assertEqual(d["a"], 1)
        self.assertEqual(d["b"], "x # not a comment")

    def test_round_trip_dump_load(self) -> None:
        d = miniyaml.load(SAMPLE)
        out = miniyaml.dump(d)
        self.assertEqual(miniyaml.load(out), d)

    def test_tab_indentation_rejected(self) -> None:
        with self.assertRaises(YamlError):
            miniyaml.load("a:\n\tb: 1\n")

    def test_flow_mapping_must_be_json(self) -> None:
        with self.assertRaises(YamlError):
            miniyaml.load("a: {x: 1}\n")

    def test_trailing_content_rejected(self) -> None:
        with self.assertRaises(YamlError):
            miniyaml.load("a: 1\n  b: 2\n")


if __name__ == "__main__":
    unittest.main()