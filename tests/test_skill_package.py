"""Tests for the bundled Agent skill package under skill/ai-task."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._common import ROOT
from ai_task.version import __version__

SKILL_DIR = ROOT / "skill" / "ai-task"
WRAPPER = SKILL_DIR / "scripts" / "run_ai_task.py"


def _load_sync_module():
    spec = importlib.util.spec_from_file_location("ai_task_sync_skill", ROOT / "scripts" / "sync_skill.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


class SkillPackageTests(unittest.TestCase):
    def test_runtime_snapshot_matches_repo(self) -> None:
        errors = _load_sync_module().check_sync(ROOT)
        self.assertEqual(errors, [])

    def test_skill_md_frontmatter(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---", 2)[1]
        self.assertIn("name: ai-task", front)
        self.assertIn("description:", front)

    def test_wrapper_runs_from_arbitrary_cwd(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-skill-test-") as tmp:
            tmp_path = Path(tmp)

            def run(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [sys.executable, str(WRAPPER), *args],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )

            ver = run("--version")
            self.assertEqual(ver.returncode, 0, ver.stderr)
            self.assertEqual(ver.stdout.strip(), f"ai-task {__version__}")

            listed = run("template", "list")
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertIn("tech-survey", listed.stdout)

            out = tmp_path / "run-smoke"
            started = run(
                "start",
                "--template", "tech-survey",
                "--input", '{"topic": "Python 打包与依赖管理（uv、pip、Poetry）", "context": "本地优先"}',
                "--out", str(out),
            )
            self.assertEqual(started.returncode, 0, started.stderr)
            built = run("evidence", "build", str(out), "--advance")
            self.assertEqual(built.returncode, 0, built.stderr)
            pack = json.loads((out / "evidence.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(pack["sources"]), 3)
            titles = " ".join(s["title"] for s in pack["sources"])
            self.assertIn("uv", titles)
            self.assertNotIn("Milvus", titles)

    def test_wrapper_survives_legacy_windows_stdout_codepage(self) -> None:
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252"
        with tempfile.TemporaryDirectory(prefix="ai-task-skill-cp1252-") as tmp:
            proc = subprocess.run(
                [sys.executable, str(WRAPPER), "template", "list"],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("tech-survey", proc.stdout)
        self.assertIn("故障排查", proc.stdout)


if __name__ == "__main__":
    unittest.main()