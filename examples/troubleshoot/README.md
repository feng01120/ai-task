# Example: troubleshoot — Nginx 502 Bad Gateway

Task template: `troubleshoot`
Inputs: `inputs.json`
Expected result: cited root-cause hypotheses, verification steps and an
explicit list of unresolved questions or conflicts.

## Run it end to end

```bash
python scripts/ai-task.py start --template troubleshoot \
  --input-file examples/troubleshoot/inputs.json \
  --name "Nginx 502 Bad Gateway 排查" \
  --out /tmp/ai-task-example-troubleshoot

python scripts/ai-task.py evidence build /tmp/ai-task-example-troubleshoot --advance
python scripts/ai-task.py skill route /tmp/ai-task-example-troubleshoot --confirm
python scripts/ai-task.py run execute /tmp/ai-task-example-troubleshoot
python scripts/ai-task.py run complete /tmp/ai-task-example-troubleshoot
python scripts/ai-task.py reproduce /tmp/ai-task-example-troubleshoot
```

## What to look for

- `skills_used.yaml` ranks `log-triage` first for this template.
- `output.md` has `## 根因假设`, `## 验证方法` and `## 未解决问题` sections;
  each hypothesis cites a `[src-xxx]` source.
- Deleting or corrupting any step should make that step's state transition
  fail: e.g. `run complete` refuses to finish when citations are missing.
  This is what "evidence first" means in practice: no evidence, no done state.