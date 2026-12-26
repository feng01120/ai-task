# Templates — 任务模板、占位符与验收表达式

模板定义「一类任务」长什么样：需要哪些输入、目标怎么写、步骤与检查清单是什么、要什么证据、允许哪些技能、怎样算完成。`start` 时把模板 + 输入实例化成 `task.json`。

- 目录：`templates/<id>.yaml`，索引：`templates/index.yaml`
- 校验：`python scripts/ai-task.py template validate`（也可 `show <id>` 查看完整 JSON、`list` 列出全部）

## 1. 模板字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `schema_version` | 是 | `"1.0.0"` |
| `id` | 是 | 小写短横线 id，需与 `templates/index.yaml` 登记一致 |
| `name` | 是 | 任务名模板；`{input_name}` 会被替换 |
| `description` | 是 | 一句话说明 |
| `goal` | 是 | 目标模板，支持 `{input_name}` 占位符 |
| `inputs[]` | 是 | 每项 `{name, description, required, default?}`；`required: true` 的输入缺失时 `instantiate` 抛 `ValidationError`；非必填且有 `default` 时自动补齐 |
| `constraints[]` | 是 | 约束列表（支持占位符） |
| `steps[]` | 是 | 至少 1 条步骤（支持占位符） |
| `checklist[]` | 是 | 检查清单（支持占位符） |
| `evidence_required[]` | 是 | 至少 1 条证据要求（支持占位符） |
| `skills_allowed[]` | 是 | 允许路由的技能 id 列表（白名单） |
| `acceptance[]` | 是 | 至少 1 项 `{id, criterion, check?}`；`check` 见 §3 |
| `output_format` | 是 | 目前为 `markdown` |
| `sample_inputs` | 否（但建议有） | 一组可直接跑通的示例输入，`*_inputs` 约定被 `cli.start` 在没有 `--input` 时使用，也被 `demo` 使用 |

## 2. 占位符与实例化

占位符写法 `{name}`，`name` 取自合并后的输入（用户输入 + 默认值）。替换规则（`template.render_text`）：

- 输入里存在的名字 → 替换为 `str(value)`；
- 不存在的名字 → **原样保留**（如 `{unknown}` 仍是 `{unknown}`），便于分阶段填充；
- 非法格式字符串（`string.Formatter().parse` 抛错）→ 原样返回，不崩溃。

实例化（`template.instantiate`）细节：

- 校验输入是 dict；按 `inputs[].required` 检查缺失或空字符串（`None` / `""` 视为缺失）并抛 `ValidationError: missing required input(s): ...`；
- 用 `default` 补齐未提供的可选输入；
- `task_id = "task-<template_id>-" + hash(template_id, 清洗后的 inputs, 最终 name)[:8]`（规范 JSON 的 sha256 前 8 位）→ **同输入必然同 id**；
- `name` 与所有文本字段做占位符渲染；`acceptance[].criterion` 也渲染，`check` 表达式原样保留；
- 任务名还可以通过 `start --name "..."` 覆盖（覆盖后会改变 `task_id`，因为 name 参与哈希）。

## 3. 验收表达式（`acceptance[].check`）

`check` 在 `run complete` / `eval` / 迁移到 `done` 时求值，上下文变量：

| 变量 | 类型 | 含义 |
|---|---|---|
| `citation_coverage` | float | 证据包里的引用覆盖率（0–1） |
| `findings_count` | int | findings 数量 |
| `sources_count` | int | sources 数量 |
| `unresolved_count` | int | unresolved 数量 |
| `conflicts_count` | int | conflicts 数量 |
| `output_text` | str | `output.md` 全文（含或不含验收表均可） |
| `steps_count` | int | 任务步骤数 |

运行环境：`eval(expr, {"__builtins__": {}, "len": len, "any": any, "all": all, "min": min, "max": max}, ctx)`。
要求表达式确定、无副作用、不依赖时间/随机数。写不出机器可判定的标准时省略 `check`（记为 `passed: null`，人工项）——但注意 `done` 要求全部 `True`，所以想让任务能自动完成，每个验收项都要有 `check`。

常用写法：

```yaml
- id: citations
  criterion: "关键结论 100% 带引用"
  check: "citation_coverage >= 1.0 and findings_count >= 1"
- id: matrix
  criterion: "输出包含对比矩阵"
  check: "'对比矩阵' in output_text"
- id: steps
  criterion: "输出包含改造步骤且步骤不少于 3 条"
  check: "'改造步骤' in output_text and steps_count >= 3"
```

## 4. 内置模板

| id | 适用场景 | 必填输入 | 允许技能 | 验收要点 |
|---|---|---|---|---|
| `tech-survey` | 技术调研与方案对比 | `topic`（可选 `context`） | local-corpus-search, web-search, doc-reader, comparison-matrix, fact-check, outline-writer | 引用覆盖 1.0、来源 ≥ 3、含「对比矩阵」、未解决/冲突 ≥ 1 |
| `codebase-plan` | 代码库改造计划 | `repo`（可选 `goal_detail`） | codebase-scan, repo-patch-write, doc-reader, outline-writer, fact-check, local-corpus-search | 引用覆盖 1.0、来源 ≥ 2、含「改造步骤」且步骤 ≥ 3、含「风险」 |
| `troubleshoot` | 故障排查 | `symptom`（可选 `environment`） | log-triage, local-corpus-search, web-search, doc-reader, fact-check, outline-writer | 引用覆盖 1.0、来源 ≥ 2、含「根因假设」与「验证方法」、未解决/冲突 ≥ 1 |

输出段落由内置执行器（`run.compose_output_md`）按模板 id 追加：`tech-survey` → `## 对比矩阵`；`codebase-plan` → `## 改造步骤` + `## 风险与回滚`；`troubleshoot` → `## 根因假设` + `## 验证方法`。公共段落：`## 结论`、`## 未解决问题`、`## 参考来源`，完成时追加 `## 验收对照`。

## 5. 写一个新模板的检查清单

1. `id` 与文件名一致，并登记到 `templates/index.yaml`；
2. 必填输入越少越好（1–2 个），可选输入给 `default`；
3. `goal` 里的关键名词应来自用户输入（渲染后 `goal` 会作为证据检索的查询）；
4. 每个 `acceptance` 项都有可判定的 `check`，且用内置离线执行器能真实 PASS；
5. 提供 `sample_inputs` 并能在离线语料（`fixtures/corpus/`）里检索到足够来源；
6. 在 `examples/<name>/` 添一个可运行样例（`example.json` + `inputs.json` + `README.md`）——`scripts/check.py` 会实例化并检查证据非空；
7. 跑 `python scripts/ai-task.py template validate` 与 `python scripts/check.py`。