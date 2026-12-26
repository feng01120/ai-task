"""Reproduce a recorded run offline and report differences.

Checks performed for builtin (deterministic) outputs:
  1. manifest hashes match the files stored in the run directory;
  2. rebuilding the evidence pack offline yields the same normalised pack
     (only time fields may differ, see util.strip_volatile);
  3. re-composing the output from task + rebuilt evidence matches the stored
     output core (the acceptance table appended at completion is ignored);
  4. the stored evidence pack still validates against the schema + semantics.

For external (AI/human-written) outputs the text cannot be regenerated offline,
so step 3 is replaced by two structural checks:
  - ``output.citations``: every inline ``[src-xxx]`` citation resolves to a
    source in the stored evidence pack, and at least one citation exists;
  - ``output.acceptance``: the stored output still satisfies the task's
    acceptance expressions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .evidence import build_evidence, check_output_citations, validate_evidence
from .run import all_acceptance_passed, compose_output_md, evaluate_acceptance, run_ref_to_dir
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
    run_saved = read_json(run_dir / "run.json") if (run_dir / "run.json").is_file() else {}
    task = read_json(run_dir / "task.json")
    evidence_saved = read_json(run_dir / "evidence.json")
    output_saved = (run_dir / "output.md").read_text(encoding="utf-8")
    output_mode = run_saved.get("output_mode")
    if not output_mode:
        output_mode = "external" if (manifest.get("model") or {}).get("id") == "external-or-human" else "builtin"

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
    saved_local_files = (evidence_saved.get("retrieval") or {}).get("local_files") or None
    rebuilt = build_evidence(task, root, offline=True, local_files=saved_local_files)
    same_evidence = canonical_json(strip_volatile(rebuilt)) == canonical_json(strip_volatile(evidence_saved))
    checks.append({"name": "evidence.normalized_equal", "ok": same_evidence,
                   "detail": "rebuilt offline evidence equals stored after stripping time fields"})
    if not same_evidence:
        diffs.append("evidence.json: rebuilt offline evidence differs from the stored pack")

    # 3. output checks --------------------------------------------------------
    if output_mode == "external":
        citations_ok, detail = check_output_citations(output_saved, evidence_saved)
        checks.append({"name": "output.citations", "ok": citations_ok, "detail": detail})
        if not citations_ok:
            diffs.append("output.md: " + detail)

        acceptance = evaluate_acceptance(task, evidence_saved, output_saved)
        acceptance_ok = all_acceptance_passed(acceptance)
        if acceptance_ok:
            acc_detail = "stored output satisfies task acceptance"
        else:
            failed = [f"{a['id']} ({a['criterion']})" for a in acceptance if a.get("passed") is not True]
            acc_detail = "acceptance failed: " + "; ".join(failed)
        checks.append({"name": "output.acceptance", "ok": acceptance_ok, "detail": acc_detail})
        if not acceptance_ok:
            diffs.append("output.md: " + acc_detail)
    else:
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