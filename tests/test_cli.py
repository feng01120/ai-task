"""End-to-end tests of the CLI entry points (in-process, captured stdout)."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from tests._common import ROOT
from ai_task.cli import main
from ai_task.util import read_json


def run_cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(["--root", str(ROOT), *args])
    return rc, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_template_list_and_show(self) -> None:
        rc, out, _ = run_cli("template", "list")
        self.assertEqual(rc, 0)
        for tid in ("tech-survey", "codebase-plan", "troubleshoot"):
            self.assertIn(tid, out)

        rc, out, _ = run_cli("template", "show", "tech-survey")
        self.assertEqual(rc, 0)
        self.assertIn('"id": "tech-survey"', out)

    def test_skill_list_and_validate(self) -> None:
        rc, out, _ = run_cli("skill", "list")
        self.assertEqual(rc, 0)
        self.assertIn("comparison-matrix", out)
        self.assertIn("repo-patch-write", out)

        rc, out, _ = run_cli("skill", "validate")
        self.assertEqual(rc, 0)
        self.assertNotIn("FAIL", out)
        self.assertEqual(out.count("OK   "), 9)

    def test_schema_validate_ok_and_fail(self) -> None:
        good = ROOT / "fixtures" / "schema" / "task" / "valid_min.json"
        rc, out, _ = run_cli("schema", "validate", str(good))
        self.assertEqual(rc, 0)
        self.assertIn("OK", out)

        bad = ROOT / "fixtures" / "schema" / "task" / "invalid_missing_goal.json"
        rc, out, _ = run_cli("schema", "validate", str(bad), "--type", "task")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL", out)

    def test_unknown_template_exits_2(self) -> None:
        rc, _, err = run_cli("template", "show", "nope")
        self.assertEqual(rc, 2)
        self.assertIn("error:", err)

    def test_demo_end_to_end_then_reproduce(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-cli-") as tmp:
            run_dir = Path(tmp) / "demo-run"
            rc, out, _ = run_cli("demo", "--out", str(run_dir))
            self.assertEqual(rc, 0, out)
            self.assertIn("reproduce: OK", out)
            run = read_json(run_dir / "run.json")
            self.assertEqual(run["status"], "done")

            rc, out, _ = run_cli("reproduce", str(run_dir))
            self.assertEqual(rc, 0, out)
            self.assertIn("reproduce OK", out)

            rc, out, _ = run_cli("run", "status", str(run_dir))
            self.assertEqual(rc, 0)
            self.assertIn("status:   done", out)
            self.assertIn("[x] manifest.json", out)

            # demo refuses to overwrite an existing non-empty target without --force
            rc, out, _ = run_cli("demo", "--out", str(run_dir))
            self.assertEqual(rc, 1)
            self.assertIn("--force", out)

    def test_start_and_manual_flow(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-cli-flow-") as tmp:
            run_dir = Path(tmp) / "manual-run"
            inputs = ROOT / "examples" / "tech-survey" / "inputs.json"
            rc, out, _ = run_cli("start", "--template", "tech-survey", "--input-file", str(inputs),
                                 "--out", str(run_dir))
            self.assertEqual(rc, 0, out)

            rc, out, _ = run_cli("evidence", "build", str(run_dir), "--advance")
            self.assertEqual(rc, 0, out)
            self.assertIn("state -> evidence_ready", out)

            rc, out, _ = run_cli("evidence", "validate", str(run_dir / "evidence.json"))
            self.assertEqual(rc, 0, out)

            rc, out, _ = run_cli("skill", "route", str(run_dir), "--confirm")
            self.assertEqual(rc, 0, out)
            self.assertIn("recorded skills_used.yaml", out)

            rc, out, _ = run_cli("run", "execute", str(run_dir))
            self.assertEqual(rc, 0, out)

            rc, out, _ = run_cli("run", "complete", str(run_dir))
            self.assertEqual(rc, 0, out)
            self.assertIn("completed (state: done)", out)

            rc, out, err = run_cli("run", "advance", str(run_dir), "--to", "draft")
            self.assertEqual(rc, 2)
            self.assertIn("illegal state transition", out + err)

            rc, out, _ = run_cli("run", "status", str(run_dir))
            self.assertEqual(rc, 0)
            self.assertIn("done", out)

    def test_local_files_and_external_output_cli(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-cli-ext-") as tmp:
            run_dir = Path(tmp) / "local-ext-run"
            inputs = '{"repo":"ai-task 证据与复现模块","goal_detail":"梳理 evidence.py 与 reproduce.py 的职责边界"}'
            rc, out, _ = run_cli("start", "--template", "codebase-plan", "--input", inputs, "--out", str(run_dir))
            self.assertEqual(rc, 0, out)

            rc, out, _ = run_cli(
                "evidence", "build", str(run_dir), "--advance",
                "--local-files", "README.md", "src/ai_task/evidence.py",
                "src/ai_task/reproduce.py", "docs/adapters.md",
            )
            self.assertEqual(rc, 0, out)
            ev = read_json(run_dir / "evidence.json")
            self.assertTrue(ev["sources"])
            self.assertTrue(all(s["source_type"] == "local_file" for s in ev["sources"]))
            self.assertEqual(ev["retrieval"]["local_files"][0], "README.md")

            rc, out, _ = run_cli("skill", "route", str(run_dir), "--confirm")
            self.assertEqual(rc, 0, out)

            out_file = Path(tmp) / "ai-output.md"
            out_file.write_text(
                "# 外部输出\n\n## 改造步骤\n\n"
                "1. 先拆边界 [src-001]\n2. 再补证据 [src-002]\n3. 最后复现 [src-003]\n\n"
                "## 风险与回滚\n\n- 小步提交并保留回滚点 [src-001]\n",
                encoding="utf-8",
            )
            rc, out, _ = run_cli("run", "write-output", str(run_dir), "--file", str(out_file))
            self.assertEqual(rc, 0, out)
            self.assertIn("mode=external", out)

            rc, out, _ = run_cli("run", "complete", str(run_dir))
            self.assertEqual(rc, 0, out)
            rc, out, _ = run_cli("reproduce", str(run_dir))
            self.assertEqual(rc, 0, out)
            self.assertIn("output.citations", out)
            self.assertNotIn("output.equal", out)


if __name__ == "__main__":
    unittest.main()