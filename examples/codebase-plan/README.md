# Example: codebase-plan — modularising a Flask monolith

Task template: `codebase-plan`
Inputs: `inputs.json`
Expected result: a gradual refactoring plan with cited findings, an ordered
step list, risks and rollback notes.

## Run it end to end

```bash
python scripts/ai-task.py start --template codebase-plan \
  --input-file examples/codebase-plan/inputs.json \
  --name "单体 Flask 应用模块化改造计划" \
  --out /tmp/ai-task-example-codebase-plan

python scripts/ai-task.py evidence build /tmp/ai-task-example-codebase-plan --advance
python scripts/ai-task.py skill route /tmp/ai-task-example-codebase-plan --confirm
python scripts/ai-task.py run execute /tmp/ai-task-example-codebase-plan
python scripts/ai-task.py run complete /tmp/ai-task-example-codebase-plan
python scripts/ai-task.py reproduce /tmp/ai-task-example-codebase-plan
```

## What to look for

- `skills_used.yaml` ranks `codebase-scan` first for this template.
- `output.md` contains a `## 改造步骤` section, a `## 风险与回滚` section and
  every finding carries an inline `[src-xxx]` citation.
- The acceptance table at the end of `output.md` shows PASS for all four
  machine-checkable criteria (`citations`, `sources`, `steps`, `risk`).

The repo-patch-write skill is allowed by the template but is `risk: high`, so
the router never auto-activates it: it requires `--high-risk-confirm` plus a
manual `--selected repo-patch-write` at the confirmation step.