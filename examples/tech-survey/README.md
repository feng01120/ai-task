# Example: tech-survey — Python packaging tools (uv / pip / Poetry)

Task template: `tech-survey`
Inputs: `inputs.json`
Expected result: evidence pack with cited findings, a comparison matrix and a
source-traceable recommendation. Offline mode reads `fixtures/corpus/`.

## Run it end to end

```bash
python scripts/ai-task.py start --template tech-survey \
  --input-file examples/tech-survey/inputs.json \
  --name "Python 打包工具选型（uv / pip / Poetry）" \
  --out /tmp/ai-task-example-tech-survey

python scripts/ai-task.py evidence build /tmp/ai-task-example-tech-survey --advance
python scripts/ai-task.py skill route /tmp/ai-task-example-tech-survey --confirm
python scripts/ai-task.py run execute /tmp/ai-task-example-tech-survey
python scripts/ai-task.py run complete /tmp/ai-task-example-tech-survey
python scripts/ai-task.py reproduce /tmp/ai-task-example-tech-survey
```

## What to look for

- `evidence.json`: every finding cites at least one `src-xxx`; `unresolved`
  lists the questions the corpus could not answer.
- `skills_used.yaml`: Top-3 candidates with a rationale, plus `confirmed: true`.
- `output.md`: findings with inline citations, comparison matrix, unresolved
  questions, reference list and the acceptance table.
- `manifest.json`: hashes of template, skill index, inputs, evidence and output.

If you only want the evidence and routing steps (no run directory), you can
also call the library directly:

```bash
python -c "import sys; sys.path.insert(0,'src'); \
from ai_task import template, evidence; \
tpl = template.load_template('.', 'tech-survey'); \
task = template.instantiate(tpl, {'topic': 'uv 与 pip 打包对比'}); \
pack = evidence.build_evidence(task, '.', offline=True); \
print(pack['stats'])"
```