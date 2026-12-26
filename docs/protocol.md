# Protocol — 运行目录、四类文档与状态机

本文件是 `ai-task` 的数据与流程协议。所有 schema 位于 `schemas/*.schema.json`，`schema_version` 为 `1.0.0`。
不支持的扩展字段一律放在 `extensions` 对象里（`task`、`skill` 支持；`evidence`、`run` 顶层不允许额外字段）。

## 1. 运行目录布局

一次任务运行对应一个目录（约定放在 `runs/<run_id>/`，也可以是你传给 `--out` 的任意路径）：

```
<run_dir>/
├── task.json          # 任务实例（schemas/task.schema.json）
├── task.md            # 人类可读版任务
├── run.json           # 运行记录（schemas/run.schema.json）
├── evidence.json      # 证据包（schemas/evidence.schema.json）
├── evidence.md        # 人类可读版证据包
├── skills_used.yaml   # 技能候选 + 激活 + 确认记录（miniyaml 格式）
├── output.md          # 最终输出（内联引用 + 验收对照表）
├── log.jsonl          # 只追加事件日志
├── review.md          # 复盘记录
└── manifest.json      # 复现清单（done 时写入）
```

`run.json` 用四个 `*_ref` 字段指向各阶段产物（`evidence_ref`、`skills_used_ref`、`output_ref`，以及隐含的 `manifest.json`）。当前实现里它们就是固定文件名。

## 2. task.json

由模板实例化而来，**创建后除状态/时间/引用字段外不应修改**；它是 manifest 里 `hashes.input` 的哈希对象。

| 字段 | 说明 |
|---|---|
| `schema_version` | `"1.0.0"` |
| `task_id` | `task-<template_id>-<8位十六进制>`，由 `(template_id, inputs, name)` 的规范 JSON 哈希得到，确定性 |
| `template_id` | 来源模板 id |
| `name` / `goal` | 名称与目标（模板占位符已替换） |
| `inputs` | 模板输入（含默认值） |
| `constraints[]` / `steps[]` / `checklist[]` / `evidence_required[]` | 原样继承自模板（占位符已替换） |
| `skills_allowed[]` | 允许被路由的技能 id 白名单 |
| `acceptance[]` | `{id, criterion, check?}`；`check` 是可机器判定的表达式（见 §6） |
| `output_format` | 目前约定为 `markdown` |
| `status` | 与 `run.status` 同步的状态枚举 |
| `created_at` / `updated_at` | UTC ISO-8601（`...Z`） |
| `evidence_ref` / `run_id` / `blocked_reason` | 引用与阻塞原因（`null` 或字符串） |
| `extensions` | 可选扩展对象 |

## 3. evidence.json

由 `evidence build`（`evidence.build_evidence`）生成。协议要点：

- **每个 finding 至少 1 条 citation，且引用的 `src-xxx` 必须存在于 `sources`**；
- `stats.citation_coverage` 必须等于「带有效引用的 findings / findings 总数」（无 findings 时为 `0.0`），否则 `validate_evidence` 报错；
- 每个 source 的 `url` 必须是 `http://`、`https://`、`file://` 或 `repo://` 开头（`uri` 格式），并带 `hash`（`sha256:<正文 sha256>`）；本地文件证据使用稳定的相对 URI `repo://<仓库相对路径>`；
- 检索失败、禁用、离线跳过都进 `degradation[]`（`status ∈ skipped | disabled | error`），不静默吞掉；
- 同一 `topic` 下同时出现 `supports` 与 `opposes` 的来源时写入 `conflicts[]`，并在 `unresolved[]` 里追加「冲突未解决」；
- `evidence_id = "ev-" + hash(query, source hashes, findings)[:12]`，确定性；
- `config_hash = "sha256:" + hash(offline, top_k, max_sources, max_findings, relevance 设置, corpus 文档 id 列表, local_files 路径（如有）, rewrite 规则, adapters)[:16]`。

字段速览：

| 字段 | 说明 |
|---|---|
| `query` / `rewritten_queries` | 原查询 = 任务 `goal`；改写查询至少 2 条（`config/rewrites.yaml`） |
| `sources[]` | `id`(`src-001`…)、`title`、`url`、`source_type`(`local_corpus`/`local_file`/`external_http`/`manual`)、`publisher`、`published_at`、`retrieved_at`、`credibility`(`high`/`medium`/`low`)、`snippet`、`hash` |
| `findings[]` | `id`(`f-001`…)、`statement`、`citations[]`、`confidence` |
| `conflicts[]` | `topic`、`source_ids[]`、`note` |
| `unresolved[]` | 未解决问题（无 findings、相关性不足补齐说明、冲突、降级、离线说明） |
| `degradation[]` | `adapter`、`status`、`detail` |
| `stats` | `queries`、`raw_results`、`filtered_irrelevant`（未入选候选数：低相关、补齐后剩余或超出 `max_sources`）、`deduplicated`、`findings`、`sources`、`citation_coverage`、`retrieval_calls` |
| `retrieval`（可选） | 本地文件证据的 `local_files[]` 路径，供 `reproduce` 重建证据包 |
| `config_hash` / `generated_at` / `task_id` / `evidence_id` / `schema_version` | 元数据 |

## 4. skills_used.yaml

由 `skill route --confirm`（`skill.build_selection`）写入：

```yaml
schema_version: "1.0.0"
task_id: "task-tech-survey-xxxxxxxx"
generated_at: "2026-12-26T00:00:00Z"
candidates:
  - {skill_id: comparison-matrix, name: ..., score: 16, cost: low, risk: low, activatable: true,
     matched_tokens: [...], matched_phrases: [...], rationale: "..."}
  - ...
selected: [comparison-matrix, local-corpus-search, fact-check]
confirmed: true
confirmed_by: "cli --confirm"
override: false
override_reason: ""
high_risk_candidates: []
high_risk_confirmed: false
excluded:
  - {skill_id: web-search, reason: "permission: network"}
  - ...
```

规则：

- `confirm=false` 时 `selected` 为空且 `confirmed=false`，**不能进入 `skills_selected`**；
- `selected_ids` 非空视为人工覆盖：`override=true`，`override_reason` 应写明原因；
- `risk: high` 的候选进入 `high_risk_candidates`，在 `high_risk_confirm=false` 时**永远不会**出现在 `selected` 里；
- 被排除技能必须带 `reason`（白名单外、`when_not_to_use`、前置条件、权限、超预算、无关键词命中）。

## 5. run.json 与状态机

`run.json` 关键字段：`run_id`、`task_id`、`template_id`、`status`、`state_history[]`、`acceptance_results[]`、`output_mode`（`builtin` 内置执行器 / `external` AI 或人工写入 / 初始 `null`）、`metrics{rework_count, retrieval_calls, skill_candidates, tokens, cost_usd}`、`blocked_reason`。外部输出用 `run write-output <run_dir> --file <md>` 记录：要求状态为 `skills_selected`（或返工时的 `executing`），写入后若从 `skills_selected` 进入 `executing`；`run complete` 与 `reproduce` 都会校验其 `[src-xxx]` 引用只能来自存档证据包且至少有一条。

### 5.1 状态与迁移

```
draft ──> evidence_ready ──> skills_selected ──> executing ──> review ──> done
  │             │                   │                │            │
  └─────────────┴───────────────────┴────────────────┴────────────┴──> blocked
blocked ──> draft | evidence_ready | skills_selected | executing | review
review  ──> executing   (返工：rework_count += 1)
done    ──> (终态，无出边)
```

| 目标状态 | 先决条件（不满足抛 `StateTransitionError`，CLI 退出码 2） |
|---|---|
| `evidence_ready` | `evidence.json` 存在；通过 `validate_evidence`；`findings` 非空；`stats.citation_coverage >= 1.0` |
| `skills_selected` | `skills_used.yaml` 存在；`confirmed: true`；`selected` 非空；若选中了 `high_risk_candidates` 则必须 `high_risk_confirmed: true` |
| `executing` | （由 `draft` 直接进入的路径不允许：只能从 `skills_selected` 或 `review` 进入） |
| `review` | `output.md` 存在且非空 |
| `done` | 全部验收表达式 `passed is True`（评估结果写入 `run.acceptance_results`；无论经 `run complete` 还是 `run advance --to done` 进入，都会写 manifest 与 `review.md`） |
| `blocked` | 必须提供非空 `reason`（写入 `run.blocked_reason` 与 `task.blocked_reason`）；从 `blocked` 恢复到非阻塞状态时清空 |

每次迁移都会：更新 `run.status/updated_at` 与 `task.status/updated_at`、追加 `state_history` 条目（`from/to/at/actor/reason`）、追加 `log.jsonl` 事件；进入 `done` 时写入 `acceptance_results`、`manifest.json` 与 `review.md`。

### 5.2 完成流程（`run complete` / `complete_run`）

1. 要求当前状态为 `executing` 或 `review`，`evidence.json` 与 `output.md` 存在；
2. 计算 `acceptance_results` 并写回 `run.json`；
3. 若任一验收项非 `True`：记录 `acceptance_failed` 日志并抛错（状态不变）；
4. 若 `output.md` 尚无 `## 验收对照` 段落：追加验收对照表；
5. 若当前是 `executing` 先迁到 `review`，再迁到 `done`（写 `acceptance_results`、manifest 与 `review.md`）。

### 5.3 事件日志 `log.jsonl`

每行一个 JSON 对象，至少含 `ts` 与 `event`。当前事件：`run_created`、`evidence_built`、`skills_recorded`、`output_written`、`transition`、`acceptance_failed`、`manifest_written`、`review_written`。只追加，不改写。

### 5.4 review.md

由 `write_review` 在进入 `done` 时生成，**每一项都从运行数据推导**，不写死：激活技能与确认人、缺失证据（`evidence.unresolved`）、返工点（`rework_count`），以及「下一次应修改的模板/技能/规则」——返工（附返工理由）、未裁定冲突、出错的适配器、只能人工判断的验收项，各对应一条改进项；只有这些信号都不存在时才写「无改进项」并附理由。人工复盘时可直接编辑该文件补充。

## 6. 验收对照与表达式上下文

`acceptance[].check` 是字符串表达式，用 `eval` 在空 builtins（仅额外提供 `len/any/all/min/max`）与以下上下文中求值：

| 变量 | 含义 |
|---|---|
| `citation_coverage` | `evidence.stats.citation_coverage`（float） |
| `findings_count` | findings 条数 |
| `sources_count` | sources 条数 |
| `unresolved_count` | unresolved 条数 |
| `conflicts_count` | conflicts 条数 |
| `output_text` | 待验收的 `output.md` 文本 |
| `steps_count` | 任务 `steps` 条数 |

没有 `check` 的验收项记为 `passed: null`（人工项），且 `done` 要求**全部** `True` —— 因此要让任务可自动完成，请给每个验收项写 `check`。
`check` 属于仓库内受信任的本地数据，**不是**给不可信输入用的沙箱（见 `SECURITY.md`）。

## 7. 退出码约定（CLI）

| 退出码 | 含义 |
|---|---|
| `0` | 成功 |
| `1` | 校验/闸门未通过（schema validate 失败、eval 未达阈值、demo 复现失败等） |
| `2` | 预期内的用户错误（`AiTaskError` 子类：状态迁移非法、缺文件、缺模板/技能、输入不合法）或参数错误 |

## 8. 相关 schema 文件

- `schemas/task.schema.json`、`schemas/skill.schema.json`、`schemas/evidence.schema.json`、`schemas/run.schema.json`
- 注册表：`schemas/index.yaml`；正反例夹具：`fixtures/schema/<type>/{valid_*,invalid_*}.json`