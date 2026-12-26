# Changelog

All notable changes to `ai-task` are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
  gate visible: number of raw results dropped for sharing no token with the task
  inputs. Schema version stays `1.0.0`; the field is additive for generated packs
  but required, so hand-written packs must include it.
- `manifest.hashes.cache` renamed to `manifest.hashes.evidence_config` (it never
  was a cache hash).

### Removed

- The write-only evidence cache (`cache.*` config, `evidence build --no-cache`,
  `use_cache` argument, `evidence/README.md`). Nothing ever read it; evidence is
  rebuilt from the corpus on every call.
- Unread `state_machine` / `skill_routing` sections in `config/default.yaml`
  (the code in `state.py` / `skill.py` is the only source of truth).
- `scripts/bootstrap.py` and the CI "Bootstrap check" step: `scripts/check.py`
  already covers the layout and every gate.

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
[0.2.0]: #020--2026-12-26
[0.1.0]: #010--internal-prototype