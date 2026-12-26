# Skills — 技能定义、路由与激活门禁

技能（skill）在 `ai-task` 里是**声明式的**：它描述「什么时候该用、什么时候不该用、需要什么前置条件与权限、代价多大、风险多大、会怎样失败」，而不是一段可执行代码。路由由确定性算法完成，可离线、可复现、每个排除都有理由。

- 定义目录：`skills/<id>.yaml`，索引：`skills/index.yaml`（`id` → `file`）
- Schema：`schemas/skill.schema.json`
- 校验：`python scripts/ai-task.py skill validate`

## 1. 技能字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `schema_version` | 是 | `"1.0.0"` |
| `id` | 是 | `^[a-z][a-z0-9-]{1,48}$`，全局唯一 |
| `name` / `version` / `description` | 是 | 名称、语义化版本（`x.y.z`）、一句话说明 |
| `when_to_use[]` | 是 | 触发短语列表（≥1 条）。路由时**既用于关键词打分，也作为短语命中检测**（长度 ≥2 的条目若出现在任务文本中，每个 +3 分） |
| `when_not_to_use[]` | 否 | 若其中任一非空字符串出现在任务文本（小写包含）里，该技能**直接排除**，理由 `when_not_to_use: ...` |
| `inputs[]` / `outputs[]` | 否 | 输入输出的约定名（如 `task.goal`、`evidence.findings`），用于文档与人工审阅 |
| `preconditions[]` | 否 | 合法值：`input:<name>`（任务 `inputs[name]` 非空）、`evidence_pack`（运行目录已有证据包或路由时 `--evidence`）、`always` |
| `permissions[]` | 否 | 取值：`read`、`local`、`network`、`write`。缺失的权限导致排除 `permission: <perm>` |
| `cost` | 是 | `low` / `medium` / `high`；与 `--budget` 比较，超过预算被排除 `cost exceeds budget` |
| `risk` | 否 | `low` / `medium` / `high`。`high` 的技能永不自动激活（见 §4） |
| `failure_modes[]` | 是 | 至少 1 条：这个技能会怎样失败（用于复盘与评测设计） |
| `examples` | 是 | `{positive: [...], negative: [...]}` 各至少 1 条正反例 |
| `adapter` | 是 | 执行器/适配器标识（如 `builtin`、`external_http`）；路由只把它记入候选，不调用它 |
| `extensions` | 否 | 扩展字段 |

## 2. 路由算法（`skill.route`）

输入：`task`（task.json 内容）、全部技能、`topk`（默认 3）、`offline`（默认 True）、`budget`（默认 `high`）、`evidence_present`、`permissions_granted`、`allow_high_risk`。

默认权限集合：`{read, local}`；`offline=False` 时再自动加上 `network`。`write` 必须显式授予（CLI 路由命令不授予 `write`，只有库调用/测试会显式传入）。

按顺序对每个技能执行过滤（被排除的记入 `excluded[]`，含 `skill_id` 与 `reason`）：

1. **白名单**：若任务声明了 `skills_allowed`，不在名单内 → `not listed in task.skills_allowed`
2. **禁用短语**：`when_not_to_use` 命中 → `when_not_to_use: <短语>`
3. **前置条件**：`input:<name>` 缺失 → `precondition: missing input '<name>'`；`evidence_pack` 缺失 → `precondition: evidence_pack required`；未知前置条件 → `precondition: unknown precondition '<x>'`
4. **权限**：缺少任一权限 → `permission: <perm>`
5. **预算**：`cost` 等级 > `budget` → `cost exceeds budget`

打分（对通过过滤的技能）：

- 文本 = 任务 `name` + `goal` + `inputs` 扁平值 + `steps` + `constraints` + `checklist` + `evidence_required`（`skill.task_text`）
- 技能文本 = `name` + `description` + `when_to_use`（`skill.skill_text`）
- 分词（`util.tokenize`）：英文小写单词（长度 ≥2，去停用词）+ 中文连续汉字的**重叠二元组**（去停用词）
- `overlap = |任务 token ∩ 技能 token|`
- `phrase_hits = [p ∈ when_to_use : len(p) >= 2 且 p 小写出现在任务文本]`
- **score = len(overlap) + 3 × len(phrase_hits)**；score ≤ 0 → `no keyword match`
- 排序：`(-score, skill_id)`（稳定、确定性），取前 `topk` 个进入 `candidates[]`

每个候选包含：`skill_id`、`name`、`score`、`matched_tokens[]`、`matched_phrases[]`、`rationale`（可读理由）、`cost`、`risk`、`activatable`（`risk == high` 且未 `allow_high_risk` 时为 `false`）。

返回对象还包含：`excluded[]`、`high_risk_candidates[]`、`confirmation_required: true`、`top_k`、`offline`、`task_id`。

> 说明：这是词面匹配基线，不是语义检索。它的优点是离线、可解释、逐字节可复现；改进方向（如加入同义词表或向量召回）必须保持确定性与 eval 可回归，见 `docs/evaluations.md`。

## 3. 从候选到激活（`skill.build_selection`）

路由结果只是「候选」。写入 `skills_used.yaml` 并允许进入 `skills_selected` 需要**显式确认**：

| 场景 | 调用 | 结果 |
|---|---|---|
| 未确认 | `confirm=False` | `confirmed: false`，`selected: []`；状态无法推进 |
| 确认 Top-K | `confirm=True` | `selected` = 候选中非高风险被阻者；`confirmed: true` |
| 人工覆盖 | `selected_ids=[...]` | 只保留 `selected_ids ∩ candidates`（且非被阻高风险）；`override: true`，记录 `override_reason` |
| 高风险确认 | `high_risk_confirm=True` | 允许 `selected` 含 `high_risk_candidates`；`high_risk_confirmed: true` |

CLI 对应：`skill route <run_dir> --confirm [--selected a,b --override-reason "..."] [--high-risk-confirm]`。
确认后若运行处于 `evidence_ready`，会自动迁移到 `skills_selected`。

**高风险技能**（当前只有 `repo-patch-write`）的两道门：

1. 路由时 → `activatable: false`，进入 `high_risk_candidates`，绝不会自动出现在 `selected`；
2. 状态迁移到 `skills_selected` 时 → 若 `selected` 含高风险但 `high_risk_confirmed` 非真，直接拒绝。

## 4. 当前内置技能（9 个）

| id | 定位 | 权限 | cost | risk | 前置条件 |
|---|---|---|---|---|---|
| `local-corpus-search` | 本地语料检索证据 | read, local | low | low | — |
| `web-search` | 外部联网检索（离线被权限过滤） | read, network | medium | low | — |
| `doc-reader` | 文档阅读与要点提取 | read, local | low | low | — |
| `codebase-scan` | 代码库分析与改造计划 | read, local | medium | low | `input:repo` |
| `log-triage` | 日志排查与根因分析 | read, local | medium | low | — |
| `comparison-matrix` | 方案对比矩阵 | read, local | low | low | — |
| `fact-check` | 事实与引用核查 | read, local | low | low | `evidence_pack` |
| `outline-writer` | 结构化报告提纲 | read, local | low | low | — |
| `repo-patch-write` | 仓库改写执行 | read, local, write | high | **high** | `input:repo` |

## 5. 新增技能

1. 复制一份现有 `skills/*.yaml` 改写字段（触发短语要写得具体，如「本地语料检索」而不是「检索」）；
2. 在 `skills/index.yaml` 的 `skills:` 下追加 `- id: <id>` / `file: <id>.yaml`；
3. `python scripts/ai-task.py skill validate` 应输出 `OK   <id>`；
4. 若希望被评测集覆盖：在 `eval/tasks.yaml` 某条任务的 `expected_skills` 里加入它（`tests/test_reproduce_eval.py` 要求每个技能至少被一条任务覆盖）；
5. `python scripts/check.py` 全绿后提交，并按 `CONTRIBUTING.md` 在 PR 中附 prior-art 检索记录。