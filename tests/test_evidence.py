"""Tests for offline evidence pack generation."""

from __future__ import annotations

import unittest

from tests._common import ROOT, sample_task
from ai_task import evidence as evidence_mod
from ai_task.util import canonical_json, strip_volatile


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.task = sample_task("tech-survey")
        cls.pack = evidence_mod.build_evidence(cls.task, ROOT, offline=True)

    def test_pack_validates(self) -> None:
        errs = evidence_mod.validate_evidence(self.pack, ROOT)
        self.assertEqual(errs, [])

    def test_stats_and_citations(self) -> None:
        stats = self.pack["stats"]
        self.assertGreaterEqual(stats["findings"], 1)
        self.assertGreaterEqual(stats["sources"], 3)
        self.assertEqual(stats["citation_coverage"], 1.0)
        self.assertGreaterEqual(stats["queries"], 2)
        self.assertEqual(stats["findings"], len(self.pack["findings"]))
        self.assertEqual(stats["sources"], len(self.pack["sources"]))

        source_ids = {s["id"] for s in self.pack["sources"]}
        for f in self.pack["findings"]:
            self.assertTrue(f["citations"], f"finding without citation: {f}")
            for c in f["citations"]:
                self.assertIn(c, source_ids)
        for s in self.pack["sources"]:
            self.assertTrue(s["url"].startswith("http"))

    def test_evidence_is_deterministic(self) -> None:
        again = evidence_mod.build_evidence(self.task, ROOT, offline=True)
        self.assertEqual(self.pack["evidence_id"], again["evidence_id"])
        self.assertEqual(self.pack["config_hash"], again["config_hash"])
        self.assertEqual(
            canonical_json(strip_volatile(self.pack)),
            canonical_json(strip_volatile(again)),
        )

    def test_offline_degradation_is_recorded(self) -> None:
        deg = {(d["adapter"], d["status"]) for d in self.pack["degradation"]}
        self.assertIn(("external_http", "skipped"), deg)

    def test_conflict_is_surfaced(self) -> None:
        # The corpus contains opposing documents on local Milvus deployment.
        self.assertGreaterEqual(len(self.pack["conflicts"]), 1)
        conflict = self.pack["conflicts"][0]
        self.assertTrue(conflict["source_ids"])
        self.assertTrue(conflict["note"])

    def test_unresolved_questions_are_listed(self) -> None:
        self.assertGreaterEqual(len(self.pack["unresolved"]), 1)

    def test_unknown_topic_has_no_fabricated_findings(self) -> None:
        task = sample_task("tech-survey", {"topic": "zzzz qqqq xyzzy plugh", "context": "none"})
        pack = evidence_mod.build_evidence(task, ROOT, offline=True)
        self.assertEqual(pack["findings"], [])
        self.assertEqual(pack["sources"], [])
        self.assertEqual(pack["stats"]["citation_coverage"], 0.0)
        self.assertIn("未检索到可支持结论的证据", pack["unresolved"][0])
        # the relevance gate is visible in stats, not silent
        self.assertGreaterEqual(pack["stats"]["filtered_irrelevant"], 1)
        self.assertEqual(
            pack["stats"]["raw_results"],
            pack["stats"]["filtered_irrelevant"] + pack["stats"]["deduplicated"] + pack["stats"]["sources"],
        )

    def test_single_keyword_match_is_not_enough(self) -> None:
        # A query about Python packaging used to pull in an unrelated vector-db
        # comparison just because both mention "Python"/"本地".  ``context`` is
        # listed first on purpose: task.json stores inputs with sorted keys, so
        # the gate must use the template's primary field (topic), not inputs[0].
        task = sample_task("tech-survey", {
            "context": "本地优先、离线可复现、单人维护的 Python 项目",
            "topic": "Python 打包与依赖管理（uv、pip、Poetry）",
        })
        pack = evidence_mod.build_evidence(task, ROOT, offline=True)
        self.assertEqual(evidence_mod.validate_evidence(pack, ROOT), [])
        titles = " ".join(s["title"] for s in pack["sources"])
        for off_topic in ("Milvus", "Qdrant", "pgvector"):
            self.assertNotIn(off_topic, titles)
        self.assertIn("uv", titles)
        self.assertGreaterEqual(len(pack["sources"]), 3)
        self.assertFalse(any("相关性不足" in u for u in pack["unresolved"]), pack["unresolved"])

    def test_weak_fill_is_recorded_in_unresolved(self) -> None:
        task = sample_task("tech-survey", {"topic": "FastAPI 与 Flask", "context": "API 服务、异步场景"})
        pack = evidence_mod.build_evidence(task, ROOT, offline=True)
        self.assertEqual(evidence_mod.validate_evidence(pack, ROOT), [])
        self.assertGreaterEqual(len(pack["sources"]), 3)
        self.assertTrue(any("相关性不足" in u for u in pack["unresolved"]), pack["unresolved"])

    def test_local_files_are_used_as_evidence(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory(prefix="tmp_local_", dir=ROOT) as tmp:
            doc = Path(tmp) / "design.md"
            doc.write_text(
                "# 量子纠缠调度器\n\n"
                "量子纠缠调度器由调度核心与执行器组成，模块边界清晰。\n"
                "量子纠缠调度器通过配置外置管理参数，并保留回滚检查点。\n",
                encoding="utf-8",
            )
            rel = Path(tmp).resolve().relative_to(ROOT).as_posix() + "/design.md"
            task = sample_task("codebase-plan", {"repo": "量子纠缠调度器", "goal_detail": "梳理模块边界"})
            pack = evidence_mod.build_evidence(task, ROOT, offline=True, local_files=[rel])
            self.assertEqual(evidence_mod.validate_evidence(pack, ROOT), [])
            self.assertEqual(pack.get("retrieval", {}).get("local_files"), [rel])
            self.assertTrue(pack["sources"])
            self.assertTrue(all(s["source_type"] == "local_file" for s in pack["sources"]))
            self.assertTrue(all(s["url"].startswith("repo://") for s in pack["sources"]))
            self.assertNotIn("example.org", " ".join(s["url"] for s in pack["sources"]))

    def test_local_files_outside_root_is_degradation(self) -> None:
        pack = evidence_mod.build_evidence(self.task, ROOT, offline=True, local_files=["../outside.md"])
        self.assertEqual(pack["sources"], [])
        self.assertNotIn("retrieval", pack)
        self.assertTrue(any(d["adapter"] == "local_files" and d["status"] == "error"
                            for d in pack["degradation"]), pack["degradation"])

    def test_off_topic_documents_are_filtered_out(self) -> None:
        task = sample_task("tech-survey", {
            "topic": "本地向量数据库方案（Milvus、Qdrant、pgvector）",
            "context": "单机部署、离线可用",
        })
        pack = evidence_mod.build_evidence(task, ROOT, offline=True)
        titles = " ".join(s["title"] for s in pack["sources"])
        self.assertNotIn("Redis", titles)
        self.assertIn("Milvus", titles)
        # relevance gate must not starve a valid topic
        self.assertGreaterEqual(pack["stats"]["sources"], 3)

    def test_build_evidence_has_no_cache_side_effects(self) -> None:
        evidence_mod.build_evidence(self.task, ROOT, offline=True)
        self.assertFalse((ROOT / "evidence").exists())

    def test_rewrite_queries(self) -> None:
        cfg = evidence_mod.load_config(ROOT)
        qs = evidence_mod.rewrite_queries("本地向量数据库对比", cfg["rewrites"])
        self.assertEqual(qs[0], "本地向量数据库对比")
        self.assertGreaterEqual(len(qs), 2)
        self.assertNotEqual(qs[0], qs[1])

    def test_validate_evidence_reports_bad_pack(self) -> None:
        import copy

        bad = copy.deepcopy(self.pack)
        bad["findings"][0]["citations"] = []
        errs = evidence_mod.validate_evidence(bad, ROOT)
        self.assertTrue(errs)
        bad2 = copy.deepcopy(self.pack)
        bad2["findings"][0]["citations"] = ["src-999"]
        self.assertTrue(evidence_mod.validate_evidence(bad2, ROOT))


if __name__ == "__main__":
    unittest.main()