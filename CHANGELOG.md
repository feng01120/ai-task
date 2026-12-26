# Changelog

All notable changes to `ai-task` are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Bundled Agent skill package under `skill/ai-task/`: `SKILL.md`, `references/workflow.md`,
  `scripts/run_ai_task.py` and a self-contained offline runtime snapshot in
  `scripts/ai-task/` (same v0.2.2 code, runnable from any working directory via
  `AI_TASK_HOME`). The skill drives the external-output workflow (AI-written draft →
  `run write-output` → `run complete` → `reproduce` 7 checks).
- `scripts/sync_skill.py` (`--check` to verify drift) refreshes the skill runtime
  snapshot from the repository; `scripts/check.py` adds `skill.runtime_sync` as its
  10th check and `tests/test_skill_package.py` covers snapshot sync, SKILL.md
  frontmatter and running the wrapper from an arbitrary directory (87 tests).
- README author attribution `@烬羽鱼` and a "原版 CLI vs 常驻 Skill" section.

### Fixed

- Windows CI (`windows-latest`, Python 3.13): checkout could convert committed
  sample-run files to CRLF, breaking hash checks in `reproduce`. Newly added
  `.gitattributes` (`* text=auto eol=lf`) forces LF checkouts on every OS.
- Windows CI crashed with `UnicodeEncodeError` when printing Chinese template or
  skill descriptions under the cp1252 console code page. CLI startup now
  reconfigures stdout/stderr to UTF-8 with replacement on encoding errors; covered
  by a `PYTHONIOENCODING=cp1252` subprocess regression test.

## [0.2.2] — 2026-12-26

### Fixed

- Relevance gate picked the first value of `task.inputs`, but `task.json` stores
  inputs with alphabetically sorted keys (`context` comes before `topic`; `goal_detail`
  before `repo`). Primary-token overlap was therefore measured against the optional
  context field, admitting off-topic sources (Milvus/Qdrant/pgvector in an `uv`
  packaging survey). `_primary_input_text` now resolves the primary field from the
  template's first required input (with `topic` / `repo` / `symptom` as fallback),
  independent of JSON key order. Regression test keeps `context` first on purpose.

## [0.2.1] — 2026-12-26

### Added

- **Stricter relevance gate.** `config/default.yaml` gains `relevance.min_primary_overlap`
  (default 2) and `relevance.min_sources` (default 3). A source is *strongly* relevant
  only when it shares at least `min_primary_overlap` non-boilerplate tokens with the
  primary input field (`topic` / `repo` / `symptom`); weak candidates that share at least
  one such token are used only to backfill up to `min_sources`, and that gap is written
  into `unresolved` instead of passing silently. A single generic token hit no longer
  admits off-topic sources (e.g. vector-database docs for a Python packaging survey).
- **Local repository files as evidence sources.** `evidence build --local-files PATH ...`
  (or `local_files.paths` in config) replaces the fixture corpus with `LocalFilesAdapter`:
  files/directories inside the repository root, `source_type: "local_file"`,
  `url: "repo://<relative-path>"`, claims extracted from docstrings/comments/Markdown/plain
  text, skipped/out-of-root files recorded in `degradation`/`error`. The evidence pack
  stores `retrieval.local_files` so `reproduce` rebuilds from the same paths; `uri`
  validation now accepts `file://` and `repo://` in addition to `http(s)://`.
- **External (AI / human) output mode.** `run write-output <run_dir> --file <md|->`
  records an externally written `output.md` (`run.json.output_mode = "external"`, manifest
  `model.id = "external-or-human"`). `run complete` (and `review`/`done` transitions)
  require at least one inline `[src-xxx]` citation and require every cited id to exist in
  the archived evidence pack. `reproduce` detects the mode and, for external outputs,
  checks hashes + evidence rebuild + `output.citations` + `output.acceptance` (7 checks)
  instead of re-synthesising the text with `output.equal` (builtin runs keep the original
  6 checks unchanged).
- New tests: `tests/test_local_external.py` (4), 4 relevance/local-file tests in
  `tests/test_evidence.py`, and a local-files + external-output CLI round trip in
  `tests/test_cli.py` (74 → 83 tests). Docs synced: `adapters.md`, `reproducibility.md`,
  `protocol.md`, `quickstart.md`, `faq.md`, `README.md`.

### Fixed

- Closing a run with `run advance --to done` (from `review`) now records
  `acceptance_results`, writes `manifest.json` **and** `review.md`, exactly like
  `run complete` does. Previously this path produced a `done` run without a review.
- `review.md` is derived from run data (rework count + reasons, unresolved
  conflicts, adapter errors, manual-only acceptance items) instead of always
  claiming "no improvement". The committed sample run now correctly lists its
  one unresolved conflict.

### Changed

- `evidence.stats.filtered_irrelevant` (new required field) makes the relevance
  gate visible: number of unique results that did not make it into `sources`
  (below the strong-relevance threshold, left unselected after backfill, or cut by
  `max_sources`), preserving
  `raw_results == filtered_irrelevant + deduplicated + sources`. Schema version stays
  `1.0.0`; the field is additive for generated packs but required, so hand-written
  packs must include it.
- `manifest.hashes.cache` renamed to `manifest.hashes.evidence_config` (it never
  was a cache hash).
- Evaluation outputs are now local generated artifacts: `eval/report.json`,
  `eval/report.md` and `eval/failures/` are gitignored and removed from the
  repository, so `python scripts/eval.py` (and `scripts/check.py`) no longer
  leave the working tree dirty. `eval/baseline.json` → `last_report` stores only
  deterministic metrics (no `generated_at` / `avg_latency_ms`), so
  `--update-baseline` produces an identical baseline on every machine.

### Removed

- The write-only evidence cache (`cache.*` config, `evidence build --no-cache`,
  `use_cache` argument, `evidence/README.md`). Nothing ever read it; evidence is
  rebuilt from the corpus on every call.
- Unread `state_machine` / `skill_routing` sections in `config/default.yaml`
  (the code in `state.py` / `skill.py` is the only source of truth).
- `scripts/bootstrap.py` and the CI "Bootstrap check" step: `scripts/check.py`
  already covers the layout and every gate.
- Committed evaluation reports (`eval/report.json`, `eval/report.md`): they are
  regenerated by `python scripts/eval.py` and now ignored by git.

## [0.2.0] — 2026-12-26

First public, offline-reproducible release of the evidence-first task framework.

### Added

- **Protocol & schemas** (`schema_version: 1.0.0`): `task`, `skill`, `evidence`, `run`
  JSON Schemas with a dependency-free draft 2020-12 subset validator
  (`src/ai_task/schema.py`) and valid/invalid fixtures under `fixtures/schema/`.
- **Templates**: `tech-survey`, `codebase-plan`, `troubleshoot` with inputs, steps,
  checklist, evidence requirements, allowed skills, machine-checkable acceptance
  expressions and `sample_inputs`.
- **Skills**: 9 declarative skills (`local-corpus-search`, `web-search`, `doc-reader`,
  `codebase-scan`, `log-triage`, `comparison-matrix`, `fact-check`, `outline-writer`,
  `repo-patch-write`) and a deterministic router with permission, precondition, budget,
  `when_not_to_use` filters, Top-K candidates with rationales, and a high-risk gate that
  never auto-activates `risk: high` skills.
- **Evidence packs**: query rewriting, local corpus adapter over 48 synthetic documents,
  relevance gate against task inputs, URL dedupe, credibility, conflicts, unresolved
  questions, degradation notes, config hash and deterministic `evidence_id`.
- **State machine & run directory**: `draft → evidence_ready → skills_selected →
  executing → review → done` (+ `blocked`, `review → executing` rework), precondition
  checks, append-only `log.jsonl`, `review.md`, `manifest.json`, `output.md` with
  inline citations and an acceptance table.
- **Reproducibility**: `reproduce` (manifest hashes, evidence rebuild, output rebuild,
  evidence validity) and `reproduce_release.py` (reproduce from a clean copy of the
  release).
- **Evaluation harness**: 24-task public eval set (CC-BY-4.0, synthetic), metrics for
  completion rate, skill Top-3 hit rate, citation traceability rate, rework rate,
  latency, tokens and cost; threshold gate and `eval/baseline.json`.
- **CLI**: `schema`, `template`, `skill`, `evidence`, `start`, `run`, `reproduce`,
  `eval`, `demo`.
- **Docs**: `prior-art.md` (section 0), `quickstart.md`, `protocol.md`, `skills.md`,
  `templates.md`, `adapters.md`, `reproducibility.md`, `evaluations.md`,
  `migration.md`, `compatibility.md`, `non-goals.md`, `governance.md`, `faq.md`.
- **Quality gates**: `scripts/check.py` (layout, schemas, fixtures, templates, skills,
  examples, sample run reproduce, eval gate, placeholder scan), 68 `unittest` tests,
  GitHub Actions CI, issue/PR templates, Dockerfile, `requirements.lock`.

### Known limitations

- The built-in executor is deterministic and offline; it composes outputs from the
  evidence pack and does not call a language model. Token and cost metrics are therefore 0.
- The local fixture corpus (48 documents, 16 topics) is synthetic and small; it is meant
  for offline development, tests and evaluation, not as a knowledge base.
- The relevance gate is token-overlap based (English words + CJK bigrams); it does not
  perform semantic retrieval.

## [0.1.0] — internal prototype

- Initial prototype used during the design phase; superseded by 0.2.0.

[Unreleased]: #unreleased
[0.2.2]: #022--2026-12-26
[0.2.1]: #021--2026-12-26
[0.2.0]: #020--2026-12-26
[0.1.0]: #010--internal-prototype