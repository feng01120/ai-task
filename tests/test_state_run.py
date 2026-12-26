"""Tests for the run directory lifecycle and the state machine."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tests._common import ROOT
from ai_task import evidence as evidence_mod
from ai_task import run as run_mod
from ai_task import skill as skill_mod
from ai_task import state, template as template_mod
from ai_task.errors import StateTransitionError
from ai_task.util import read_json, sha256_file


class StateMachineTests(unittest.TestCase):
    def test_documented_happy_path_is_allowed(self) -> None:
        path = ["draft", "evidence_ready", "skills_selected", "executing", "review", "done"]
        for a, b in zip(path, path[1:]):
            self.assertTrue(state.can_transition(a, b), f"{a} -> {b}")
            state.assert_transition(a, b)

    def test_rework_and_blocked_transitions(self) -> None:
        self.assertTrue(state.can_transition("review", "executing"))
        for s in ("draft", "evidence_ready", "skills_selected", "executing", "review"):
            self.assertTrue(state.can_transition(s, "blocked"))
            self.assertTrue(state.can_transition("blocked", s))
        self.assertEqual(state.allowed_next("done"), ())

    def test_illegal_transitions_raise(self) -> None:
        for a, b in (("draft", "done"), ("draft", "executing"), ("done", "draft"), ("done", "blocked")):
            with self.assertRaises(StateTransitionError):
                state.assert_transition(a, b)
        with self.assertRaises(StateTransitionError):
            state.assert_transition("unknown", "draft")


class RunLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ai-task-test-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.run_dir = self.tmp / "run-lifecycle-0001"

    def _create(self) -> Path:
        tpl = template_mod.load_template(ROOT, "tech-survey")
        run_mod.create_run(ROOT, "tech-survey", tpl["sample_inputs"], self.run_dir)
        return self.run_dir

    def _evidence_and_skills(self) -> dict:
        self._create()
        task = read_json(self.run_dir / "task.json")
        pack = evidence_mod.build_evidence(task, ROOT, offline=True)
        run_mod.record_evidence(self.run_dir, pack)
        run_mod.transition(self.run_dir, "evidence_ready", actor="test", reason="evidence built", root=ROOT)
        route = skill_mod.route(task, skill_mod.load_skills(ROOT), topk=3, offline=True, evidence_present=True)
        sel = skill_mod.build_selection(route, confirm=True, confirmed_by="test")
        run_mod.record_skills(self.run_dir, sel)
        run_mod.transition(self.run_dir, "skills_selected", actor="test", reason="skills confirmed", root=ROOT)
        return pack

    def _executing_run(self) -> Path:
        self._evidence_and_skills()
        run_mod.execute_offline(self.run_dir, root=ROOT)
        return self.run_dir

    def test_create_run_layout(self) -> None:
        self._create()
        for name in ("task.json", "task.md", "run.json", "log.jsonl"):
            self.assertTrue((self.run_dir / name).is_file(), name)
        run, task = run_mod.load_run(self.run_dir)
        self.assertEqual(run["status"], "draft")
        self.assertEqual(task["status"], "draft")
        self.assertEqual(run["state_history"][-1]["to"], "draft")

    def test_create_run_refuses_non_empty_directory(self) -> None:
        self._create()
        tpl = template_mod.load_template(ROOT, "tech-survey")
        with self.assertRaises(FileExistsError):
            run_mod.create_run(ROOT, "tech-survey", tpl["sample_inputs"], self.run_dir)

    def test_illegal_transition_through_public_api(self) -> None:
        self._create()
        with self.assertRaises(StateTransitionError):
            run_mod.transition(self.run_dir, "done", actor="test", root=ROOT)

    def test_execute_requires_skills_selected(self) -> None:
        self._create()
        with self.assertRaises(StateTransitionError):
            run_mod.execute_offline(self.run_dir, root=ROOT)

    def test_evidence_ready_requires_findings(self) -> None:
        self._create()
        task = read_json(self.run_dir / "task.json")
        pack = evidence_mod.build_evidence(task, ROOT, offline=True)
        empty = copy.deepcopy(pack)
        empty["findings"] = []
        empty["stats"]["findings"] = 0
        empty["stats"]["citation_coverage"] = 0.0
        run_mod.record_evidence(self.run_dir, empty)
        with self.assertRaises(StateTransitionError) as ctx:
            run_mod.transition(self.run_dir, "evidence_ready", actor="test", reason="empty", root=ROOT)
        self.assertIn("no findings", str(ctx.exception))

    def test_blocked_requires_reason_and_can_resume(self) -> None:
        self._create()
        with self.assertRaises(StateTransitionError):
            run_mod.block(self.run_dir, "  ", root=ROOT)
        run = run_mod.block(self.run_dir, "missing corpus access", root=ROOT)
        self.assertEqual(run["status"], "blocked")
        self.assertEqual(run["blocked_reason"], "missing corpus access")
        resumed = run_mod.transition(self.run_dir, "draft", actor="test", reason="resumed", root=ROOT)
        self.assertEqual(resumed["status"], "draft")
        self.assertIsNone(resumed["blocked_reason"])

    def test_review_rework_increments_counter(self) -> None:
        self._executing_run()
        run_mod.transition(self.run_dir, "review", actor="test", reason="ready", root=ROOT)
        run = run_mod.transition(self.run_dir, "executing", actor="test", reason="rework", root=ROOT)
        self.assertEqual(run["metrics"]["rework_count"], 1)

    def test_complete_run_writes_manifest_review_and_acceptance(self) -> None:
        self._executing_run()
        run = run_mod.complete_run(self.run_dir, actor="test", root=ROOT)
        self.assertEqual(run["status"], "done")
        self.assertEqual([h["to"] for h in run["state_history"][-2:]], ["review", "done"])
        self.assertTrue(all(r["passed"] is True for r in run["acceptance_results"]))

        out_text = (self.run_dir / "output.md").read_text(encoding="utf-8")
        self.assertIn("## 验收对照", out_text)
        self.assertIn("PASS", out_text)
        self.assertTrue((self.run_dir / "review.md").is_file())

        manifest = read_json(self.run_dir / "manifest.json")
        self.assertEqual(manifest["run_id"], run["run_id"])
        self.assertEqual(manifest["framework"]["name"], "ai-task")
        self.assertEqual(manifest["model"]["id"], "offline-deterministic")
        hashes = manifest["hashes"]
        self.assertEqual(hashes["input"], sha256_file(self.run_dir / "task.json"))
        self.assertEqual(hashes["evidence"], sha256_file(self.run_dir / "evidence.json"))
        self.assertEqual(hashes["output"], sha256_file(self.run_dir / "output.md"))
        self.assertTrue(hashes["template"])
        self.assertTrue(hashes["skill_index"])
        self.assertTrue(hashes["skills_used"])
        self.assertTrue(hashes["retrieval_config"])
        self.assertEqual(manifest["dependency_lock"]["file"], "requirements.lock")
        self.assertEqual(manifest["platform"]["python"].count("."), 2)
        for key in ("duration_ms", "tokens", "cost_usd", "retrieval_calls", "skill_candidates", "rework_count"):
            self.assertIn(key, manifest["metrics"])

    def test_advance_to_done_leaves_the_same_trace_as_complete(self) -> None:
        """`run advance --to done` must not be a way to skip acceptance records or review."""
        self._executing_run()
        run_mod.transition(self.run_dir, "review", actor="test", reason="ready", root=ROOT)
        run = run_mod.transition(self.run_dir, "done", actor="test", reason="manual close", root=ROOT)
        self.assertTrue(run["acceptance_results"])
        self.assertTrue(all(r["passed"] is True for r in run["acceptance_results"]))
        self.assertTrue((self.run_dir / "review.md").is_file())
        self.assertTrue((self.run_dir / "manifest.json").is_file())
        events = [json.loads(line)["event"] for line in (self.run_dir / "log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(events[-2:], ["manifest_written", "review_written"])

    def test_review_lists_improvement_items_from_run_data(self) -> None:
        self._executing_run()
        run_mod.transition(self.run_dir, "review", actor="test", reason="ready", root=ROOT)
        run_mod.transition(self.run_dir, "executing", actor="test", reason="output too shallow", root=ROOT)
        run_mod.transition(self.run_dir, "review", actor="test", reason="ready again", root=ROOT)
        items = run_mod.write_review(self.run_dir)
        # the sample topic carries an unresolved supports/opposes conflict in the corpus
        self.assertEqual(len(items), 2, items)
        self.assertTrue(any("返工 1 次" in i and "output too shallow" in i for i in items), items)
        self.assertTrue(any("vector-db-local" in i for i in items), items)
        review = (self.run_dir / "review.md").read_text(encoding="utf-8")
        self.assertIn("返工 1 次", review)
        self.assertIn("冲突未解决: vector-db-local", review)  # 缺失证据 line quotes evidence.unresolved

    def test_review_without_signals_says_so_explicitly(self) -> None:
        self._executing_run()
        evidence = read_json(self.run_dir / "evidence.json")
        evidence["conflicts"] = []
        evidence["unresolved"] = [u for u in evidence["unresolved"] if not u.startswith("冲突未解决")]
        (self.run_dir / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(run_mod.write_review(self.run_dir), [])
        text = (self.run_dir / "review.md").read_text(encoding="utf-8")
        self.assertIn("无改进项（理由：", text)

    def test_complete_run_fails_when_acceptance_not_met(self) -> None:
        self._executing_run()
        (self.run_dir / "output.md").write_text("# empty output\n", encoding="utf-8")
        with self.assertRaises(StateTransitionError) as ctx:
            run_mod.complete_run(self.run_dir, actor="test", root=ROOT)
        self.assertIn("acceptance criteria not met", str(ctx.exception))
        run = read_json(self.run_dir / "run.json")
        self.assertEqual(run["status"], "executing")
        self.assertTrue(any(r["passed"] is False for r in run["acceptance_results"]))

    def test_log_is_append_only_jsonl(self) -> None:
        self._executing_run()
        lines = (self.run_dir / "log.jsonl").read_text(encoding="utf-8").splitlines()
        events = [json.loads(line)["event"] for line in lines]
        self.assertEqual(events[0], "run_created")
        for expected in ("evidence_built", "skills_recorded", "output_written", "transition"):
            self.assertIn(expected, events)

    def test_run_ref_resolves_by_directory_or_id(self) -> None:
        self._create()
        self.assertEqual(run_mod.run_ref_to_dir(ROOT, str(self.run_dir)).resolve(), self.run_dir.resolve())
        runs_dir = self.tmp / "runs"
        runs_dir.mkdir()
        moved = runs_dir / "run-lifecycle-0001"
        self.run_dir.rename(moved)
        self.assertEqual(run_mod.run_ref_to_dir(self.tmp, "run-lifecycle-0001").resolve(), moved.resolve())


if __name__ == "__main__":
    unittest.main()