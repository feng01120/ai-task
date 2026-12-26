#!/usr/bin/env python3
"""Repository self-check: schemas, fixtures, templates, skills, examples,
sample runs, evaluation gate and placeholder scan.

Usage:
    python scripts/check.py            # full check, human readable
    python scripts/check.py --quiet    # only failures + final line
    python scripts/check.py --no-eval  # skip the evaluation gate (faster)

Exit code 0 when every check passes, 1 otherwise.  Pure standard library.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_task import evaluate as evaluate_mod  # noqa: E402
from ai_task import evidence as evidence_mod  # noqa: E402
from ai_task import miniyaml  # noqa: E402
from ai_task import reproduce as reproduce_mod  # noqa: E402
from ai_task import skill as skill_mod  # noqa: E402
from ai_task import template as template_mod  # noqa: E402
from ai_task.schema import SCHEMA_NAMES, validate_named  # noqa: E402
from ai_task.util import read_json  # noqa: E402

PLACEHOLDER_MARKERS = ("TODO", "TBD", "FIXME", "XXX", "待补", "待完善", "在此填写")
SCAN_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".json", ".toml", ".cff", ".txt"}
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", "node_modules"}
# eval/report.json is a generated artifact; eval/failures/ may quote failure text.
SKIP_REL_PREFIXES = ("eval/report.", "eval/failures/", "runs/")


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


class Checker:
    def __init__(self, quiet: bool = False) -> None:
        self.quiet = quiet
        self.failures: list[str] = []
        self.count = 0
        self.t0 = time.perf_counter()

    def ok(self, name: str, detail: str = "") -> None:
        self.count += 1
        if not self.quiet:
            print(f"PASS  {name}" + (f" — {detail}" if detail else ""))

    def fail(self, name: str, reason: str) -> None:
        self.count += 1
        self.failures.append(f"{name}: {reason}")
        print(f"FAIL  {name} — {reason}")

    def expect(self, name: str, errors: list[str], detail: str = "") -> None:
        if errors:
            self.fail(name, "; ".join(errors[:5]) + (f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""))
        else:
            self.ok(name, detail)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_layout(c: Checker) -> None:
    required = [
        "README.md", "LICENSE", "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md",
        "CITATION.cff", "pyproject.toml", "requirements.lock", "Dockerfile",
        "schemas/index.yaml", "templates/index.yaml", "skills/index.yaml",
        "config/default.yaml", "docs/prior-art.md", "docs/quickstart.md",
        "docs/protocol.md", "eval/tasks.yaml",
        "eval/baseline.json", "scripts/ai-task.py",
    ]
    missing = [p for p in required if not (ROOT / p).is_file()]
    c.expect("layout.required_files", [f"missing {p}" for p in missing], f"{len(required)} files present")


def check_schemas(c: Checker) -> None:
    schema_dir = ROOT / "schemas"
    errors: list[str] = []
    for name in SCHEMA_NAMES:
        path = schema_dir / f"{name}.schema.json"
        if not path.is_file():
            errors.append(f"missing {path.name}")
            continue
        try:
            doc = read_json(path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path.name}: invalid JSON: {exc}")
            continue
        if doc.get("type") != "object":
            errors.append(f"{path.name}: top-level type must be object")
        if not doc.get("properties"):
            errors.append(f"{path.name}: empty properties")
    c.expect("schemas.load", errors, f"{len(SCHEMA_NAMES)} schemas")


def check_fixtures(c: Checker) -> None:
    """fixtures/schema/<type>/valid_*.json must pass, invalid_*.json must fail."""
    base = ROOT / "fixtures" / "schema"
    if not base.is_dir():
        c.fail("fixtures.schema", "fixtures/schema directory missing")
        return
    total = 0
    errors: list[str] = []
    for kind in SCHEMA_NAMES:
        kdir = base / kind
        if not kdir.is_dir():
            errors.append(f"missing fixtures/schema/{kind}/")
            continue
        for path in sorted(kdir.glob("*.json")):
            total += 1
            name = path.name
            try:
                doc = read_json(path)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{kind}/{name}: invalid JSON: {exc}")
                continue
            errs = validate_named(doc, ROOT, kind)
            if name.startswith("valid_"):
                if errs:
                    errors.append(f"{kind}/{name}: expected valid, got: {errs[0]}")
            elif name.startswith("invalid_"):
                if not errs:
                    errors.append(f"{kind}/{name}: expected invalid, but passed validation")
            else:
                errors.append(f"{kind}/{name}: name must start with valid_ or invalid_")
        valid_n = len(list(kdir.glob("valid_*.json")))
        invalid_n = len(list(kdir.glob("invalid_*.json")))
        if valid_n == 0 or invalid_n == 0:
            errors.append(f"fixtures/schema/{kind}: needs at least one valid_* and one invalid_*")
    c.expect("fixtures.schema", errors, f"{total} fixtures (valid pass / invalid rejected)")


def check_templates(c: Checker) -> None:
    report = template_mod.validate_all(ROOT)
    errors = [f"{tid}: {e}" for tid, errs in report.items() for e in errs]
    if not report:
        errors.append("no templates found")
    c.expect("templates.validate", errors, f"{len(report)} templates")


def check_skills(c: Checker) -> None:
    report = skill_mod.validate_skills(ROOT)
    errors = [f"{sid}: {e}" for sid, errs in report.items() for e in errs]
    if not report:
        errors.append("no skills found")
    c.expect("skills.validate", errors, f"{len(report)} skills")


def check_skill(c: Checker) -> None:
    spec = importlib.util.spec_from_file_location("ai_task_sync_skill", ROOT / "scripts" / "sync_skill.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    errors = module.check_sync(ROOT)
    count = len(module.collect_dest(ROOT / "skill" / "ai-task" / "scripts" / "ai-task"))
    c.expect("skill.runtime_sync", errors, f"skill package valid, {count} runtime files match repo")


def check_examples(c: Checker) -> None:
    base = ROOT / "examples"
    errors: list[str] = []
    names: list[str] = []
    if not base.is_dir():
        c.fail("examples.validate", "examples/ directory missing")
        return
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        inputs_path = d / "inputs.json"
        meta_path = d / "example.json"
        if not inputs_path.is_file() or not meta_path.is_file():
            errors.append(f"{d.name}: needs inputs.json and example.json")
            continue
        try:
            inputs = read_json(inputs_path)
            meta = read_json(meta_path)
            tpl = template_mod.load_template(ROOT, meta["template"])
            task = template_mod.instantiate(tpl, inputs, name=meta.get("name"))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{d.name}: {type(exc).__name__}: {exc}")
            continue
        errs = validate_named(task, ROOT, "task")
        if errs:
            errors.append(f"{d.name}: task invalid: {errs[0]}")
        else:
            pack = evidence_mod.build_evidence(task, ROOT, offline=True)
            ev_errs = evidence_mod.validate_evidence(pack, ROOT)
            if ev_errs:
                errors.append(f"{d.name}: evidence invalid: {ev_errs[0]}")
            elif not pack.get("findings"):
                errors.append(f"{d.name}: evidence has no findings")
            names.append(d.name)
    if not names and not errors:
        errors.append("no examples found")
    c.expect("examples.validate", errors, f"{len(names)} examples")


def check_runs(c: Checker) -> None:
    runs_dir = ROOT / "runs"
    if not runs_dir.is_dir():
        c.fail("runs.reproduce", "runs/ directory missing (create one with: python scripts/ai-task.py demo --force)")
        return
    run_dirs = sorted(d for d in runs_dir.iterdir() if d.is_dir() and (d / "run.json").is_file())
    if not run_dirs:
        c.fail("runs.reproduce", "no runs found under runs/")
        return
    errors: list[str] = []
    for d in run_dirs:
        try:
            res = reproduce_mod.reproduce_run(ROOT, str(d))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{d.name}: {type(exc).__name__}: {exc}")
            continue
        if not res["ok"]:
            errors.append(f"{d.name}: " + "; ".join(res["diffs"][:2] or ["reproduce failed"]))
        manifest = read_json(d / "manifest.json") if (d / "manifest.json").is_file() else {}
        if not manifest.get("hashes", {}).get("output"):
            errors.append(f"{d.name}: manifest.hashes.output missing")
    c.expect("runs.reproduce", errors, f"{len(run_dirs)} sample run(s) reproduce offline")


def check_eval(c: Checker) -> None:
    with tempfile.TemporaryDirectory(prefix="ai-task-check-") as tmp:
        try:
            report = evaluate_mod.run_eval(ROOT, out_dir=Path(tmp), update_baseline=False)
        except Exception as exc:  # noqa: BLE001
            c.fail("eval.gate", f"{type(exc).__name__}: {exc}")
            return
    m = report["metrics"]
    detail = (
        f"completion={m['completion_rate']} top3={m['skill_top3_hit_rate']} "
        f"citation={m['citation_traceability_rate']} tasks={m['tasks']}"
    )
    if report["gate_passed"]:
        c.ok("eval.gate", detail)
    else:
        failed = [f"{k}={v}" for k, v in report["gate"].items() if not v]
        c.fail("eval.gate", f"thresholds not met: {', '.join(failed) or 'see eval report'}")


def check_placeholders(c: Checker) -> None:
    hits: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        rel = _rel(path)
        if any(rel.startswith(p) for p in SKIP_REL_PREFIXES):
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for marker in PLACEHOLDER_MARKERS:
                if marker in line:
                    # allow the marker list itself and explicit "no placeholder" policies
                    if "PLACEHOLDER_MARKERS" in line or "placeholder" in rel:
                        break
                    hits.append(f"{rel}:{lineno}: {marker}")
                    break
    c.expect("content.no_placeholders", hits[:10], "no unfinished-task markers in shipped files")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ai-task repository self-check")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--no-eval", action="store_true", help="skip the evaluation gate")
    args = parser.parse_args(argv)

    c = Checker(quiet=args.quiet)
    check_layout(c)
    check_schemas(c)
    check_fixtures(c)
    check_templates(c)
    check_skills(c)
    check_skill(c)
    check_examples(c)
    check_runs(c)
    if not args.no_eval:
        check_eval(c)
    check_placeholders(c)

    elapsed = time.perf_counter() - c.t0
    if c.failures:
        print(f"\ncheck FAILED: {len(c.failures)} of {c.count} checks failed ({elapsed:.2f}s)")
        for f in c.failures:
            print(f"  - {f}")
        return 1
    print(f"\ncheck OK: {c.count} checks passed ({elapsed:.2f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())