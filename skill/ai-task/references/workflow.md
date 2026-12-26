# ai-task workflow reference

配套 `SKILL.md` 的速查与排错；运行时版本 v0.2.2，零第三方依赖（Python 标准库）。

## 完整命令示例

```bash
SKILL="/absolute/path/to/workspace/.user_skills/ai-task"
CLI="python \"$SKILL/scripts/run_ai_task.py\""

# 0) 查看模板与技能
$CLI --version
$CLI template list
$CLI template show tech-survey
$CLI skill list

# 1) 创建运行目录
$CLI start --template tech-survey \
  --input '{"topic": "Python 打包与依赖管理（uv、pip、Poetry）", "context": "本地优先、离线可复现"}' \
  --out runs/tech-survey-uv

# 2) 生成证据包并推进到 evidence_ready
$CLI evidence build runs/tech-survey-uv --advance
$CLI evidence validate runs/tech-survey-uv/evidence.json

# 3) 技能路由与确认
$CLI skill route runs/tech-survey-uv --verbose
$CLI skill route runs/tech-survey-uv --confirm

# 4) 由 AI/人工撰写草稿，再登记为外部输出
#    （草稿必须含真实 [src-xxx] 引用；不要用 run execute 作为最终交付）
$CLI run write-output runs/tech-survey-uv --file draft.md --actor ai-agent

# 5) 验收并完成
$CLI run complete runs/tech-survey-uv
$CLI run status runs/tech-survey-uv

# 6) 离线复现（外部输出为 7 项检查）
$CLI reproduce runs/tech-survey-uv
```

`run_dir` 可以传相对或绝对路径；运行目录之外的草稿文件不会被复制进归档，草稿内容会写入 `<run_dir>/output.md`。

## 状态机

```
draft ──> evidence_ready ──> skills_selected ──> executing ──> review ──> done
  │             │                   │                │            │
  └─────────────┴───────────────────┴────────────────┴────────────┴──> blocked
```

- `start` 创建 `draft`。
- `evidence build --advance` 要求 findings ≥1 才进入 `evidence_ready`；无 findings 时只能用 `run block`。
- `skill route --confirm` 写 `skills_used.yaml` 并进入 `skills_selected`。
- `run write-output` 在 `skills_selected` 时进入 `executing`；在 `executing`（返工）时覆盖 `output.md` 并保持状态。
- `run complete` 做验收 + 外部引用校验，通过后经 `review` 到 `done`，写 `manifest.json` 与 `review.md`。
- `run block <run_dir> --reason "<text>"` 进入 `blocked`；恢复用 `run advance <run_dir> --to <state> --reason "..."`。

## 证据包（evidence.json）

顶层字段：`task_id`、`query`、`rewritten_queries`、`sources[]`、`findings[]`、`conflicts[]`、`unresolved[]`、`degradation[]`、`stats`、`config_hash`、`generated_at`、`evidence_id`、`schema_version`；本地文件模式额外有 `retrieval.local_files`。

- `sources[]`：`id`（`src-001`…）、`title`、`url`（`http://` / `https://` / `file://` / `repo://`）、`source_type`（`local_corpus` / `local_file` / `external_http` / `manual`）、`publisher`、`published_at`、`retrieved_at`、`credibility`、`snippet`、`hash`。
- `findings[]`：`id`、`statement`、`citations[]`（必须全部指向包内 source）、`confidence`。
- `stats`：`raw_results == filtered_irrelevant + deduplicated + sources`；`citation_coverage` 必须等于「带有效引用的 findings / findings 总数」。
- 默认离线夹具语料在 `scripts/ai-task/fixtures/corpus/*.jsonl`（48 篇、16 主题，覆盖 Python 打包、Web 框架、向量数据库、Docker、DNS、CI 等）。

### 相关性门控

- 主输入字段由任务模板的第一个必填输入决定（`topic` / `repo` / `symptom`），与 `task.json` 键顺序无关。
- 去掉套话 token（`方案`、`对比`、`结论`、`数据`、`指南` 等）后，结果与主输入 token 重叠 ≥ `relevance.min_primary_overlap`（默认 2；主输入 token 不足 2 个时要求全中）才算**强相关**。
- 强相关不足 `relevance.min_sources`（默认 3）条时，用至少命中 1 个非套话输入 token 的弱候选补齐，并在 `unresolved` 写「相关性不足：仅 N 条强相关来源…」。弱候选不能当强证据用。
- 未入选结果计入 `stats.filtered_irrelevant`。

### 本地文件证据（`--local-files`）

- `evidence build <run_dir> --advance --local-files PATH [PATH ...]`，路径相对**运行时根** `$SKILL/scripts/ai-task/`，必须在根内；越界或不存在写入 `degradation`（adapter `local_files`，status `error`）。
- 支持文件或目录；目录递归扫描按 `local_files.extensions` 白名单过滤（`.md .txt .py .yaml .yml .json .toml .rst .sh ...`），跳过 `.git`、`__pycache__`、隐藏目录、超大/不可读文件；跳过原因写入 `degradation`（status `skipped`）。显式文件路径不受扩展名限制。
- 来源：`title=相对路径`、`url=repo://<相对路径>`、`source_type=local_file`、`publisher=local file`、`credibility=high`、`hash=sha256(全文)`、`published_at=null`。
- 指定 `--local-files` 后不再混入夹具语料；`evidence.json` 会保存 `retrieval.local_files` 供 `reproduce` 用同样路径重建。

## 输出要求（外部 AI/人工输出）

- 文件必须是非空 markdown，关键结论带至少一条内联 `[src-xxx]`，且所有 `[src-xxx]` 必须是 `evidence.json` 中存在的 source id。
- 必须包含对应模板的验收关键词：

| 模板 | 输出关键词 |
|---|---|
| `tech-survey` | `对比矩阵` |
| `codebase-plan` | `改造步骤`、`风险` |
| `troubleshoot` | `根因假设`、`验证方法` |

- 建议结构：结论 → 模板专属段落（对比矩阵/改造步骤/根因假设）→ 风险与回滚/验证方法 → 未解决问题与冲突 → 参考来源（把 `[src-xxx]` 与标题/URL 列出）。
- `complete` 时的外部引用校验规则：至少一条引用，未知 id 或没有引用都会被拒；修正后重新 `run write-output`（状态仍为 `executing`）即可覆盖，再 `run complete`。

## `reproduce` 检查项

- 内置输出模式（`run execute`）：6 项 —— `manifest_hash.input`、`manifest_hash.evidence`、`manifest_hash.output`、`evidence.normalized_equal`、`output.equal`、`evidence.valid`。
- 外部输出模式（`run write-output`）：7 项 —— 3 项 manifest 哈希、`evidence.normalized_equal`、`output.citations`、`output.acceptance`、`evidence.valid`（不比较原文）。
- `evidence.normalized_equal` 忽略时间类字段（`generated_at`、`retrieved_at`、`created_at`、`updated_at`、`timestamp`、`execution_time_utc` 等），从语料/本地文件重建后逐字段比对。
- 任一 FAIL 退出码 1；全部 PASS 打印 `reproduce OK: <run_id>`。

## 技能路由速查

- 路由是确定性的关键词/短语评分（英文词 + 中文二元组），不是语义模型；输出 Top-K 候选、每个候选的 `matched_tokens`、`matched_phrases`、`cost`、`risk` 与排除原因。
- 高风险（`risk: high`）技能永不自动选中；需 `--selected` 显式指定并加 `--high-risk-confirm`，写明 `--override-reason`。
- 预算 `--budget low|medium|high` 影响候选；`--online` 仅用于需要网络权限的技能评估。
- 常用技能包括：`comparison-matrix`、`local-corpus-search`、`fact-check`、`codebase-scan`、`log-triage`、`doc-reader`、`outline-writer`、`web-search`（需网络）、`repo-patch-write`（高风险）。

## 配置速查（`scripts/ai-task/config/default.yaml`）

- `retrieval.top_k`（默认 8）、`retrieval.max_sources`（默认 8）、`retrieval.max_findings`（默认 8）、`retrieval.corpus_dir`。
- `relevance.min_primary_overlap: 2`、`relevance.min_sources: 3`。
- `local_files.enabled: true`、`local_files.paths: []`（可预设默认本地路径）、`local_files.max_file_bytes: 200000`、`local_files.max_files: 200`、`local_files.extensions: [...]`。
- `external.enabled: false`、`external.url: ""`：默认离线，`--online` 也不调用外部接口；配置后才走 `ExternalHttpAdapter`。

## 排错表

| 现象 | 原因 | 处理 |
|---|---|---|
| `evidence pack has no findings; missing evidence must block` | 语料/本地文件与主题无强相关来源 | 用 `run block` 并说明缺什么；换更具体主题或补充本地文件后再试 |
| `evidence.json` 只有 1-2 条强来源且 `unresolved` 提示「相关性不足」 | 主题过窄或语料覆盖不足 | 让用户确认是否接受低相关补齐，输出里必须明示；优先补充来源或换模板输入 |
| `state: ... cannot transition` / 状态错误 | 跳步或重复操作 | `run status <run_dir>` 查状态与合法迁移；不要手改 `run.json` |
| `write-output requires state skills_selected/executing` | 还没确认技能或运行已 done | 先 `skill route --confirm`；返工需先回到 `executing`（`run advance --to executing`） |
| `external output citations invalid: ...` | 草稿有未知引用或无引用 | 改为 `evidence.md` 中的 `src-xxx`，重新 `write-output` 后 `complete` |
| `acceptance` 某项 FAIL | 缺少模板关键词或来源不足 | 对照上表补段落；来源不足只能补证据后重跑，不能伪造 |
| `reproduce FAILED: evidence.normalized_equal` | 语料/配置/本地文件变更或改了 `config/default.yaml` | 有意变更则新建运行；不要编辑已完成的 `evidence.json` |
| `reproduce FAILED: output.acceptance/output.citations`（外部输出） | 存档 `output.md` 被手工改动且未过 `complete` | 用 `run write-output` 重新登记并通过 `complete`，不要手写 `manifest.json` |
| `Cannot locate an ai-task root` | 直接运行 `ai-task.py` 且不在仓库内，或 `AI_TASK_HOME` 失效 | 改用 `$SKILL/scripts/run_ai_task.py`；它自动设置 `AI_TASK_HOME` |
| `manifest.git_commit` 为 `unknown` | 运行副本不是 git 仓库或无 git | 仅记录字段，不影响验收/复现判定；不需要处理 |

## 运行目录里的文件

| 文件 | 用途 |
|---|---|
| `task.json` / `task.md` | 任务实例：目标、输入、约束、步骤、验收标准 |
| `evidence.json` / `evidence.md` | 证据包：来源、findings、冲突、未解决问题、降级、统计 |
| `skills_used.yaml` | Top-K 候选、选择、确认与人工覆盖记录 |
| `output.md` | 最终输出（含验收对照表的由内置执行器追加；外部输出保留草稿正文） |
| `run.json` | 状态、状态历史、`output_mode`、验收结果、指标 |
| `log.jsonl` | 只追加事件日志 |
| `review.md` | 复盘与改进项（返工、未裁定冲突、适配器出错等） |
| `manifest.json` | 复现清单：版本、平台、依赖锁、模型标识、各产物 sha256、输出模式 |

不要手工编辑这些文件来绕过门禁；需要改内容时用 CLI 重新登记输出或新建运行。