# Contributing to ai-task

Thanks for considering a contribution. This project optimises for **small, verifiable, offline-reproducible** changes. The bar for merging is: tests pass, `scripts/check.py` passes, the eval gate still passes, and the sample run still reproduces.

## Ground rules

1. **Search before you build (section 0).** Before adding a feature, skill or template, check [`docs/prior-art.md`](docs/prior-art.md) for adjacent implementations and record your search in your PR description. If a mature project already solves the problem, prefer adapting or referencing it over writing a new one.
2. **Standard library only at runtime.** `src/ai_task/` and `scripts/` must run on a stock Python 3.11+ without third-party packages. Tests use `unittest`.
3. **Determinism.** Identical inputs must produce identical `task_id` / `evidence_id` / output / hashes. No wall-clock values inside hashed content.
4. **Fail loudly, degrade visibly.** No silent fallbacks. Retrieval failures go to `evidence.degradation[]`; missing evidence means `blocked`, never a fabricated conclusion.
5. **Schema changes are versioned.** Adding an optional field is a minor change; removing/renaming/retyping a field bumps the major version and needs an entry in `docs/migration.md`, `CHANGELOG.md`, and new fixtures under `fixtures/schema/`.

## Development setup

No install step is required:

```bash
python scripts/check.py
python -m unittest discover -s tests -t . -v
python scripts/eval.py
python scripts/reproduce_release.py
```

Optionally `pip install -e .` exposes the `ai-task` console script.

## Adding a template

1. Create `templates/<id>.yaml` with the fields validated by `template.validate_template`
   (see `templates/tech-survey.yaml`): `schema_version`, `id`, `name`, `description`, `goal`,
   `inputs[]`, `constraints[]`, `steps[]`, `checklist[]`, `evidence_required[]`, `skills_allowed[]`,
   `acceptance[]` (each with `id`, `criterion`, optional `check`), `output_format`, `sample_inputs`.
2. Register it in `templates/index.yaml`.
3. Add an example under `examples/<name>/` (`example.json`, `inputs.json`, `README.md`).
4. Run `python scripts/ai-task.py template validate` and `python scripts/check.py`.

Acceptance `check` expressions are evaluated with empty builtins and a small context:
`citation_coverage`, `findings_count`, `sources_count`, `unresolved_count`, `conflicts_count`,
`output_text`, `steps_count`. Keep them simple and deterministic.

## Adding a skill

1. Create `skills/<id>.yaml` matching `schemas/skill.schema.json`. `when_to_use` entries double as
   routing trigger phrases (≥ 2 chars); `when_not_to_use` entries disable the skill when they appear
   in task text.
2. Declare honest `permissions` (`read`, `local`, `network`, `write`), `cost` (`low|medium|high`),
   `risk` (`low|medium|high`), preconditions (`input:<name>`, `evidence_pack`, `always`), and at least
   one `failure_modes` entry.
3. High-risk skills (`risk: high`) are never auto-activated; they require explicit human confirmation
   (`--high-risk-confirm` plus manual `--selected`).
4. Register it in `skills/index.yaml`, run `python scripts/ai-task.py skill validate`.
5. If the skill should be covered by the evaluation set, add/update `expected_skills` in
   `eval/tasks.yaml`; `tests/test_reproduce_eval.py` asserts every skill is covered.

## Changing code

- Keep the module boundaries: `miniyaml`, `schema`, `template`, `skill`, `evidence`, `state`, `run`,
  `reproduce`, `evaluate`, `cli`.
- Add or update tests under `tests/` for every behaviour change (bug fix → regression test).
- If you change evidence selection or routing weights, re-run `python scripts/eval.py` and inspect
  the generated `eval/report.md` (local artifact, gitignored); if metrics legitimately change, run
  `python scripts/eval.py --update-baseline` and mention the before/after numbers in the PR.
- If a change affects output or evidence format, regenerate the committed sample run:
  `python scripts/ai-task.py demo --force`, then `python scripts/reproduce_release.py`.

## Pull requests

- One logical change per PR; describe **what / why / how verified**.
- Include the commands you ran and their result lines.
- Complete the prior-art note in the PR template (links checked, or "no adjacent project found").
- Update `CHANGELOG.md` under `## Unreleased`.

## Commit messages

Conventional style is appreciated: `feat:`, `fix:`, `docs:`, `test:`, `chore:`. Reference the issue
or prior-art entry when relevant.

## Reporting bugs and security issues

- Bugs / feature requests: use the GitHub issue templates.
- Security issues: **do not open a public issue**; follow [`SECURITY.md`](SECURITY.md).

## License of contributions

By contributing you agree that your contributions are licensed under the MIT License and that any
evaluation tasks or fixture data you add may be distributed under CC-BY-4.0 (matching
`eval/tasks.yaml`).