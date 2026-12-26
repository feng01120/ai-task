"""Run directory management: create, evidence, skills, output, state transitions,
manifest and review.

Run directory layout (docs/protocol.md):
    task.json            task instance
    task.md              human-readable task
    run.json             run record (see run.schema.json)
    evidence.json/.md    evidence pack
    skills_used.yaml     skill candidates + selection + confirmation
    output.md            final output with inline citations
    log.jsonl            append-only event log
    review.md            retrospective (>= 1 improvement item or explicit none)
    manifest.json        reproducibility manifest
"""

from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import miniyaml, state, template
from .errors import StateTransitionError
from .evidence import check_output_citations, validate_evidence
from .schema import validate_or_raise
from .util import (
    find_repo_root,
    hash_obj,
    read_json,
    sha256_file,
    utc_now,
    write_json,
    write_text,
)
from .version import SCHEMA_VERSION, __version__


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _esc(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_task_md(task: dict) -> str:
    lines: list[str] = []
    lines.append(f"# {task['name']}")
    lines.append("")
    lines.append(f"- task_id: `{task['task_id']}`")
    lines.append(f"- template: `{task['template_id']}`")
    lines.append(f"- status: `{task.get('status', 'draft')}`")
    lines.append(f"- created_at: {task.get('created_at', '')}")
    lines.append("")
    lines.append("## 目标")
    lines.append("")
    lines.append(task["goal"])
    lines.append("")
    if task.get("inputs"):
        lines.append("## 输入")
        lines.append("")
        for key, value in task["inputs"].items():
            lines.append(f"- {key}: {value}")
        lines.append("")
    if task.get("constraints"):
        lines.append("## 约束")
        lines.append("")
        lines.extend(f"- {c}" for c in task["constraints"])
        lines.append("")
    lines.append("## 步骤")
    lines.append("")
    lines.extend(f"{i}. {s}" for i, s in enumerate(task.get("steps", []), 1))
    lines.append("")
    if task.get("checklist"):
        lines.append("## 检查清单")
        lines.append("")
        lines.extend(f"- [ ] {c}" for c in task["checklist"])
        lines.append("")
    lines.append("## 证据要求")
    lines.append("")
    lines.extend(f"- {e}" for e in task.get("evidence_required", []))
    lines.append("")
    lines.append("## 允许技能")
    lines.append("")
    lines.extend(f"- {s}" for s in task.get("skills_allowed", []))
    lines.append("")
    lines.append("## 验收标准")
    lines.append("")
    for item in task.get("acceptance", []):
        lines.append(f"- `{item['id']}` {item['criterion']}")
    lines.append("")
    return "\n".join(lines)


def render_acceptance_md(results: list[dict]) -> str:
    lines = ["## 验收对照", "", "| id | 验收标准 | 结果 | 说明 |", "|---|---|---|---|"]
    for r in results:
        status = "PASS" if r.get("passed") is True else ("FAIL" if r.get("passed") is False else "MANUAL")
        lines.append(f"| {r['id']} | {_esc(r['criterion'])} | {status} | {_esc(r.get('detail', ''))} |")
    lines.append("")
    return "\n".join(lines)


def compose_output_md(task: dict, evidence: dict, acceptance_results: list[dict] | None = None) -> str:
    """Deterministic offline output composer used by the builtin executor."""
    lines: list[str] = []
    lines.append(f"# {task['name']}")
    lines.append("")
    lines.append(f"- task_id: `{task['task_id']}`")
    lines.append(f"- template: `{task['template_id']}`")
    lines.append(f"- goal: {task['goal']}")
    lines.append("")

    lines.append("## 结论")
    lines.append("")
    findings = evidence.get("findings") or []
    if findings:
        for f in findings:
            cites = " ".join(f"[{c}]" for c in f.get("citations", []))
            lines.append(f"- {f['statement']} {cites}（置信度: {f.get('confidence', 'medium')}）")
    else:
        lines.append("- 证据不足，无法给出结论（blocked）")
    lines.append("")

    template_id = task.get("template_id")
    sources = evidence.get("sources") or []
    if template_id == "tech-survey":
        lines.append("## 对比矩阵")
        lines.append("")
        lines.append("| 来源 | 标题 | 发布方 | 时间 | 可信度 |")
        lines.append("|---|---|---|---|---|")
        for s in sources:
            lines.append(
                f"| {s['id']} | {_esc(s['title'])} | {_esc(s.get('publisher', ''))} | "
                f"{_esc(s.get('published_at') or '')} | {s['credibility']} |"
            )
        lines.append("")
    if template_id == "codebase-plan":
        lines.append("## 改造步骤")
        lines.append("")
        for i, step in enumerate(task.get("steps", []), 1):
            lines.append(f"{i}. {step}")
        lines.append("")
        lines.append("## 风险与回滚")
        lines.append("")
        refs = ", ".join(f"[{s['id']}]" for s in sources[:2]) or "证据不足"
        lines.append(f"- 风险：小步改造并保留回滚点（参考来源 {refs}）。")
        lines.append("- 回滚：每个检查点提交一次，验证失败即回退到上一个检查点。")
        lines.append("")
    if template_id == "troubleshoot":
        lines.append("## 根因假设")
        lines.append("")
        if findings:
            for f in findings[:3]:
                lines.append(f"- {f['statement']} [{f['citations'][0]}]")
        else:
            lines.append("- 证据不足，无法形成根因假设")
        lines.append("")
        lines.append("## 验证方法")
        lines.append("")
        for i, f in enumerate(findings[:3], 1):
            lines.append(f"{i}. 按 [{f['citations'][0]}] 检查对应配置/日志并复现问题。")
        if not findings:
            lines.append("1. 补充证据后重试。")
        lines.append("")

    lines.append("## 未解决问题")
    lines.append("")
    unresolved = evidence.get("unresolved") or []
    if unresolved:
        lines.extend(f"- {u}" for u in unresolved)
    else:
        lines.append("- 无")
    lines.append("")

    lines.append("## 参考来源")
    lines.append("")
    for s in sources:
        lines.append(f"- [{s['id']}] {s['title']} — {s['url']}")
    lines.append("")

    if acceptance_results is not None:
        lines.append(render_acceptance_md(acceptance_results))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Acceptance
# ---------------------------------------------------------------------------

def acceptance_context(task: dict, evidence: dict | None, output_text: str) -> dict:
    evidence = evidence or {}
    stats = evidence.get("stats") or {}
    return {
        "citation_coverage": float(stats.get("citation_coverage", 0.0) or 0.0),
        "findings_count": len(evidence.get("findings") or []),
        "sources_count": len(evidence.get("sources") or []),
        "unresolved_count": len(evidence.get("unresolved") or []),
        "conflicts_count": len(evidence.get("conflicts") or []),
        "output_text": output_text or "",
        "steps_count": len(task.get("steps") or []),
    }


def evaluate_acceptance(task: dict, evidence: dict | None, output_text: str) -> list[dict]:
    """Evaluate the template's machine-checkable acceptance expressions.

    Check expressions are trusted local data shipped in ``templates/*.yaml``;
    they are evaluated with empty builtins and a small numeric/text context.
    """
    ctx = acceptance_context(task, evidence, output_text)
    safe_globals = {"__builtins__": {}, "len": len, "any": any, "all": all, "min": min, "max": max}
    results: list[dict] = []
    for item in task.get("acceptance", []):
        check = item.get("check")
        if not check:
            results.append({"id": item["id"], "criterion": item["criterion"],
                            "passed": None, "detail": "manual check (no check expression)"})
            continue
        try:
            passed = bool(eval(check, dict(safe_globals), dict(ctx)))  # noqa: S307
            results.append({"id": item["id"], "criterion": item["criterion"],
                            "passed": passed, "detail": f"check: {check}"})
        except Exception as exc:  # noqa: BLE001
            results.append({"id": item["id"], "criterion": item["criterion"],
                            "passed": False, "detail": f"check error: {type(exc).__name__}: {exc}"})
    return results


def all_acceptance_passed(results: list[dict]) -> bool:
    return bool(results) and all(r.get("passed") is True for r in results)


# ---------------------------------------------------------------------------
# Run files
# ---------------------------------------------------------------------------

def append_log(run_dir: Path, event: dict) -> None:
    line = json.dumps(event, ensure_ascii=False, sort_keys=True)
    with open(Path(run_dir) / "log.jsonl", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def load_run(run_dir: Path | str) -> tuple[dict, dict]:
    run_dir = Path(run_dir)
    return read_json(run_dir / "run.json"), read_json(run_dir / "task.json")


def create_run(root: Path | str, template_id: str, inputs: dict, out_dir: Path | str,
               name: str | None = None) -> Path:
    root = Path(root)
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"run directory already exists and is not empty: {out_dir}")
    tpl = template.load_template(root, template_id)
    task = template.instantiate(tpl, inputs, name=name)
    validate_or_raise(task, root, "task", label="task instance")
    run_id = out_dir.name
    now = utc_now()
    task["run_id"] = run_id
    task["status"] = "draft"
    run = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "task_id": task["task_id"],
        "template_id": template_id,
        "status": "draft",
        "created_at": now,
        "updated_at": now,
        "state_history": [{"from": None, "to": "draft", "at": now, "actor": "system", "reason": "run created"}],
        "evidence_ref": None,
        "skills_used_ref": None,
        "output_ref": None,
        "output_mode": None,
        "acceptance_results": [],
        "metrics": {
            "rework_count": 0,
            "retrieval_calls": 0,
            "skill_candidates": 0,
            "tokens": 0,
            "cost_usd": 0.0,
        },
        "blocked_reason": None,
    }
    validate_or_raise(run, root, "run", label="run record")

    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "task.json", task)
    write_text(out_dir / "task.md", render_task_md(task))
    write_json(out_dir / "run.json", run)
    append_log(out_dir, {"ts": now, "event": "run_created", "run_id": run_id,
                         "task_id": task["task_id"], "template_id": template_id})
    return out_dir


def record_evidence(run_dir: Path | str, pack: dict) -> None:
    """Persist an evidence pack and log it. Does not change state by itself."""
    from .evidence import render_evidence_md
    run_dir = Path(run_dir)
    run, task = load_run(run_dir)
    now = utc_now()
    write_json(run_dir / "evidence.json", pack)
    write_text(run_dir / "evidence.md", render_evidence_md(pack))
    run["evidence_ref"] = "evidence.json"
    run["metrics"]["retrieval_calls"] = int(pack.get("stats", {}).get("retrieval_calls", 0))
    run["updated_at"] = now
    task["evidence_ref"] = "evidence.json"
    task["updated_at"] = now
    write_json(run_dir / "run.json", run)
    write_json(run_dir / "task.json", task)
    append_log(run_dir, {
        "ts": now, "event": "evidence_built", "evidence_id": pack.get("evidence_id"),
        "stats": pack.get("stats", {}),
    })


def record_skills(run_dir: Path | str, selection: dict) -> None:
    """Write skills_used.yaml (candidates + selection + confirmation)."""
    run_dir = Path(run_dir)
    run, task = load_run(run_dir)
    now = utc_now()
    selection = dict(selection)
    selection["generated_at"] = now
    selection["task_id"] = task["task_id"]
    (run_dir / "skills_used.yaml").write_text(miniyaml.dump(selection), encoding="utf-8", newline="\n")
    run["skills_used_ref"] = "skills_used.yaml"
    run["metrics"]["skill_candidates"] = len(selection.get("candidates", []))
    run["updated_at"] = now
    write_json(run_dir / "run.json", run)
    append_log(run_dir, {
        "ts": now, "event": "skills_recorded",
        "confirmed": bool(selection.get("confirmed")),
        "selected": selection.get("selected", []),
        "candidates": [c.get("skill_id") for c in selection.get("candidates", [])],
    })


def write_output(run_dir: Path | str, output_text: str, mode: str = "builtin") -> None:
    run_dir = Path(run_dir)
    run, task = load_run(run_dir)
    if mode not in ("builtin", "external"):
        raise ValueError(f"unknown output mode: {mode!r}")
    now = utc_now()
    write_text(run_dir / "output.md", output_text)
    run["output_ref"] = "output.md"
    run["output_mode"] = mode
    run["updated_at"] = now
    write_json(run_dir / "run.json", run)
    append_log(run_dir, {"ts": now, "event": "output_written", "chars": len(output_text), "mode": mode})


# ---------------------------------------------------------------------------
# State transitions
# ---------------------------------------------------------------------------

def _check_preconditions(run_dir: Path, root: Path, task: dict, to_state: str) -> list[dict] | None:
    """Raise StateTransitionError when ``to_state`` is not allowed yet.

    For ``done`` the evaluated acceptance results are returned so the caller
    can store them (every path into ``done`` leaves the same trace).
    """
    if to_state == "evidence_ready":
        ev_path = run_dir / "evidence.json"
        if not ev_path.is_file():
            raise StateTransitionError("evidence.json missing; run `ai-task evidence build` first")
        pack = read_json(ev_path)
        errs = validate_evidence(pack, root)
        if errs:
            raise StateTransitionError("evidence pack invalid: " + "; ".join(errs[:3]))
        if not pack.get("findings"):
            raise StateTransitionError(
                "evidence pack has no findings; missing evidence must block, not produce conclusions"
            )
        if float(pack.get("stats", {}).get("citation_coverage", 0)) < 1.0:
            raise StateTransitionError("citation coverage < 1.0; every finding must carry a citation")
    elif to_state == "skills_selected":
        p = run_dir / "skills_used.yaml"
        if not p.is_file():
            raise StateTransitionError("skills_used.yaml missing; run `ai-task skill route --confirm` first")
        sel = miniyaml.load_file(p) or {}
        if not sel.get("confirmed"):
            raise StateTransitionError("skill selection is not confirmed (human confirmation required)")
        if not sel.get("selected"):
            raise StateTransitionError("no skill selected")
        high = set(sel.get("high_risk_candidates") or [])
        selected = set(sel.get("selected") or [])
        if (high & selected) and not sel.get("high_risk_confirmed"):
            raise StateTransitionError(
                "high-risk skill selected without explicit confirmation: "
                + ", ".join(sorted(high & selected))
            )
    elif to_state == "review":
        out = run_dir / "output.md"
        if not out.is_file() or not out.read_text(encoding="utf-8").strip():
            raise StateTransitionError("output.md missing or empty; write the output first")
        meta = read_json(run_dir / "run.json") if (run_dir / "run.json").is_file() else {}
        if meta.get("output_mode") == "external":
            ev_path = run_dir / "evidence.json"
            evidence = read_json(ev_path) if ev_path.is_file() else {}
            ok, detail = check_output_citations(out.read_text(encoding="utf-8"), evidence)
            if not ok:
                raise StateTransitionError("external output citations invalid: " + detail)
    elif to_state == "done":
        ev_path = run_dir / "evidence.json"
        evidence = read_json(ev_path) if ev_path.is_file() else None
        out_text = (run_dir / "output.md").read_text(encoding="utf-8") if (run_dir / "output.md").is_file() else ""
        meta = read_json(run_dir / "run.json") if (run_dir / "run.json").is_file() else {}
        if meta.get("output_mode") == "external":
            ok, detail = check_output_citations(out_text, evidence or {})
            if not ok:
                raise StateTransitionError("external output citations invalid: " + detail)
        results = evaluate_acceptance(task, evidence, out_text)
        if not all_acceptance_passed(results):
            failed = [f"{r['id']} ({r['criterion']})" for r in results if r.get("passed") is not True]
            raise StateTransitionError("acceptance criteria not met: " + "; ".join(failed))
        return results
    return None


def transition(run_dir: Path | str, to_state: str, actor: str = "user", reason: str = "",
               root: Path | str | None = None) -> dict:
    run_dir = Path(run_dir)
    root = Path(root) if root is not None else find_repo_root(run_dir)
    run, task = load_run(run_dir)
    from_state = run["status"]
    state.assert_transition(from_state, to_state)
    if to_state == "blocked" and not str(reason).strip():
        raise StateTransitionError("entering blocked requires a non-empty reason")
    acceptance = _check_preconditions(run_dir, root, task, to_state)

    now = utc_now()
    if from_state == "review" and to_state == "executing":
        run["metrics"]["rework_count"] = int(run["metrics"].get("rework_count", 0)) + 1
    run["status"] = to_state
    run["state_history"].append({"from": from_state, "to": to_state, "at": now,
                                 "actor": actor, "reason": reason or ""})
    run["updated_at"] = now
    task["status"] = to_state
    task["updated_at"] = now
    if to_state == "blocked":
        run["blocked_reason"] = reason
        task["blocked_reason"] = reason
    elif from_state == "blocked":
        run["blocked_reason"] = None
        task["blocked_reason"] = None
    if acceptance is not None:
        run["acceptance_results"] = acceptance
    write_json(run_dir / "run.json", run)
    write_json(run_dir / "task.json", task)
    append_log(run_dir, {"ts": now, "event": "transition", "from": from_state, "to": to_state,
                         "actor": actor, "reason": reason or ""})
    if to_state == "done":
        write_manifest(root, run_dir)
        write_review(run_dir)
    return run


def block(run_dir: Path | str, reason: str, actor: str = "user",
          root: Path | str | None = None) -> dict:
    return transition(run_dir, "blocked", actor=actor, reason=reason, root=root)


def complete_run(run_dir: Path | str, actor: str = "user",
                 root: Path | str | None = None) -> dict:
    """Evaluate acceptance, then drive the run to ``done`` (or raise)."""
    run_dir = Path(run_dir)
    root = Path(root) if root is not None else find_repo_root(run_dir)
    run, task = load_run(run_dir)
    if run["status"] not in ("executing", "review"):
        raise StateTransitionError(f"complete requires state executing/review, got {run['status']!r}")
    ev_path = run_dir / "evidence.json"
    if not ev_path.is_file():
        raise StateTransitionError("evidence.json missing")
    evidence = read_json(ev_path)
    out_path = run_dir / "output.md"
    out_text = out_path.read_text(encoding="utf-8") if out_path.is_file() else ""
    if not out_text.strip():
        raise StateTransitionError("output.md missing or empty; run `ai-task run execute` first")

    if run.get("output_mode") == "external":
        ok, detail = check_output_citations(out_text, evidence)
        if not ok:
            raise StateTransitionError("external output citations invalid: " + detail)
    results = evaluate_acceptance(task, evidence, out_text)
    run["acceptance_results"] = results
    write_json(run_dir / "run.json", run)
    if not all_acceptance_passed(results):
        failed = [f"{r['id']} ({r['criterion']})" for r in results if r.get("passed") is not True]
        append_log(run_dir, {"ts": utc_now(), "event": "acceptance_failed", "failed": failed})
        raise StateTransitionError("acceptance criteria not met: " + "; ".join(failed))

    if "## 验收对照" not in out_text:
        out_text = out_text.rstrip("\n") + "\n\n" + render_acceptance_md(results)
        write_text(out_path, out_text)

    if run["status"] == "executing":
        transition(run_dir, "review", actor=actor, reason="output ready for review", root=root)
    return transition(run_dir, "done", actor=actor, reason="all acceptance checks passed", root=root)


def execute_offline(run_dir: Path | str, root: Path | str | None = None) -> str:
    """Builtin deterministic executor: compose output.md from task + evidence."""
    run_dir = Path(run_dir)
    run, task = load_run(run_dir)
    if run["status"] != "skills_selected":
        raise StateTransitionError(
            f"execute requires state skills_selected, got {run['status']!r}; confirm skills first"
        )
    ev = read_json(run_dir / "evidence.json")
    out_text = compose_output_md(task, ev)
    write_output(run_dir, out_text, mode="builtin")
    transition(run_dir, "executing", actor="builtin-executor", reason="offline deterministic executor",
               root=root)
    return out_text


def record_external_output(run_dir: Path | str, output_text: str, actor: str = "external",
                           root: Path | str | None = None) -> dict:
    """Record a human- or AI-written ``output.md`` and enter ``executing``.

    Unlike ``execute_offline`` this does not compose or rewrite the text; it only
    validates non-emptiness, stores the text with ``output_mode=external`` and
    advances ``skills_selected -> executing`` (or replaces the output while a
    rework is already in ``executing``).
    """
    run_dir = Path(run_dir)
    root = Path(root) if root is not None else find_repo_root(run_dir)
    if not str(output_text).strip():
        raise StateTransitionError("external output is empty; write some content first")
    run, _task = load_run(run_dir)
    status = run["status"]
    if status not in ("skills_selected", "executing"):
        raise StateTransitionError(
            f"write-output requires state skills_selected/executing, got {status!r}; "
            "confirm skills first, or move review back to executing for rework"
        )
    write_output(run_dir, output_text, mode="external")
    if status == "skills_selected":
        return transition(run_dir, "executing", actor=actor, reason="external output recorded", root=root)
    return load_run(run_dir)[0]


# ---------------------------------------------------------------------------
# Manifest / review
# ---------------------------------------------------------------------------

def _duration_ms(created_at: str) -> int:
    try:
        created = datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ")
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return max(0, int((now - created).total_seconds() * 1000))
    except Exception:  # noqa: BLE001
        return 0


def _git_commit(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        if proc.returncode == 0:
            return proc.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        pass
    return "unknown"


def write_manifest(root: Path | str, run_dir: Path | str) -> dict:
    root = Path(root)
    run_dir = Path(run_dir)
    run, task = load_run(run_dir)
    evidence = read_json(run_dir / "evidence.json") if (run_dir / "evidence.json").is_file() else None

    tpl_rel = f"templates/{task['template_id']}.yaml"
    tpl_path = root / tpl_rel
    if not tpl_path.is_file():
        for entry in template.load_index(root):
            if entry.get("id") == task["template_id"]:
                tpl_rel = f"templates/{entry['file']}"
                tpl_path = root / tpl_rel
                break

    cfg_default = root / "config" / "default.yaml"
    cfg_rewrites = root / "config" / "rewrites.yaml"
    retrieval_config_hash = hash_obj({
        "default": sha256_file(cfg_default) if cfg_default.is_file() else None,
        "rewrites": sha256_file(cfg_rewrites) if cfg_rewrites.is_file() else None,
    })[:16]

    output_mode = run.get("output_mode") or "builtin"
    if output_mode == "external":
        model = {"id": "external-or-human", "params": {"offline": False}, "seed": None}
    else:
        model = {
            "id": "offline-deterministic",
            "params": {"temperature": 0, "offline": True},
            "seed": 0,
        }

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run["run_id"],
        "task_id": run["task_id"],
        "framework": {"name": "ai-task", "version": __version__},
        "git_commit": _git_commit(root),
        "schemas": {name: SCHEMA_VERSION for name in ("task", "skill", "evidence", "run")},
        "platform": {
            "os": platform.system(),
            "release": platform.release(),
            "python": platform.python_version(),
        },
        "dependency_lock": {
            "file": "requirements.lock",
            "sha256": sha256_file(root / "requirements.lock") if (root / "requirements.lock").is_file() else None,
            "note": "stdlib only: no third-party runtime dependencies",
        },
        "output_mode": output_mode,
        "model": model,
        "hashes": {
            "template": sha256_file(tpl_path) if tpl_path.is_file() else None,
            "skill_index": sha256_file(root / "skills" / "index.yaml")
            if (root / "skills" / "index.yaml").is_file() else None,
            "skills_used": sha256_file(run_dir / "skills_used.yaml")
            if (run_dir / "skills_used.yaml").is_file() else None,
            "retrieval_config": retrieval_config_hash,
            "evidence_config": (evidence or {}).get("config_hash"),
            "input": sha256_file(run_dir / "task.json"),
            "evidence": sha256_file(run_dir / "evidence.json")
            if (run_dir / "evidence.json").is_file() else None,
            "output": sha256_file(run_dir / "output.md")
            if (run_dir / "output.md").is_file() else None,
        },
        "execution_time_utc": utc_now(),
        "metrics": {
            "duration_ms": _duration_ms(run.get("created_at", "")),
            "tokens": int(run.get("metrics", {}).get("tokens", 0)),
            "cost_usd": float(run.get("metrics", {}).get("cost_usd", 0.0)),
            "retrieval_calls": int(run.get("metrics", {}).get("retrieval_calls", 0)),
            "skill_candidates": int(run.get("metrics", {}).get("skill_candidates", 0)),
            "rework_count": int(run.get("metrics", {}).get("rework_count", 0)),
        },
    }
    write_json(run_dir / "manifest.json", manifest)
    append_log(run_dir, {"ts": manifest["execution_time_utc"], "event": "manifest_written"})
    return manifest


def write_review(run_dir: Path | str) -> dict:
    """Write ``review.md`` from what the run actually recorded.

    Every improvement item is derived from run data (rework count, unresolved
    evidence gaps, conflicts, adapter errors, manual-only acceptance items);
    "no improvement" is only claimed when none of those signals is present.
    Returns the list of improvement items (also appended to the log).
    """
    run_dir = Path(run_dir)
    run, task = load_run(run_dir)
    ev_path = run_dir / "evidence.json"
    evidence = read_json(ev_path) if ev_path.is_file() else {}
    selection = miniyaml.load_file(run_dir / "skills_used.yaml") or {}

    unresolved = [str(u) for u in (evidence.get("unresolved") or [])]
    conflicts = evidence.get("conflicts") or []
    degraded = sorted({str(d.get("adapter")) for d in (evidence.get("degradation") or [])
                       if d.get("status") == "error"})
    manual = [r["id"] for r in run.get("acceptance_results", []) if r.get("passed") is None]
    rework = int(run.get("metrics", {}).get("rework_count", 0))

    items: list[str] = []
    if rework:
        reasons = [h.get("reason", "") for h in run.get("state_history", []) if h.get("to") == "executing" and h.get("from") == "review"]
        items.append(f"返工 {rework} 次（{'；'.join(r for r in reasons if r) or '未记录理由'}）：回查模板步骤与技能路由是否匹配本任务")
    for c in conflicts:
        items.append(f"冲突未裁定「{c.get('topic')}」：在模板 evidence_required 中补充能区分立场的来源，或人工裁定后记录")
    if degraded:
        items.append(f"适配器出错（{', '.join(degraded)}）：修复后重跑，否则结论只基于剩余来源")
    if manual:
        items.append(f"验收项 {', '.join(manual)} 只能人工判断：能写成表达式的补到模板 acceptance[].check")

    selected = [str(s) for s in (selection.get("selected") or [])]
    lines = [
        f"# Run review — {run['run_id']}",
        "",
        f"- task: `{task['task_id']}` ({task['template_id']})",
        f"- 激活技能: {', '.join(selected) or '无'}（确认: {selection.get('confirmed_by') or '未确认'}）",
        f"- 缺失证据: {'；'.join(unresolved) if unresolved else '无'}",
        f"- 返工点: {rework}",
        "",
        "## 下一次应修改的模板/技能/规则",
        "",
    ]
    if items:
        lines.extend(f"- {item}" for item in items)
    else:
        lines.append("- 无改进项（理由：无返工、无未裁定冲突、无适配器错误、无仅人工验收项）")
    lines.append("")
    write_text(run_dir / "review.md", "\n".join(lines))
    append_log(run_dir, {"ts": utc_now(), "event": "review_written", "improvement_items": len(items)})
    return items


def run_ref_to_dir(root: Path | str, run_ref: str) -> Path:
    root = Path(root)
    p = Path(run_ref)
    if p.is_dir() and (p / "run.json").is_file():
        return p
    candidate = root / "runs" / run_ref
    if candidate.is_dir():
        return candidate
    if (root / "runs").is_dir():
        for child in sorted((root / "runs").iterdir()):
            if child.is_dir() and (child / "run.json").is_file():
                try:
                    r = read_json(child / "run.json")
                    if r.get("run_id") == run_ref:
                        return child
                except Exception:  # noqa: BLE001
                    continue
    raise FileNotFoundError(f"run not found: {run_ref!r}")