"""Tests for offline reproduction and the evaluation gate."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from tests._common import ROOT
from ai_task import evaluate as evaluate_mod
from ai_task import reproduce as reproduce_mod
from ai_task import skill as skill_mod
from ai_task import template as template_mod
from ai_task.util import read_json

SAMPLE_RUN = ROOT / "runs" / "sample-tech-survey"


class ReproduceTests(unittest.TestCase):
    def test_sample_run_exists(self) -> None:
        self.assertTrue((SAMPLE_RUN / "run.json").is_file(), "run `python scripts/ai-task.py demo --force` first")
        self.assertTrue((SAMPLE_RUN / "manifest.json").is_file())

    def test_sample_run_reproduces_offline(self) -> None:
        res = reproduce_mod.reproduce_run(ROOT, str(SAMPLE_RUN))
        self.assertTrue(res["ok"], res["diffs"])
        names = [c["name"] for c in res["checks"]]
        self.assertEqual(names, [
            "manifest_hash.input", "manifest_hash.evidence", "manifest_hash.output",
            "evidence.normalized_equal", "output.equal", "evidence.valid",
        ])

    def test_tampered_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-repro-") as tmp:
            dst = Path(tmp) / "tampered-run"
            shutil.copytree(SAMPLE_RUN, dst)
            out_path = dst / "output.md"
            original = out_path.read_text(encoding="utf-8")
            out_path.write_text(original.replace("## 结论", "## 被篡改的结论", 1), encoding="utf-8")
            res = reproduce_mod.reproduce_run(ROOT, str(dst))
            self.assertFalse(res["ok"])
            failed = [c["name"] for c in res["checks"] if not c["ok"]]
            self.assertIn("manifest_hash.output", failed)
            self.assertIn("output.equal", failed)
            self.assertTrue(res["diffs"])


class EvalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="ai-task-eval-")
        cls.out_dir = Path(cls._tmp.name)
        cls.report = evaluate_mod.run_eval(ROOT, out_dir=cls.out_dir, update_baseline=False)
        cls.tasks = evaluate_mod.load_eval_tasks(ROOT)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_eval_set_shape(self) -> None:
        self.assertEqual(len(self.tasks), 24)
        tpl_ids = {e["id"] for e in template_mod.load_index(ROOT)}
        skill_ids = {s["id"] for s in skill_mod.load_skills(ROOT)}
        seen: set[str] = set()
        covered: set[str] = set()
        for row in self.tasks:
            self.assertNotIn(row["id"], seen, "duplicate eval task id")
            seen.add(row["id"])
            self.assertIn(row["template"], tpl_ids)
            self.assertTrue(row.get("inputs"))
            self.assertTrue(row.get("expected_skills"))
            self.assertTrue(row.get("failure_modes"))
            self.assertTrue(set(row["expected_skills"]) <= skill_ids, row["expected_skills"])
            covered.update(row["expected_skills"])
        self.assertEqual(set(tpl_ids), {r["template"] for r in self.tasks})
        self.assertEqual(covered, skill_ids)

    def test_gate_passes_and_metrics_are_complete(self) -> None:
        self.assertTrue(self.report["gate_passed"], self.report["gate"])
        m = self.report["metrics"]
        self.assertEqual(m["tasks"], 24)
        self.assertEqual(m["completed"], 24)
        self.assertEqual(m["completion_rate"], 1.0)
        self.assertGreaterEqual(m["skill_top3_hit_rate"], self.report["thresholds"]["skill_top3_hit_rate"])
        self.assertGreaterEqual(m["citation_traceability_rate"], self.report["thresholds"]["citation_traceability_rate"])
        self.assertEqual(m["rework_rate"], 0.0)
        self.assertEqual(m["tokens"], 0)
        self.assertEqual(m["cost_usd"], 0.0)
        self.assertGreater(m["avg_latency_ms"], 0)
        self.assertEqual(self.report["failures"], [])

    def test_report_artifacts_are_written(self) -> None:
        self.assertTrue((self.out_dir / "report.json").is_file())
        md = (self.out_dir / "report.md").read_text(encoding="utf-8")
        self.assertIn("# Evaluation report", md)
        self.assertIn("skill_top3_hit_rate", md)
        self.assertIn("eval-tech-001", md)

    def test_baseline_matches_gate(self) -> None:
        baseline = read_json(ROOT / "eval" / "baseline.json")
        self.assertEqual(baseline["schema_version"], "1.0.0")
        for key in ("completion_rate", "skill_top3_hit_rate", "citation_traceability_rate"):
            self.assertIn(key, baseline["thresholds"])
        self.assertGreaterEqual(baseline["last_report"]["completion_rate"], baseline["thresholds"]["completion_rate"])
        self.assertGreaterEqual(
            baseline["last_report"]["skill_top3_hit_rate"],
            baseline["thresholds"]["skill_top3_hit_rate"],
        )

    def test_baseline_is_deterministic(self) -> None:
        baseline = read_json(ROOT / "eval" / "baseline.json")
        last = baseline["last_report"]
        for key in ("generated_at", "avg_latency_ms"):
            self.assertNotIn(key, last, "tracked baseline must not store wall-clock fields")
        for key in ("tasks", "completed", "completion_rate", "skill_top3_hit_rate",
                    "citation_traceability_rate", "rework_rate", "tokens", "cost_usd"):
            self.assertIn(key, last)

    def test_update_baseline_keeps_worktree_clean(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-baseline-") as tmp:
            root = Path(tmp) / "repo"
            shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", "__pycache__"))
            before = read_json(root / "eval" / "baseline.json")
            evaluate_mod.run_eval(root, out_dir=Path(tmp) / "eval-out", update_baseline=True)
            after = read_json(root / "eval" / "baseline.json")
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()