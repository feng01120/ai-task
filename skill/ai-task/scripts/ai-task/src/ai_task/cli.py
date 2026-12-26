"""Command line interface for ai-task (argparse, no third-party deps)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from . import evaluate as evaluate_mod
from . import evidence as evidence_mod
from . import reproduce as reproduce_mod
from . import run as run_mod
from . import skill as skill_mod
from . import template as template_mod
from .errors import AiTaskError
from .schema import SCHEMA_NAMES, validate_named
from .util import find_repo_root, read_json


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _infer_schema_type(doc: Any) -> str | None:
    if not isinstance(doc, dict):
        return None
    if "when_to_use" in doc:
        return "skill"
    if "evidence_id" in doc:
        return "evidence"
    if "state_history" in doc:
        return "run"
    if "task_id" in doc and "template_id" in doc:
        return "task"
    return None


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


def _load_inputs(args: argparse.Namespace, tpl: dict) -> dict:
    if getattr(args, "input", None):
        return json.loads(args.input)
    if getattr(args, "input_file", None):
        return read_json(args.input_file)
    return dict(tpl.get("sample_inputs") or {})


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def cmd_schema_validate(args: argparse.Namespace, root: Path) -> int:
    rc = 0
    for f in args.files:
        path = Path(f)
        doc = read_json(path)
        kind = args.type or _infer_schema_type(doc)
        if not kind:
            print(f"FAIL {path}: cannot infer schema type; pass --type")
            rc = 1
            continue
        errs = validate_named(doc, root, kind)
        if errs:
            rc = 1
            print(f"FAIL {path} [{kind}]")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"OK   {path} [{kind}]")
    return rc


def cmd_template_list(args: argparse.Namespace, root: Path) -> int:
    for entry in template_mod.load_index(root):
        tpl = template_mod.load_template(root, entry["id"])
        print(f"{tpl['id']:<16} {tpl['name']} — {tpl['description']}")
    return 0


def cmd_template_validate(args: argparse.Namespace, root: Path) -> int:
    report = template_mod.validate_all(root)
    rc = 0
    for tid, errs in report.items():
        if errs:
            rc = 1
            print(f"FAIL {tid}")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"OK   {tid}")
    return rc


def cmd_template_show(args: argparse.Namespace, root: Path) -> int:
    tpl = template_mod.load_template(root, args.template_id)
    tpl.pop("_file", None)
    _print_json(tpl)
    return 0


def cmd_skill_list(args: argparse.Namespace, root: Path) -> int:
    for s in skill_mod.load_skills(root):
        print(f"{s['id']:<22} cost={s.get('cost', '?'):<6} risk={s.get('risk', 'low'):<6} {s.get('name', '')}")
    return 0


def cmd_skill_validate(args: argparse.Namespace, root: Path) -> int:
    report = skill_mod.validate_skills(root)
    rc = 0
    for sid, errs in report.items():
        if errs:
            rc = 1
            print(f"FAIL {sid}")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"OK   {sid}")
    return rc


def cmd_skill_route(args: argparse.Namespace, root: Path) -> int:
    target = Path(args.target)
    run_dir: Path | None = None
    if target.is_dir():
        run_dir = target
        task = read_json(run_dir / "task.json")
    else:
        task = read_json(target)

    skills = skill_mod.load_skills(root)
    evidence_present = bool(args.evidence) or bool(run_dir and (run_dir / "evidence.json").is_file())
    result = skill_mod.route(
        task,
        skills,
        topk=args.topk,
        offline=not args.online,
        budget=args.budget,
        evidence_present=evidence_present,
        allow_high_risk=args.high_risk_confirm,
    )
    result["generated_at"] = None  # filled when recorded

    if args.json:
        _print_json(result)
    else:
        print(f"task: {task.get('task_id')}")
        print("candidates (TopK):")
        for i, c in enumerate(result["candidates"], 1):
            flag = "" if c["activatable"] else "  [high-risk: needs explicit confirmation]"
            print(f"  {i}. {c['skill_id']}  score={c['score']}  cost={c['cost']}  risk={c['risk']}{flag}")
            print(f"     reason: {c['rationale']}")
        if not result["candidates"]:
            print("  (none)")
        if args.verbose:
            print("excluded:")
            for e in result["excluded"]:
                print(f"  - {e['skill_id']}: {e['reason']}")

    if run_dir is None:
        return 0

    if args.confirm:
        selected_ids = [s.strip() for s in args.selected.split(",") if s.strip()] if args.selected else None
        selection = skill_mod.build_selection(
            result,
            confirm=True,
            selected_ids=selected_ids,
            confirmed_by="cli --confirm",
            override_reason=args.override_reason or "",
            high_risk_confirm=args.high_risk_confirm,
        )
        run_mod.record_skills(run_dir, selection)
        run, _task = run_mod.load_run(run_dir)
        if run["status"] == "evidence_ready":
            run_mod.transition(run_dir, "skills_selected", actor="user", reason="skills confirmed", root=root)
        print(f"recorded skills_used.yaml (selected: {', '.join(selection['selected']) or 'none'})")
    return 0


def cmd_evidence_build(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    task = read_json(run_dir / "task.json")
    pack = evidence_mod.build_evidence(task, root, offline=not args.online, local_files=args.local_files)
    errs = evidence_mod.validate_evidence(pack, root)
    if errs:
        for e in errs:
            print(f"FAIL: {e}")
        return 1
    run_mod.record_evidence(run_dir, pack)
    stats = pack["stats"]
    print(f"evidence built: {pack['evidence_id']} sources={stats['sources']} findings={stats['findings']} "
          f"coverage={stats['citation_coverage']}")
    if args.advance:
        run_mod.transition(run_dir, "evidence_ready", actor="cli", reason="evidence built", root=root)
        print("state -> evidence_ready")
    return 0


def cmd_evidence_validate(args: argparse.Namespace, root: Path) -> int:
    pack = read_json(args.file)
    errs = evidence_mod.validate_evidence(pack, root)
    if errs:
        for e in errs:
            print(f"FAIL: {e}")
        return 1
    print(f"OK   {args.file} [evidence] findings={len(pack['findings'])} "
          f"coverage={pack['stats']['citation_coverage']}")
    return 0


def cmd_start(args: argparse.Namespace, root: Path) -> int:
    tpl = template_mod.load_template(root, args.template)
    inputs = _load_inputs(args, tpl)
    out_dir = Path(args.out)
    run_mod.create_run(root, args.template, inputs, out_dir, name=args.name)
    print(f"run created: {out_dir} (state: draft)")
    print(f"next: python scripts/ai-task.py evidence build {out_dir} --advance")
    return 0


def cmd_run_status(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    run, task = run_mod.load_run(run_dir)
    print(f"run_id:   {run['run_id']}")
    print(f"task_id:  {run['task_id']}")
    print(f"status:   {run['status']}")
    print(f"updated:  {run['updated_at']}")
    print("history:")
    for h in run["state_history"]:
        print(f"  {h['at']}  {str(h.get('from')):>15} -> {h['to']:<15} actor={h.get('actor', '')} {h.get('reason', '')}")
    for fname in ("task.json", "evidence.json", "skills_used.yaml", "output.md", "review.md", "manifest.json"):
        mark = "x" if (run_dir / fname).is_file() else " "
        print(f"  [{mark}] {fname}")
    return 0


def cmd_run_advance(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    run = run_mod.transition(run_dir, args.to, actor="user", reason=args.reason or "", root=root)
    print(f"state -> {run['status']}")
    return 0


def cmd_run_execute(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    text = run_mod.execute_offline(run_dir, root=root)
    print(f"output.md written ({len(text)} chars); state -> executing")
    return 0


def cmd_run_complete(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    run = run_mod.complete_run(run_dir, actor="user", root=root)
    print(f"run {run['run_id']} completed (state: {run['status']})")
    return 0


def cmd_run_write_output(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    if args.file == "-":
        text = sys.stdin.read()
    else:
        text = Path(args.file).read_text(encoding="utf-8")
    run = run_mod.record_external_output(run_dir, text, actor=args.actor, root=root)
    print(f"output.md recorded ({len(text)} chars, mode=external); state: {run['status']}")
    return 0


def cmd_run_block(args: argparse.Namespace, root: Path) -> int:
    run_dir = Path(args.run_dir)
    run = run_mod.block(run_dir, args.reason, actor="user", root=root)
    print(f"state -> {run['status']} ({args.reason})")
    return 0


def cmd_reproduce(args: argparse.Namespace, root: Path) -> int:
    result = reproduce_mod.reproduce_run(root, args.run_ref)
    for c in result["checks"]:
        print(f"{'PASS' if c['ok'] else 'FAIL'}  {c['name']}: {c['detail']}")
    if result["ok"]:
        print(f"reproduce OK: {result['run_id']}")
        return 0
    for d in result["diffs"]:
        print(f"  diff: {d}")
    print(f"reproduce FAILED: {result['run_id']}")
    return 1


def cmd_eval(args: argparse.Namespace, root: Path) -> int:
    report = evaluate_mod.run_eval(root, out_dir=args.out, update_baseline=args.update_baseline)
    m = report["metrics"]
    print(f"tasks={m['tasks']} completed={m['completed']} completion_rate={m['completion_rate']}")
    print(f"skill_top3_hit_rate={m['skill_top3_hit_rate']} "
          f"citation_traceability_rate={m['citation_traceability_rate']} "
          f"rework_rate={m['rework_rate']} avg_latency_ms={m['avg_latency_ms']}")
    print(f"gate_passed={report['gate_passed']}  report: {report['report_json']}")
    if report["failures"]:
        for f in report["failures"]:
            print(f"  FAILED {f['id']}: {f['errors']} hit={f['skill_hit']} top3={f['top3']}")
    return 0 if report["gate_passed"] else 1


def cmd_demo(args: argparse.Namespace, root: Path) -> int:
    out = Path(args.out) if args.out else root / "runs" / "sample-tech-survey"
    if out.exists() and any(out.iterdir()):
        if args.force:
            import shutil
            shutil.rmtree(out)
        else:
            print(f"demo target exists: {out} (pass --force to replace)")
            return 1
    tpl = template_mod.load_template(root, "tech-survey")
    run_mod.create_run(root, "tech-survey", tpl["sample_inputs"], out)
    task = read_json(out / "task.json")
    pack = evidence_mod.build_evidence(task, root, offline=True)
    run_mod.record_evidence(out, pack)
    run_mod.transition(out, "evidence_ready", actor="demo", reason="evidence built offline", root=root)
    route_res = skill_mod.route(task, skill_mod.load_skills(root), topk=3,
                                offline=True, evidence_present=True)
    selection = skill_mod.build_selection(route_res, confirm=True, confirmed_by="demo")
    run_mod.record_skills(out, selection)
    run_mod.transition(out, "skills_selected", actor="demo", reason="skills confirmed by demo", root=root)
    run_mod.execute_offline(out, root=root)
    run_mod.complete_run(out, actor="demo", root=root)
    rep = reproduce_mod.reproduce_run(root, str(out))
    print(f"demo run: {out}")
    print(f"state: done, selected skills: {', '.join(selection['selected'])}")
    print(f"reproduce: {'OK' if rep['ok'] else 'FAILED'}")
    return 0 if rep["ok"] else 1


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ai-task", description="Evidence-first personal AI task framework")
    p.add_argument("--version", action="version", version=f"ai-task {__version__}")
    p.add_argument("--root", default=None, help="repository root (default: auto-detect from cwd)")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("schema", help="schema validation")
    ssub = sp.add_subparsers(dest="schema_command", required=True)
    v = ssub.add_parser("validate", help="validate JSON documents against a schema")
    v.add_argument("files", nargs="+")
    v.add_argument("--type", choices=SCHEMA_NAMES, default=None)
    v.set_defaults(func=cmd_schema_validate)

    tp = sub.add_parser("template", help="task templates")
    tsub = tp.add_subparsers(dest="template_command", required=True)
    tsub.add_parser("list").set_defaults(func=cmd_template_list)
    tsub.add_parser("validate").set_defaults(func=cmd_template_validate)
    ts = tsub.add_parser("show")
    ts.add_argument("template_id")
    ts.set_defaults(func=cmd_template_show)

    kp = sub.add_parser("skill", help="skills and routing")
    ksub = kp.add_subparsers(dest="skill_command", required=True)
    ksub.add_parser("list").set_defaults(func=cmd_skill_list)
    ksub.add_parser("validate").set_defaults(func=cmd_skill_validate)
    kr = ksub.add_parser("route", help="route a task or run directory to TopK skills")
    kr.add_argument("target", help="task.json file or run directory")
    kr.add_argument("--topk", type=int, default=3)
    kr.add_argument("--online", action="store_true", help="grant network permission during routing")
    kr.add_argument("--budget", choices=["low", "medium", "high"], default="high")
    kr.add_argument("--evidence", action="store_true", help="treat evidence_pack as present")
    kr.add_argument("--confirm", action="store_true", help="record confirmation (requires a run directory)")
    kr.add_argument("--selected", default=None, help="comma separated skill ids (manual override)")
    kr.add_argument("--override-reason", default="")
    kr.add_argument("--high-risk-confirm", action="store_true")
    kr.add_argument("--json", action="store_true")
    kr.add_argument("--verbose", action="store_true")
    kr.set_defaults(func=cmd_skill_route)

    ep = sub.add_parser("evidence", help="evidence packs")
    esub = ep.add_subparsers(dest="evidence_command", required=True)
    eb = esub.add_parser("build", help="build an evidence pack for a run directory")
    eb.add_argument("run_dir")
    eb.add_argument("--online", action="store_true", help="allow the configured external adapter")
    eb.add_argument("--local-files", nargs="+", default=None, metavar="PATH",
                    help="repo-relative file/dir paths to use as evidence (replaces the fixture corpus)")
    eb.add_argument("--advance", action="store_true", help="advance state draft -> evidence_ready")
    eb.set_defaults(func=cmd_evidence_build)
    ev = esub.add_parser("validate")
    ev.add_argument("file")
    ev.set_defaults(func=cmd_evidence_validate)

    st = sub.add_parser("start", help="create a task instance + run directory from a template")
    st.add_argument("--template", required=True)
    st.add_argument("--input", default=None, help="JSON object with template inputs")
    st.add_argument("--input-file", default=None, help="path to a JSON file with template inputs")
    st.add_argument("--name", default=None)
    st.add_argument("--out", required=True, help="run directory to create")
    st.set_defaults(func=cmd_start)

    rp = sub.add_parser("run", help="run directory operations and state machine")
    rsub = rp.add_subparsers(dest="run_command", required=True)
    rs = rsub.add_parser("status")
    rs.add_argument("run_dir")
    rs.set_defaults(func=cmd_run_status)
    ra = rsub.add_parser("advance")
    ra.add_argument("run_dir")
    ra.add_argument("--to", required=True)
    ra.add_argument("--reason", default="")
    ra.set_defaults(func=cmd_run_advance)
    rexe = rsub.add_parser("execute", help="builtin offline executor: compose output.md from evidence")
    rexe.add_argument("run_dir")
    rexe.set_defaults(func=cmd_run_execute)
    rc = rsub.add_parser("complete", help="evaluate acceptance and close the run (state -> done)")
    rc.add_argument("run_dir")
    rc.set_defaults(func=cmd_run_complete)
    rwo = rsub.add_parser("write-output", help="record an AI/human-written output.md (mode=external)")
    rwo.add_argument("run_dir")
    rwo.add_argument("--file", required=True, help="markdown file to record, or '-' for stdin")
    rwo.add_argument("--actor", default="external", help="who wrote the output (default: external)")
    rwo.set_defaults(func=cmd_run_write_output)
    rb = rsub.add_parser("block")
    rb.add_argument("run_dir")
    rb.add_argument("--reason", required=True)
    rb.set_defaults(func=cmd_run_block)

    rep = sub.add_parser("reproduce", help="reproduce a recorded run offline")
    rep.add_argument("run_ref", help="run id or run directory path")
    rep.set_defaults(func=cmd_reproduce)

    evp = sub.add_parser("eval", help="run the public evaluation set")
    evp.add_argument("--out", default=None, help="output directory (default: eval/)")
    evp.add_argument("--update-baseline", action="store_true")
    evp.set_defaults(func=cmd_eval)

    dm = sub.add_parser("demo", help="run the minimal offline end-to-end example")
    dm.add_argument("--out", default=None)
    dm.add_argument("--force", action="store_true")
    dm.set_defaults(func=cmd_demo)

    return p


def _force_utf8_stdio() -> None:
    """Make Chinese CLI output safe when stdout/stderr use a legacy code page.

    Windows runners and redirected shells default to cp1252/cp936; printing
    template/skill descriptions would raise UnicodeEncodeError before the
    command finishes.  Real Windows consoles already report UTF-8, while
    StringIO-based tests have no ``reconfigure`` and are skipped.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _force_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        root = Path(args.root).resolve() if args.root else find_repo_root()
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        return int(args.func(args, root))
    except AiTaskError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())