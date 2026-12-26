"""Reproduce a recorded run offline and report differences.

Checks performed:
  1. manifest hashes match the files stored in the run directory;
  2. rebuilding the evidence pack offline yields the same normalised pack
     (only time fields may differ, see util.strip_volatile);
  3. re-composing the output from task + rebuilt evidence matches the stored
     output core (the acceptance table appended at completion is ignored);
  4. the stored evidence pack still validates against the schema + semantics.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .evidence import build_evidence, validate_evidence
from .run import compose_output_md, run_ref_to_dir
from .util import canonical_json, read_json, sha256_file, strip_volatile


def _strip_acceptance(text: str) -> str:
    marker = "\n## 验收对照"
    idx = text.find(marker)
    if idx != -1:
        text = text[:idx]
    return text.strip()


def reproduce_run(root: Path | str, run_ref: str) -> dict[str, Any]:
    root = Path(root)
    run_dir = run_ref_to_dir(root, run_ref)
    checks: list[dict] = []
    diffs: list[str] = []

    manifest = read_json(run_dir / "manifest.json")
    task = read_json(run_dir / "task.json")
    evidence_saved = read_json(run_dir / "evidence.json")
    output_saved = (run_dir / "output.md").read_text(encoding="utf-8")

    # 1. manifest hashes ------------------------------------------------------
    hashes = manifest.get("hashes", {})
    for key, fname in (("input", "task.json"), ("evidence", "evidence.json"), ("output", "output.md")):
        path = run_dir / fname
        actual = sha256_file(path) if path.is_file() else None
        ok = actual is not None and actual == hashes.get(key)
        checks.append({"name": f"manifest_hash.{key}", "ok": ok, "detail": fname})
        if not ok:
            diffs.append(f"{fname}: sha256 mismatch against manifest.hashes.{key}")

    # 2. rebuild evidence offline ---------------------------------------------
    rebuilt = build_evidence(task, root, offline=True, use_cache=False)
    same_evidence = canonical_json(strip_volatile(rebuilt)) == canonical_json(strip_volatile(evidence_saved))
    checks.append({"name": "evidence.normalized_equal", "ok": same_evidence,
                   "detail": "rebuilt offline evidence equals stored after stripping time fields"})
    if not same_evidence:
        diffs.append("evidence.json: rebuilt offline evidence differs from the stored pack")

    # 3. rebuild output from rebuilt evidence ----------------------------------
    rebuilt_output = _strip_acceptance(compose_output_md(task, rebuilt))
    stored_output = _strip_acceptance(output_saved)
    same_output = rebuilt_output == stored_output
    checks.append({"name": "output.equal", "ok": same_output,
                   "detail": "rebuilt output core equals stored output.md (acceptance table ignored)"})
    if not same_output:
        diffs.append("output.md: rebuilt output differs from the stored output")

    # 4. evidence validity -----------------------------------------------------
    errs = validate_evidence(evidence_saved, root)
    checks.append({"name": "evidence.valid", "ok": not errs, "detail": "; ".join(errs[:3]) or "ok"})
    if errs:
        diffs.extend(f"evidence: {e}" for e in errs[:3])

    return {
        "run_id": manifest.get("run_id", run_dir.name),
        "run_dir": str(run_dir),
        "ok": all(c["ok"] for c in checks),
        "checks": checks,
        "diffs": diffs,
    }