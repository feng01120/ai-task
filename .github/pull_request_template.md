## What & why

<!-- One logical change. Link the issue if any. -->

## Prior-art check (section 0 — required for new templates / skills / adapters / protocol fields)

- Queries run (CN + EN):
- Top results (name — link — what it solves):
- Why existing projects cannot simply be reused:
- Updated `docs/prior-art.md`? [ ] yes  [ ] not applicable (docs/typo/test-only)

## How verified

<!-- Paste the result lines of the gates you ran. -->

- [ ] `python scripts/bootstrap.py --run-check`
- [ ] `python -m unittest discover -s tests -t . -v`
- [ ] `python scripts/eval.py` (before/after metrics if changed)
- [ ] `python scripts/reproduce.py sample-tech-survey` (after `demo --force` if outputs changed)
- [ ] `python scripts/reproduce_release.py`

## Checklist

- [ ] Runtime stays standard-library only (no new dependencies).
- [ ] Deterministic: no wall-clock values inside hashed content.
- [ ] Schema changes are versioned (CHANGELOG + `docs/migration.md` + fixtures if breaking).
- [ ] `CHANGELOG.md` updated under `## Unreleased`.
- [ ] Docs updated (README / docs/* / example README as applicable).
- [ ] Committed sample run and/or eval baseline regenerated if behaviour changed.