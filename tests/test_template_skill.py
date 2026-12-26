"""Tests for templates, task instantiation and deterministic skill routing."""

from __future__ import annotations

import copy
import unittest

from tests._common import ROOT, sample_task
from ai_task import skill as skill_mod
from ai_task import template as template_mod
from ai_task.errors import NotFoundError, ValidationError


class TemplateTests(unittest.TestCase):
    def test_all_templates_validate(self) -> None:
        report = template_mod.validate_all(ROOT)
        self.assertGreaterEqual(len(report), 3)
        for tid, errs in report.items():
            self.assertEqual(errs, [], f"{tid}: {errs}")

    def test_instantiate_is_deterministic(self) -> None:
        a = sample_task("tech-survey")
        b = sample_task("tech-survey")
        self.assertEqual(a["task_id"], b["task_id"])
        self.assertRegex(a["task_id"], r"^task-tech-survey-[0-9a-f]{8}$")
        c = sample_task("tech-survey", {"topic": "另一个主题"})
        self.assertNotEqual(a["task_id"], c["task_id"])

    def test_instantiate_applies_defaults(self) -> None:
        tpl = template_mod.load_template(ROOT, "tech-survey")
        task = template_mod.instantiate(tpl, {"topic": "只给必填输入"})
        self.assertEqual(task["inputs"]["context"], "本地部署、单人使用优先")
        self.assertIn("只给必填输入", task["goal"])

    def test_missing_required_input_raises(self) -> None:
        tpl = template_mod.load_template(ROOT, "tech-survey")
        with self.assertRaises(ValidationError):
            template_mod.instantiate(tpl, {})

    def test_render_text_leaves_unknown_placeholder(self) -> None:
        self.assertEqual(template_mod.render_text("a {x} {y}", {"x": 1}), "a 1 {y}")

    def test_unknown_template_raises_not_found(self) -> None:
        with self.assertRaises(NotFoundError):
            template_mod.load_template(ROOT, "no-such-template")


class SkillRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skills = skill_mod.load_skills(ROOT)

    def test_all_skills_validate(self) -> None:
        report = skill_mod.validate_skills(ROOT)
        self.assertGreaterEqual(len(report), 9)
        for sid, errs in report.items():
            self.assertEqual(errs, [], f"{sid}: {errs}")

    def test_route_tech_survey_top3(self) -> None:
        task = sample_task("tech-survey")
        res = skill_mod.route(task, self.skills, topk=3, offline=True, evidence_present=True)
        top3 = [c["skill_id"] for c in res["candidates"]]
        self.assertEqual(len(top3), 3)
        self.assertEqual(len(set(top3)), 3)
        self.assertEqual(top3[0], "comparison-matrix")
        self.assertIn("local-corpus-search", top3)
        self.assertTrue(set(top3) <= set(task["skills_allowed"]))
        self.assertEqual(res["high_risk_candidates"], [])

    def test_route_offline_excludes_network_skill(self) -> None:
        task = sample_task("tech-survey")
        res = skill_mod.route(task, self.skills, topk=9, offline=True, evidence_present=True)
        reasons = {e["skill_id"]: e["reason"] for e in res["excluded"]}
        self.assertIn("web-search", reasons)
        self.assertTrue(reasons["web-search"].startswith("permission:"))

    def test_route_online_grants_network_permission(self) -> None:
        task = sample_task("tech-survey")
        res = skill_mod.route(task, self.skills, topk=9, offline=False, evidence_present=True)
        ids = [c["skill_id"] for c in res["candidates"]]
        excluded_ids = {e["skill_id"] for e in res["excluded"]}
        self.assertTrue("web-search" in ids or "web-search" not in excluded_ids)

    def test_when_not_to_use_filters_skill(self) -> None:
        task = {
            "task_id": "task-synthetic-0001",
            "name": "旧项目改造",
            "goal": "为旧项目制定代码库重构改造计划",
            "inputs": {"repo": "demo"},
            "steps": [],
            "constraints": [],
            "checklist": [],
            "evidence_required": [],
            "skills_allowed": ["log-triage"],
        }
        res = skill_mod.route(task, self.skills, topk=3, offline=True, evidence_present=True)
        self.assertEqual(res["candidates"], [])
        self.assertTrue(any(e["skill_id"] == "log-triage" and e["reason"].startswith("when_not_to_use")
                            for e in res["excluded"]))

    def test_precondition_evidence_pack_and_input(self) -> None:
        task = {
            "task_id": "task-synthetic-0002",
            "name": "核对结论与引用",
            "goal": "核对调研结论的引用是否可回溯",
            "inputs": {},
            "steps": [],
            "constraints": [],
            "checklist": [],
            "evidence_required": [],
            "skills_allowed": ["fact-check", "codebase-scan"],
        }
        res = skill_mod.route(task, self.skills, topk=3, offline=True, evidence_present=False)
        reasons = {e["skill_id"]: e["reason"] for e in res["excluded"]}
        self.assertIn("evidence_pack", reasons["fact-check"])
        self.assertTrue(reasons["fact-check"].startswith("precondition:"))
        self.assertIn("missing input 'repo'", reasons["codebase-scan"])

    def test_budget_filters_expensive_skill(self) -> None:
        task = {
            "task_id": "task-synthetic-0003",
            "name": "排查故障",
            "goal": "根据日志排查故障并形成根因假设",
            "inputs": {"symptom": "exit code 137"},
            "steps": [],
            "constraints": [],
            "checklist": [],
            "evidence_required": [],
            "skills_allowed": ["log-triage"],
        }
        res = skill_mod.route(task, self.skills, topk=3, offline=True, evidence_present=True, budget="low")
        self.assertTrue(any(e["skill_id"] == "log-triage" and e["reason"] == "cost exceeds budget"
                            for e in res["excluded"]))

    def test_high_risk_skill_never_auto_activated(self) -> None:
        task = {
            "task_id": "task-synthetic-0004",
            "name": "修改仓库文件并应用改造补丁",
            "goal": "修改仓库文件 应用改造补丁 技术债清理改造执行",
            "inputs": {"repo": "demo"},
            "steps": [],
            "constraints": [],
            "checklist": [],
            "evidence_required": [],
            "skills_allowed": ["repo-patch-write"],
        }
        res = skill_mod.route(
            task, self.skills, topk=3, offline=False, evidence_present=True,
            permissions_granted={"read", "local", "write", "network"}, allow_high_risk=False,
        )
        self.assertEqual([c["skill_id"] for c in res["candidates"]], ["repo-patch-write"])
        self.assertFalse(res["candidates"][0]["activatable"])
        self.assertEqual(res["high_risk_candidates"], ["repo-patch-write"])

        sel = skill_mod.build_selection(res, confirm=True, confirmed_by="test")
        self.assertEqual(sel["selected"], [])
        self.assertFalse(sel["high_risk_confirmed"])

        sel2 = skill_mod.build_selection(res, confirm=True, high_risk_confirm=True, confirmed_by="test")
        self.assertEqual(sel2["selected"], ["repo-patch-write"])
        self.assertTrue(sel2["high_risk_confirmed"])

    def test_build_selection_unconfirmed_and_override(self) -> None:
        route_result = {
            "task_id": "task-x",
            "candidates": [
                {"skill_id": "outline-writer", "name": "o", "score": 3, "cost": "low", "risk": "low", "activatable": True},
                {"skill_id": "doc-reader", "name": "d", "score": 2, "cost": "low", "risk": "low", "activatable": True},
            ],
            "excluded": [],
            "high_risk_candidates": [],
        }
        pending = skill_mod.build_selection(route_result, confirm=False)
        self.assertFalse(pending["confirmed"])
        self.assertEqual(pending["selected"], [])

        override = skill_mod.build_selection(route_result, confirm=True, selected_ids=["doc-reader"],
                                             override_reason="manual pick")
        self.assertTrue(override["override"])
        self.assertEqual(override["selected"], ["doc-reader"])
        self.assertEqual(override["override_reason"], "manual pick")

        unknown = copy.deepcopy(route_result)
        by_id = skill_mod.build_selection(unknown, confirm=True, selected_ids=["does-not-exist"])
        self.assertEqual(by_id["selected"], [])


if __name__ == "__main__":
    unittest.main()