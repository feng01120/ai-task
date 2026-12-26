# Migration — 从手工对话、旧格式与 0.1.0 原型迁移

本文件说明三件事：怎么把「直接和 AI 对话」的旧习惯迁到 `ai-task` 的任务协议；怎么从相邻工具的格式迁入；以及本框架自身 schema/版本发生破坏性变更时的迁移流程。

## 1. 从「直接和 AI 对话」迁移

旧方式：一句 prompt，没有输入约束、没有证据、没有验收、做完就散。迁移分四步：

### 第 1 步：选模板（或先写模板）

| 你常做的事 | 对应模板 |
|---|---|
| 技术选型、方案调研、竞品对比 | `tech-survey`（输入：`topic`，可选 `context`） |
| 代码库改造计划、重构方案、迁移计划 | `codebase-plan`（输入：`repo`，可选 `goal_detail`） |
| 故障排查、报错定位、退出码分析 | `troubleshoot`（输入：`symptom`，可选 `environment`） |

都不匹配 → 先按 [`docs/templates.md`](templates.md) 写一个新模板，而不是硬套。

### 第 2 步：把「隐性要求」变成显式输入与约束

- 目标里必须出现的关键词（如 `Milvus`、`uv`、`Docker 退出码 137`）要放进 `inputs`（`topic`/`repo`/`symptom`）——证据检索的相关性门控是按输入值匹配的，只写在 `constraints` 里不会进入检索匹配；
- 可选输入（`context` / `goal_detail` / `environment`）尽量填：它们会进入任务文本，影响证据检索与技能路由；
- 如果你有无法模板化的特殊要求，写在模板的 `constraints` / `checklist` 里（改模板），或作为 `inputs` 里的自定义键（`inputs` 是开放的 object，但 `start` 只做占位符替换，不会校验额外键）。

### 第 3 步：接受两道强制门禁

1. **证据门禁**：`evidence_ready` 要求 findings 非空且 `citation_coverage == 1.0`。离线语料找不到相关来源时，正确的结果是 `run block --reason "..."`，而不是让模型凭空回答。
2. **技能确认门禁**：`skills_selected` 要求 `skills_used.yaml` 的 `confirmed: true` 且 `selected` 非空；高风险技能（`repo-patch-write`）还需 `--high-risk-confirm`。

### 第 4 步：用验收表达式替代「我觉得还行」

把「做完的标准」写成模板 `acceptance[].check`（上下文变量见 [`docs/protocol.md`](protocol.md) §6）。例如：

| 旧习惯 | 新写法 |
|---|---|
| 「结论要带来源」 | `citation_coverage >= 1.0 and findings_count >= 1` |
| 「至少比较三家」 | `sources_count >= 3` |
| 「要有对比表」 | `'对比矩阵' in output_text` |
| 「列出风险和回滚」 | `'风险' in output_text` |

### 迁移对照示例

**旧**：「帮我对比一下 Milvus、Qdrant、pgvector 哪个适合本地部署，最好有依据。」

**新**：

```bash
python scripts/ai-task.py start --template tech-survey \
  --input '{"topic": "本地向量数据库方案（Milvus、Qdrant、pgvector）", "context": "单机部署、离线可用、Python 生态"}' \
  --out runs/vector-db-local
python scripts/ai-task.py evidence build runs/vector-db-local --advance
python scripts/ai-task.py skill route runs/vector-db-local --confirm
python scripts/ai-task.py run execute runs/vector-db-local
python scripts/ai-task.py run complete runs/vector-db-local
```

## 2. 从相邻工具/格式迁入

| 来源 | 迁移方式 | 注意 |
|---|---|---|
| `promptfoo` / `DeepEval` / `Ragas` / `Inspect AI` 的评测集 | 不需要迁；两者定位不同——把 `runs/*/output.md`、`evidence.json` 作为它们的数据集输入即可 | 不要把 `eval/tasks.yaml` 当成通用评测集 |
| 现有技能清单（含 `when_to_use`、权限、风险字段的 YAML/MD） | 按 `schemas/skill.schema.json` 映射字段：触发短语 → `when_to_use`；禁用条件 → `when_not_to_use`；权限 → `permissions`；代价/风险 → `cost`/`risk`；失败说明 → `failure_modes`；正反例 → `examples` | 字段名是 `ai-task` 的约定；`adapter` 必填（用 `builtin` 占位即可）；映射后跑 `skill validate` |
| 其他 spec 工具（Spec Kit / OpenSpec）的 spec | 提取「目标 / 输入 / 步骤 / 验收」四块填进模板；其余内容放 `constraints` | 本项目不解析其他 spec 格式 |
| 外部检索服务 / 证据账本（evidence-ledger-mcp、dsh-wiki-notes 等） | 按 `docs/adapters.md` §3 适配器契约写 `search()`，通过 `extra_adapters` 注入，或作为 `external.url` 端点 | 返回值必须能被规格化成 `sources`（带 `url`、`text`、`claims`） |
| 手工整理的旧运行记录 | 把任务写成 `task.json`、证据写成 `evidence.json` 后用 `schema validate` 校验；随后按状态机重新走一遍（不伪造 `manifest.json`） | `manifest.json` 只由 `run complete` 写；手工造它没有意义 |

## 3. 从 0.1.0 原型到 0.2.0

`0.1.0` 是设计阶段内部原型（目录结构、CLI 形状与字段均未稳定），**不提供数据迁移工具**。处理方式：

- 旧的运行目录/模板/技能 YAML 请以 0.2.0 的 schema 为准重写（字段差异以 `schemas/*.schema.json` 为准）；
- 旧的 `manifest.json`（若存在）不要复用，重新 `run complete` 生成；
- 升级后请重新跑 `python scripts/check.py` 与 `python -m unittest discover -s tests -t .`。

## 4. 本框架 schema 的破坏性变更流程

当前 `schema_version = "1.0.0"`。策略见 `docs/compatibility.md`。当必须做破坏性变更时（删字段、改字段类型/语义、改枚举值、改 id 正则）：

1. 在 `CHANGELOG.md` 的 `## Unreleased` 下写清 **Breaking**、影响文件、迁移步骤；
2. 更新 `schemas/<name>.schema.json`（`schema_version` 升为 `2.0.0` 等）与 `schemas/index.yaml`、`config/schema-versions.yaml`；
3. 同步更新 `src/ai_task/version.py` 的 `SCHEMA_VERSION` 与涉及校验/生成的代码；
4. 在 `docs/migration.md` 新增一节「x.y → a.b 迁移」，给出**可执行**的迁移步骤（脚本优先：如 `scripts/migrate_schema.py`，如新增请在 PR 中一并提交）；
5. 更新 `fixtures/schema/<type>/` 的正反例与 `tests/`；
6. 重新生成样例运行（`demo --force`）与 `eval/report.*`，`eval --update-baseline`；
7. 如果旧版本仍受支持：校验器同时接受旧 `schema_version` 并给出弃用警告；否则在 `CHANGELOG.md` 明确说明「不兼容旧版」。

## 5. 项目命名冲突与改名预案（发布前必读）

`docs/prior-art.md` §3.2 记录了一个**同名不同物**的项目（GitLab `jamesoundb/ai_agents` 的 `skills/ai-task`）。当前仓库内名称约定：

- 命令行入口：`scripts/ai-task.py`；安装后的命令名：`ai-task`（`pyproject.toml` `[project.scripts]`）
- Python 包：`ai_task`（`src/ai_task/`）
- 环境变量：`AI_TASK_HOME`（仓库根目录定位）

若发布到 PyPI 前决定更换发行名（例如 `ai-task-protocol`），迁移步骤：

1. 改 `pyproject.toml` 的 `[project] name`（可保留 `ai-task` 命令名与 `ai_task` 包名不变，冲突只在发行名）；
2. `README.md`、`CITATION.cff` 与 docs 中出现的仓库名同步替换；
3. `CHANGELOG.md` 记录改名与原因（附 prior-art 链接）；
4. 不需要改任何数据文件格式（`schema $id` 是占位的 `https://ai-task.local/...`，与发行名无关）。

## 6. 回滚

- 代码回滚：`git revert` / `git checkout <tag>`；数据（`runs/`）与代码解耦，旧运行目录可保留不动；
- 样例运行与代码版本不匹配时，`demo --force` 重新生成即可；
- 已发布的评测基线：`git checkout eval/baseline.json` 恢复上一版阈值与指标。