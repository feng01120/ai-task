#!/usr/bin/env python3
"""Sync or verify the bundled ai-task skill runtime snapshot.

The repository ships two forms of ai-task:

* the original CLI/protocol package at the repository root;
* a self-contained Agent skill under ``skill/ai-task/`` whose
  ``scripts/ai-task/`` directory carries a snapshot of the runtime subset
  needed to run offline from any working directory.

This script keeps that snapshot honest.

Usage:
    python scripts/sync_skill.py          # copy runtime snapshot into skill/ai-task/scripts/ai-task
    python scripts/sync_skill.py --check  # verify snapshot matches the repo (exit 1 on drift)

Pure standard library.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skill" / "ai-task"
RUNTIME_DEST = SKILL_DIR / "scripts" / "ai-task"

# Runtime subset needed to execute ai-task offline (no docs/tests/eval/runs).
RUNTIME_DIRS = ("config", "fixtures", "schemas", "skills", "src", "templates")
RUNTIME_FILES = ("scripts/ai-task.py", "requirements.lock")
REQUIRED_SKILL_FILES = (
    "SKILL.md",
    "references/workflow.md",
    "scripts/run_ai_task.py",
)
IGNORE_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".git"}
IGNORE_SUFFIXES = (".pyc", ".pyo")


def _ignored(path: Path) -> bool:
    return any(part in IGNORE_NAMES for part in path.parts) or path.name.endswith(IGNORE_SUFFIXES)


def collect_runtime(root: Path = ROOT) -> dict[str, bytes]:
    """Return ``{relative_path: bytes}`` for the runtime subset under ``root``."""
    files: dict[str, bytes] = {}
    for dirname in RUNTIME_DIRS:
        base = root / dirname
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            rel = path.relative_to(root)
            if path.is_file() and not _ignored(rel):
                files[rel.as_posix()] = path.read_bytes()
    for relname in RUNTIME_FILES:
        path = root / relname
        if path.is_file():
            files[relname] = path.read_bytes()
    return files


def collect_dest(dest: Path = RUNTIME_DEST) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    if not dest.is_dir():
        return files
    for path in sorted(dest.rglob("*")):
        rel = path.relative_to(dest)
        if path.is_file() and not _ignored(rel):
            files[rel.as_posix()] = path.read_bytes()
    return files


def check_sync(root: Path = ROOT) -> list[str]:
    """Return a list of drift/errors between repo runtime and the skill snapshot."""
    root = Path(root)
    skill_dir = root / "skill" / "ai-task"
    dest = skill_dir / "scripts" / "ai-task"
    errors: list[str] = []

    for relname in REQUIRED_SKILL_FILES:
        if not (skill_dir / relname).is_file():
            errors.append(f"missing skill/ai-task/{relname}")

    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file():
        text = skill_md.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            errors.append("skill/ai-task/SKILL.md: missing YAML frontmatter")
        else:
            front = text.split("---", 2)[1] if text.count("---") >= 2 else ""
            if "name: ai-task" not in front:
                errors.append("skill/ai-task/SKILL.md: frontmatter name must be ai-task")
            if "description:" not in front:
                errors.append("skill/ai-task/SKILL.md: frontmatter description missing")

    expected = collect_runtime(root)
    actual = collect_dest(dest)
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(k for k in set(expected) & set(actual) if expected[k] != actual[k])
    if missing:
        errors.append(f"runtime snapshot missing {len(missing)} file(s): {', '.join(missing[:3])}")
    if extra:
        errors.append(f"runtime snapshot has {len(extra)} extra file(s): {', '.join(extra[:3])}")
    if changed:
        errors.append(f"runtime snapshot has {len(changed)} stale file(s): {', '.join(changed[:3])}")
    return errors


def sync(root: Path = ROOT) -> int:
    root = Path(root)
    dest = root / "skill" / "ai-task" / "scripts" / "ai-task"
    expected = collect_runtime(root)
    if dest.exists():
        shutil.rmtree(dest)
    for relname, data in expected.items():
        target = dest / relname
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return len(expected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="sync or verify the bundled ai-task skill runtime")
    parser.add_argument("--check", action="store_true", help="verify without writing (exit 1 on drift)")
    args = parser.parse_args(argv)
    if args.check:
        errors = check_sync(ROOT)
        if errors:
            print("skill sync FAILED:")
            for err in errors:
                print(f"  - {err}")
            print("run `python scripts/sync_skill.py` to refresh the snapshot")
            return 1
        count = len(collect_dest(RUNTIME_DEST))
        print(f"skill sync OK: {count} runtime files match repo")
        return 0
    count = sync(ROOT)
    print(f"skill runtime synced: {count} files -> skill/ai-task/scripts/ai-task")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())