"""Tests for local-file evidence reproducibility and external (AI/human) outputs."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tests._common import ROOT
from ai_task import evidence as evidence_mod
from ai_task import reproduce as reproduce_mod
from ai_task import run as run_mod
from ai_task import skill as skill_mod
from ai_task import template as template_mod
from ai_task.errors import StateTransitionError
from ai_task.util import read_json, sha256_file


def _prepare_run(run_dir: Path) -> None:
    """Create a run and drive it through evidence + skills to skills_selected."""
    tpl = template_mod.load_template(ROOT, "tech-survey")
    run_mod.create_run(ROOT, "tech-survey", tpl["sample_inputs"], run_dir)
    task = read_json(run_dir / "task.json")
    pack = evidence_mod.build_evidence(task, ROOT, offline=True)
    run_mod.record_evidence(run_dir, pack)
    run_mod.transition(run_dir, "evidence_ready", actor="test", reason="evidence built", root=ROOT)
    route = skill_mod.route(task, skill_mod.load_skills(ROOT), topk=3, offline=True, evidence_present=True)
    selection = skill_mod.build_selection(route, confirm=True, confirmed_by="test")
    run_mod.record_skills(run_dir, selection)
    run_mod.transition(run_dir, "skills_selected", actor="test", reason="skills confirmed", root=ROOT)


class LocalFileRunTests(unittest.TestCase):
    def test_local_file_run_reproduces_offline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-local-run-") as tmp, \
                tempfile.TemporaryDirectory(prefix="tmp_local_", dir=ROOT) as local_dir:
            local = Path(local_dir)
            (local / "arch.md").write_text(
                "# 架构\n\n量子纠缠调度器由调度核心与执行器组成，模块边界清晰。\n",
                encoding="utf-8",
            )
            (local / "design.md").write_text(
                "# 设计\n\n量子纠缠调度器通过配置外置管理运行参数，并保留回滚检查点。\n",
                encoding="utf-8",
            )
            rel_dir = local.resolve().relative_to(ROOT).as_posix()
            run_dir = Path(tmp) / "local-file-run"
            run_mod.create_run(ROOT, "codebase-plan",
                               {"repo": "量子纠缠调度器", "goal_detail": "梳理模块边界"}, run_dir)
            task = read_json(run_dir / "task.json")
            pack = evidence_mod.build_evidence(task, ROOT, offline=True, local_files=[rel_dir])
            self.assertEqual(evidence_mod.validate_evidence(pack, ROOT), [])
            self.assertGreaterEqual(len(pack["sources"]), 2)
            run_mod.record_evidence(run_dir, pack)
            run_mod.transition(run_dir, "evidence_ready", actor="test", reason="evidence built", root=ROOT)
            route = skill_mod.route(task, skill_mod.load_skills(ROOT), topk=3, offline=True, evidence_present=True)
            selection = skill_mod.build_selection(route, confirm=True, confirmed_by="test")
            run_mod.record_skills(run_dir, selection)
            run_mod.transition(run_dir, "skills_selected", actor="test", reason="skills confirmed", root=ROOT)
            run_mod.execute_offline(run_dir, root=ROOT)
            run_mod.complete_run(run_dir, actor="test", root=ROOT)

            res = reproduce_mod.reproduce_run(ROOT, str(run_dir))
            self.assertTrue(res["ok"], res["diffs"])
            # changing a local source file must make the stored evidence stale
            (local / "arch.md").write_text("# 架构\n\n内容已变化。\n", encoding="utf-8")
            res2 = reproduce_mod.reproduce_run(ROOT, str(run_dir))
            self.assertFalse(res2["ok"])
            self.assertIn("evidence.normalized_equal", [c["name"] for c in res2["checks"] if not c["ok"]])


class ExternalOutputTests(unittest.TestCase):
    OUTPUT = (
        "# 外部 AI 输出\n\n"
        "## 结论\n\n"
        "- 本地部署场景下 Qdrant 与 pgvector 更轻量 [src-001]\n"
        "- Milvus 分布式部署能力更强 [src-002]\n\n"
        "## 对比矩阵\n\n"
        "| 来源 | 说明 |\n|---|---|\n| src-001 | 选型对比 |\n\n"
        "## 未解决问题\n\n"
        "- 离线模式未覆盖最新资料\n"
    )

    def test_external_output_completes_and_reproduces(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-ext-") as tmp:
            run_dir = Path(tmp) / "ext-run"
            _prepare_run(run_dir)
            run = run_mod.record_external_output(run_dir, self.OUTPUT, actor="test-ai", root=ROOT)
            self.assertEqual(run["status"], "executing")
            self.assertEqual(run["output_mode"], "external")
            run_mod.complete_run(run_dir, actor="test", root=ROOT)

            manifest = read_json(run_dir / "manifest.json")
            self.assertEqual(manifest["model"]["id"], "external-or-human")
            self.assertEqual(manifest.get("output_mode"), "external")

            res = reproduce_mod.reproduce_run(ROOT, str(run_dir))
            self.assertTrue(res["ok"], res["diffs"])
            names = [c["name"] for c in res["checks"]]
            self.assertIn("output.citations", names)
            self.assertIn("output.acceptance", names)
            self.assertNotIn("output.equal", names)

    def test_external_output_without_citations_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-ext-") as tmp:
            run_dir = Path(tmp) / "ext-run"
            _prepare_run(run_dir)
            text = "# 无引用输出\n\n## 对比矩阵\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## 未解决问题\n\n- 无\n"
            run_mod.record_external_output(run_dir, text, actor="test-ai", root=ROOT)
            with self.assertRaises(StateTransitionError) as ctx:
                run_mod.complete_run(run_dir, actor="test", root=ROOT)
            self.assertIn("citation", str(ctx.exception))

    def test_reproduce_catches_unknown_citation_even_if_hash_matches(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ai-task-ext-") as tmp:
            run_dir = Path(tmp) / "ext-run"
            _prepare_run(run_dir)
            run_mod.record_external_output(run_dir, self.OUTPUT, actor="test-ai", root=ROOT)
            run_mod.complete_run(run_dir, actor="test", root=ROOT)

            dst = Path(tmp) / "ext-run-tampered"
            shutil.copytree(run_dir, dst)
            out_path = dst / "output.md"
            out_path.write_text(
                out_path.read_text(encoding="utf-8").replace("[src-001]", "[src-999]", 1),
                encoding="utf-8",
            )
            manifest = read_json(dst / "manifest.json")
            manifest["hashes"]["output"] = sha256_file(out_path)
            (dst / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            res = reproduce_mod.reproduce_run(ROOT, str(dst))
            self.assertFalse(res["ok"])
            failed = [c["name"] for c in res["checks"] if not c["ok"]]
            self.assertEqual(failed, ["output.citations"])


if __name__ == "__main__":
    unittest.main()