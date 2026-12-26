#!/usr/bin/env python3
"""Release reproducibility check.

Copies the *shipped* parts of the repository (no .git, no caches, no eval
reports) into a throw-away directory and reproduces every recorded run from
that clean copy.  A run that only reproduces in the author's working tree
fails here.

Usage:
    python scripts/reproduce_release.py
    python scripts/reproduce_release.py --run technical-survey --keep

Exit code 0 when every sample run reproduces from the clean copy.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_task import reproduce as reproduce_mod  # noqa: E402

# Everything a run may legitimately depend on.  Nothing else is copied.
SHIPPED = [
    "src", "schemas", "templates", "skills", "config", "fixtures",
    "runs", "requirements.lock", "scripts",
]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.tmp")


def _copy_release(dst: Path) -> None:
    for rel in SHIPPED:
        src = ROOT / rel
        if not src.exists():
            continue
        target = dst / rel
        if src.is_dir():
            shutil.copytree(src, target, ignore=IGNORE)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reproduce sample runs from a clean copy of the release")
    parser.add_argument("--run", default=None, help="only reproduce this run directory name")
    parser.add_argument("--keep", action="store_true", help="keep the temporary copy and print its path")
    parser.add_argument("--json", action="store_true", help="print a JSON summary")
    args = parser.parse_args(argv)

    runs_dir = ROOT / "runs"
    run_dirs = sorted(d for d in runs_dir.iterdir() if d.is_dir() and (d / "run.json").is_file()) if runs_dir.is_dir() else []
    if args.run:
        run_dirs = [d for d in run_dirs if d.name == args.run]
    if not run_dirs:
        print("no recorded runs found under runs/", file=sys.stderr)
        return 1

    tmp = Path(tempfile.mkdtemp(prefix="ai-task-release-"))
    try:
        _copy_release(tmp)
        results = []
        for run_dir in run_dirs:
            rel_run = run_dir.relative_to(ROOT).as_posix()
            target = tmp / rel_run
            if not target.is_dir():
                results.append({"run": run_dir.name, "ok": False, "checks": [], "diffs": ["run directory missing in clean copy"]})
                continue
            res = reproduce_mod.reproduce_run(tmp, str(target))
            results.append({"run": run_dir.name, "ok": res["ok"], "checks": res["checks"], "diffs": res["diffs"]})
    finally:
        if args.keep:
            print(f"clean copy kept at: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)

    ok = all(r["ok"] for r in results)
    if args.json:
        print(json.dumps({"ok": ok, "runs": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            passed = sum(1 for c in r["checks"] if c["ok"])
            print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['run']}: {passed}/{len(r['checks'])} checks")
            for c in r["checks"]:
                print(f"      {'ok  ' if c['ok'] else 'FAIL'} {c['name']}: {c['detail']}")
            for d in r["diffs"]:
                print(f"      diff: {d}")
        print(f"\nrelease reproduce: {'OK' if ok else 'FAILED'} ({len(results)} run(s) from clean copy)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())