"""Evaluation harness: runs eval/tasks.yaml through the offline pipeline and
reports the core metrics required by docs/evaluations.md.

Metrics:
  - task completion rate
  - skill Top-3 hit rate
  - citation traceability rate
  - rework rate (0 for the single-pass offline pipeline)
  - average latency per task
  - tokens / cost (0: offline deterministic executor performs no model calls)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from . import miniyaml, skill as skill_mod, template as template_mod
from .evidence import build_evidence, validate_evidence
from .run import all_acceptance_passed, compose_output_md, evaluate_acceptance
from .util import read_json, utc_now, write_json, write_text

DEFAULT_THRESHOLDS = {
    "completion_rate": 0.95,
    "skill_top3_hit_rate": 0.8,
    "citation_traceability_rate": 0.9,
}


def load_eval_tasks(root: Path | str) -> list[dict]:
    data = miniyaml.load_file(Path(root) / "eval" / "tasks.yaml") or {}
    tasks = data.get("tasks") or []
    return tasks


def _citation_traceability(pack: dict) -> tuple[int, int]:
    """Return (traceable_findings, total_findings)."""
    sources = {s["id"]: s for s in pack.get("sources", [])}
    total = 0
    ok = 0
    for f in pack.get("findings", []):
        total += 1
        cites = f.get("citations") or []
        if cites and all(c in sources and str(sources[c].get("url", "")).strip() for c in cites):
            ok += 1
    return ok, total


def run_eval(root: Path | str, out_dir: Path | str | None = None,
             update_baseline: bool = False) -> dict[str, Any]:
    root = Path(root)
    out_dir = Path(out_dir) if out_dir else root / "eval"
    tasks = load_eval_tasks(root)
    skills = skill_mod.load_skills(root)

    results: list[dict] = []
    failures: list[dict] = []
    t0 = time.perf_counter()

    for row in tasks:
        start = time.perf_counter()
        errors: list[str] = []
        try:
            tpl = template_mod.load_template(root, row["template"])
            instance = template_mod.instantiate(tpl, row.get("inputs") or {}, name=row.get("name"))
            if row.get("goal"):
                instance["goal"] = row["goal"]
            pack = build_evidence(instance, root, offline=True)
            errors.extend(validate_evidence(pack, root))
            route_res = skill_mod.route(
                instance, skills, topk=3, offline=True,
                evidence_present=True, allow_high_risk=False,
                # Ranking evaluation grants all permissions so every skill is scored;
                # no network or write action is ever performed here.
                permissions_granted={"read", "local", "network", "write"},
            )
            top3 = [c["skill_id"] for c in route_res["candidates"]]
            expected = row.get("expected_skills") or []
            skill_hit = any(s in top3 for s in expected)
            output_text = compose_output_md(instance, pack)
            acceptance = evaluate_acceptance(instance, pack, output_text)
            traceable, total_findings = _citation_traceability(pack)
            completed = (
                not errors
                and skill_hit
                and all_acceptance_passed(acceptance)
                and len(pack.get("findings", [])) > 0
                and traceable == total_findings
            )
            record = {
                "id": row["id"],
                "template": row["template"],
                "completed": completed,
                "skill_hit": skill_hit,
                "expected_skills": expected,
                "top3": top3,
                "traceable_findings": traceable,
                "total_findings": total_findings,
                "acceptance_passed": all_acceptance_passed(acceptance),
                "acceptance": acceptance,
                "errors": errors,
                "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            }
        except Exception as exc:  # noqa: BLE001 - record the failure sample
            record = {
                "id": row.get("id", "?"),
                "template": row.get("template"),
                "completed": False,
                "skill_hit": False,
                "expected_skills": row.get("expected_skills") or [],
                "top3": [],
                "traceable_findings": 0,
                "total_findings": 0,
                "acceptance_passed": False,
                "acceptance": [],
                "errors": [f"{type(exc).__name__}: {exc}"],
                "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            }
        results.append(record)
        if not record["completed"]:
            failures.append({
                "id": record["id"],
                "errors": record["errors"],
                "skill_hit": record["skill_hit"],
                "expected_skills": record["expected_skills"],
                "top3": record["top3"],
                "acceptance": [a for a in record["acceptance"] if a.get("passed") is not True],
                "failure_modes": row.get("failure_modes", []),
                "recorded_at": utc_now(),
            })

    total = len(results)
    completed_n = sum(1 for r in results if r["completed"])
    hit_n = sum(1 for r in results if r["skill_hit"])
    traceable_n = sum(r["traceable_findings"] for r in results)
    findings_n = sum(r["total_findings"] for r in results)
    total_ms = (time.perf_counter() - t0) * 1000

    metrics = {
        "tasks": total,
        "completed": completed_n,
        "completion_rate": round(completed_n / total, 4) if total else 0.0,
        "skill_top3_hit_rate": round(hit_n / total, 4) if total else 0.0,
        "citation_traceability_rate": round(traceable_n / findings_n, 4) if findings_n else 0.0,
        "rework_rate": 0.0,
        "avg_latency_ms": round(total_ms / total, 2) if total else 0.0,
        "tokens": 0,
        "cost_usd": 0.0,
    }

    baseline_path = root / "eval" / "baseline.json"
    thresholds = dict(DEFAULT_THRESHOLDS)
    if baseline_path.is_file():
        baseline = read_json(baseline_path)
        thresholds.update(baseline.get("thresholds") or {})

    gate = {k: (metrics[k] >= thresholds[k]) for k in thresholds if k in metrics}
    report = {
        "schema_version": "1.0.0",
        "generated_at": utc_now(),
        "metrics": metrics,
        "thresholds": thresholds,
        "gate_passed": all(gate.values()),
        "gate": gate,
        "results": results,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "report.json", report)

    # failure samples -> eval/failures/
    failures_dir = out_dir / "failures"
    failures_dir.mkdir(parents=True, exist_ok=True)
    for f in failures:
        write_json(failures_dir / f"{f['id']}.json", f)

    md = ["# Evaluation report", "",
          f"- generated_at: {report['generated_at']}",
          f"- gate_passed: **{report['gate_passed']}**", "",
          "| metric | value | threshold | pass |", "|---|---|---|---|"]
    for key in ("completion_rate", "skill_top3_hit_rate", "citation_traceability_rate", "rework_rate"):
        md.append(f"| {key} | {metrics[key]} | {thresholds.get(key, '-')} | {gate.get(key, '-')} |")
    md.append(f"| avg_latency_ms | {metrics['avg_latency_ms']} | - | - |")
    md.append(f"| tokens | {metrics['tokens']} | - | - |")
    md.append(f"| cost_usd | {metrics['cost_usd']} | - | - |")
    md.append("")
    md.append("## Per-task results")
    md.append("")
    md.append("| id | template | completed | skill_hit | top3 |")
    md.append("|---|---|---|---|---|")
    for r in results:
        md.append(f"| {r['id']} | {r['template']} | {r['completed']} | {r['skill_hit']} | {', '.join(r['top3'])} |")
    md.append("")
    write_text(out_dir / "report.md", "\n".join(md))

    if update_baseline:
        baseline = read_json(baseline_path) if baseline_path.is_file() else {"schema_version": "1.0.0"}
        baseline["thresholds"] = thresholds
        # Only deterministic metrics go into the tracked baseline: wall-clock latency
        # and generated_at would make --update-baseline differ on every machine/run.
        baseline["last_report"] = {k: v for k, v in metrics.items() if k != "avg_latency_ms"}
        write_json(baseline_path, baseline)

    report["report_json"] = str(out_dir / "report.json")
    report["report_md"] = str(out_dir / "report.md")
    report["failures"] = failures
    return report