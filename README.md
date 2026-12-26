# ai-task

> **作者 / Maintainer：@烬羽鱼** · GitHub [@feng01120](https://github.com/feng01120) · MIT License

**证据优先、可离线复现的个人 AI 任务框架（原版 CLI + 常驻 Skill 版）** —— 本地优先、单用户，纯 Python 标准库，零第三方依赖。

`ai-task` 把一次 AI 任务从「随手一句 prompt」变成一条**可检查、可复跑、可评测**的流水线：

> 任务模板 → 证据包（来源 + 引用）→ 技能路由与激活 → 状态机执行 → 输出与验收 → 运行清单（manifest）→ 离线复现与评测回归

它不替你调用大模型，也不假装自己是 agent 平台。它定义的是**协议与护栏**：一份任务必须长什么样、结论必须挂哪些证据、技能什么时候允许被激活、什么条件下才算 `done`、一次运行要留下哪些可复现的痕迹。

---

## 两个版本：原版 CLI 与常驻 Skill

仓库同时提供同一套协议的两个形态，代码与版本保持一致：

| 版本 | 位置 | 适合谁 / 怎么用 |
|---|---|---|
| **原版（CLI / 协议库）** | 仓库根：`scripts/ai-task.py`、`src/ai_task/`、`templates/`、`skills/` | 本地开发、脚本集成、评测与二次开发 |
| **Skill 版（常驻技能包）** | `skill/ai-task/` | 直接装进 Agent / 豆包用户技能目录，用自然语言触发「用 ai-task 做…」 |

Skill 版自带 `SKILL.md`、`references/workflow.md`、统一入口 `scripts/run_ai_task.py` 与内置离线运行时快照 `scripts/ai-task/`（纯标准库，不依赖本仓库所在路径）。安装：

```bash
# macOS / Linux：复制到当前环境的 workspace/.user_skills/（Doubao / Agent 用户技能目录）
cp -r skill/ai-task "<workspace>/.user_skills/ai-task"
python "<workspace>/.user_skills/ai-task/scripts/run_ai_task.py" --version
```

Windows PowerShell 用 `Copy-Item -Recurse skill\ai-task "<workspace>\.user_skills\ai-task"`。入口脚本在任意工作目录都能找到内置运行时（自动设置 `AI_TASK_HOME`），运行产物写到当前目录或 `--out` 指定位置。

Skill 标准流程：建任务 → 建证据包 → 技能路由确认 → **AI 撰写带 `[src-xxx]` 引用的草稿** → `run write-output` 登记 → `run complete` 验收 → `reproduce` 离线复现（外部输出 7 项检查）。细节见 [`skill/ai-task/SKILL.md`](skill/ai-task/SKILL.md) 与 [`skill/ai-task/references/workflow.md`](skill/ai-task/references/workflow.md)。

改完运行时代码后执行 `python scripts/sync_skill.py` 同步快照，`python scripts/sync_skill.py --check` 校验是否漂移；`scripts/check.py` 也会检查 `skill.runtime_sync`。

---

## 为什么需要它

和 AI 协作时最常见的四个失效模式，恰好都能被结构化手段拦住：

| 失效模式 | ai-task 的对应机制 |
|---|---|
| 结论没有依据、来源编造 | 证据包（`evidence.json`）：每条 finding 必须带 `[src-xxx]` 引用；`citation_coverage < 1.0` 不能进入 `evidence_ready`；没有 findings 只能 `blocked` |
| 技能/提示词「全都想用」 | 确定性技能路由：权限、前置条件、预算、`when_not_to_use` 逐层过滤，只保留 Top-K 候选；高风险技能永不自动激活 |
| 做到哪一步说不清，反复返工 | 显式状态机 `draft → evidence_ready → skills_selected → executing → review → done`，任何跳步被拒绝，返工计数可追踪 |
| 跑完就散，过两天复现不出来 | 运行清单 `manifest.json`（模板/技能索引/配置/输入/证据/输出哈希、git commit、依赖锁、平台）+ `reproduce` 离线逐项比对 |

## 与现有项目的关系

动手前先查了现有项目（「先查现有项目，再决定造什么」），结论写在 [`docs/prior-art.md`](docs/prior-art.md)：相邻现成物很多（技能路由库、LLM 评测框架、spec-driven 工具、引用校验工具、run manifest 方案），但**没有发现把「任务模板 → 证据包 → 技能激活 → 状态机 → manifest → 离线复现 → 评测回归」整条链路打包成零依赖本地协议层的项目**。因此本项目的定位不是重复造轮子，而是补齐这一段的粘合层，并在文档里明确列出可复用、可替换的相邻实现。

## 30 秒上手

要求：Python ≥ 3.11，无需 `pip install`。

```bash
# 1) 离线最小闭环（约 0.1 秒）：建任务 → 建证据包 → 路由技能 → 执行 → 验收 → 复现
python scripts/ai-task.py demo --force

# 2) 看一眼运行状态
python scripts/ai-task.py run status runs/sample-tech-survey

# 3) 跑公开评测集（24 条任务；报告写到 eval/report.{json,md}，本地生成物，不入库）
python scripts/eval.py

# 4) 一键自检（布局、schema 夹具、模板、技能、样例、样例运行复现、评测闸门、占位符扫描）
python scripts/check.py

# 5) 单元测试（83 条，stdlib unittest）
python -m unittest discover -s tests -t . -v
```

Windows PowerShell、macOS、Linux 命令一致（`python` 换成 `python3` 即可）。

走一遍真实任务流程（以 `examples/tech-survey` 为例）：

```bash
python scripts/ai-task.py start --template tech-survey \
  --input-file examples/tech-survey/inputs.json \
  --out /tmp/ai-task-demo

python scripts/ai-task.py evidence build /tmp/ai-task-demo --advance
python scripts/ai-task.py skill route /tmp/ai-task-demo --confirm
python scripts/ai-task.py run execute /tmp/ai-task-demo
python scripts/ai-task.py run complete /tmp/ai-task-demo
python scripts/ai-task.py reproduce /tmp/ai-task-demo
```

## CLI 速查

| 命令 | 作用 |
|---|---|
| `schema validate <files> [--type task\|skill\|evidence\|run]` | 按 JSON Schema 校验文档（零依赖 draft 2020-12 子集校验器） |
| `template list / validate / show <id>` | 任务模板列表、校验、查看 |
| `skill list / validate` | 技能索引列表、校验 |
| `skill route <task.json\|run_dir> [--topk 3] [--online] [--budget low\|medium\|high] [--evidence] [--confirm] [--selected a,b] [--override-reason ...] [--high-risk-confirm] [--json] [--verbose]` | 确定性技能路由；加 `--confirm` 把选择结果写入 `skills_used.yaml` 并推进状态 |
| `evidence build <run_dir> [--online] [--local-files PATH ...] [--advance]` | 生成证据包（离线：默认用本地夹具语料；`--local-files` 改用仓库内文件，来源记 `repo://<path>`；联网：需显式 `--online` 且配置了 `external`；不做缓存，每次重建） |
| `evidence validate <evidence.json>` | 校验证据包（schema + 引用完整性 + coverage 一致性） |
| `start --template <id> (--input '<json>' \| --input-file <file>) [--name ...] --out <run_dir>` | 从模板实例化任务并创建运行目录（`draft`） |
| `run status <run_dir>` | 查看状态、历史、产物勾选 |
| `run advance <run_dir> --to <state> [--reason ...]` | 显式状态迁移（会检查该状态的先决条件） |
| `run execute <run_dir>` | 内置确定性执行器：由任务 + 证据包合成 `output.md` |
| `run write-output <run_dir> --file <md\|-> [--actor external]` | 记录 AI/人工写好的 `output.md`（`output_mode=external`），校验 `[src-xxx]` 引用后推进到 `executing` |
| `run complete <run_dir>` | 执行验收表达式，全部 PASS 才推进到 `review → done`，写 manifest 与 `review.md` |
| `run block <run_dir> --reason <text>` | 进入 `blocked`（必须给理由）；可再 `run advance --to <state>` 恢复 |
| `reproduce <run_id\|run_dir>` | 离线复现：manifest 哈希、证据重建、输出校验（内置比对原文 / 外部校验引用与验收）、证据有效性逐项比对 |
| `eval [--out <dir>] [--update-baseline]` | 跑公开评测集，报告写到本地 `eval/report.{json,md}`（不入库），达不到阈值闸门即非零退出 |
| `demo [--out <dir>] [--force]` | 离线跑通最小闭环 |

脚本入口：`scripts/ai-task.py`（仓库内直接运行）；`pip install -e .` 后会得到同名的 `ai-task` 命令。

## 一次运行留下的东西

`runs/sample-tech-survey/` 是一份已提交的样例运行（由 `demo` 生成）：

| 文件 | 内容 |
|---|---|
| `task.json` / `task.md` | 任务实例：目标、输入、约束、步骤、检查清单、证据要求、允许技能、验收标准 |
| `evidence.json` / `evidence.md` | 证据包：改写后的查询、来源（含可信度/时效/哈希）、带引用的 findings、冲突、未解决问题、降级说明、统计 |
| `skills_used.yaml` | Top-K 候选及理由、最终激活的技能、确认状态、高风险确认、人工覆盖理由、被排除技能及原因 |
| `output.md` | 输出：带内联 `[src-xxx]` 引用的结论、模板专属段落（对比矩阵 / 改造步骤 / 根因假设）、未解决问题、参考来源、**验收对照表** |
| `run.json` | 运行记录：状态、`state_history`、指标（返工数、检索调用、token、成本） |
| `log.jsonl` | 只追加事件日志（创建、证据、技能、输出、状态迁移、manifest） |
| `review.md` | 复盘：从运行数据推导的改进项（返工、未裁定冲突、出错的适配器、只能人工判断的验收项），无信号时才写「无改进项」及理由 |
| `manifest.json` | 复现清单：框架版本、git commit、schema 版本、平台、依赖锁哈希、模型标识、各产物 sha256、指标 |

协议细节与每个字段的语义见 [`docs/protocol.md`](docs/protocol.md)。

## 状态机

```
draft ──> evidence_ready ──> skills_selected ──> executing ──> review ──> done
  │             │                   │                │            │
  └─────────────┴───────────────────┴────────────────┴────────────┴──> blocked
                                                                       │
   blocked ──(人工给出理由后恢复)──> draft | evidence_ready | skills_selected | executing | review
   review  ──(返工，rework_count += 1)──> executing
```

每一步迁移都带**先决条件**，不满足直接抛 `StateTransitionError`：

- → `evidence_ready`：`evidence.json` 存在、校验通过、至少 1 条 finding、`citation_coverage == 1.0`
- → `skills_selected`：`skills_used.yaml` 已确认、至少选了 1 个技能、高风险技能必须显式 `high_risk_confirm`
- → `review`：`output.md` 非空
- → `done`：模板里的全部验收表达式 PASS；无论经 `run complete` 还是 `run advance --to done`，都会写入 `acceptance_results`、manifest 与 `review.md`
- → `blocked`：必须给非空理由（证据不足时引导进入 blocked，而不是编造结论）

## 评测与回归

公开评测集 `eval/tasks.yaml`：24 条合成任务（`tech-survey` 8 / `codebase-plan` 8 / `troubleshoot` 8），覆盖全部 3 个模板与全部 9 个技能，每条都声明 `expected_skills`、`required_evidence`、`failure_modes`。许可证 CC-BY-4.0，语料与任务均为合成数据。

最近一次基线（`eval/baseline.json` → `last_report`，只记录确定性指标，重跑无差异）：

| 指标 | 基线值 | 阈值 | 通过 |
|---|---|---|---|
| `completion_rate` | 1.0 | ≥ 0.95 | 是 |
| `skill_top3_hit_rate` | 1.0 | ≥ 0.80 | 是 |
| `citation_traceability_rate` | 1.0 | ≥ 0.90 | 是 |
| `rework_rate` | 0.0 | 追踪项 | — |
| `tokens` / `cost_usd` | 0 / 0.0 | 追踪项 | — |

说明：离线确定性执行器不调用模型，所以 token 与成本为 0；`avg_latency_ms` 与 `generated_at` 随机器负载和运行时刻变化，只写入本地生成的 `eval/report.{json,md}`，不进基线。`eval/report.{json,md}` 与 `eval/failures/` 均为运行时生成物（已 gitignore），跑 `eval` 或 `check.py` 不会弄脏工作区。`skill_top3_hit_rate` 衡量「期望技能是否出现在 Top-3 候选里」，指标定义、任务构造方式与局限见 [`docs/evaluations.md`](docs/evaluations.md)。评测不达标时 `eval` 以非零退出，可直接作为 CI 闸门。

## 复现

```bash
python scripts/reproduce.py sample-tech-survey      # 复现单个运行（按 run_id 或目录）
python scripts/reproduce_release.py                 # 把发布所需文件复制到干净临时目录后复现全部 runs/
```

`reproduce` 检查两套输出模式：内置输出共 6 项——`task.json` / `evidence.json` / `output.md` 的哈希与 manifest 一致；离线重建的证据包（去掉时间字段后）与存档一致；由证据包重建的输出（忽略末尾验收对照表）与存档一致；存档证据包仍通过校验。AI/人工用 `run write-output` 写入的输出共 7 项——哈希与证据重建同上，但不再重写原文，改为检查 `output.citations`（至少一条 `[src-xxx]` 且全部来自证据包）与 `output.acceptance`（重新验收全部 PASS）。`reproduce_release.py` 额外保证「换一个干净目录也能复现」，不依赖工作区里的残留文件。细节见 [`docs/reproducibility.md`](docs/reproducibility.md)。

## 仓库结构

```
ai-task/
├── README.md / LICENSE / CONTRIBUTING.md / CODE_OF_CONDUCT.md / SECURITY.md
├── CHANGELOG.md / CITATION.cff / pyproject.toml / requirements.lock
├── Dockerfile / .dockerignore / .gitignore / .editorconfig
├── src/ai_task/            # 纯标准库实现（CLI、模板、证据、技能路由、状态机、run、复现、评测、mini YAML、schema 校验）
├── scripts/                # ai-task.py、check.py、eval.py、reproduce.py、reproduce_release.py、build_fixtures.py、sync_skill.py
├── skill/ai-task/          # 常驻 Skill 版：SKILL.md、references/workflow.md、scripts/run_ai_task.py + 内置运行时快照
├── schemas/                # task / skill / evidence / run 四类 JSON Schema + index.yaml
├── templates/              # tech-survey、codebase-plan、troubleshoot
├── skills/                 # 9 个技能定义 + index.yaml
├── config/                 # default.yaml（检索/外部适配器）、rewrites.yaml、schema-versions.yaml
├── fixtures/               # corpus/ 合成语料（48 篇）、schema/ 正反例夹具
├── examples/               # 3 个可运行样例（每模板 1 个）
├── runs/sample-tech-survey # 已提交的样例运行（可离线复现）
├── eval/                   # tasks.yaml（24 条）、baseline.json（阈值 + 确定性基线）；report.* 与 failures/ 运行时生成，不入库
├── docs/                   # 协议、适配器、技能、模板、复现、评测、迁移、兼容性、非目标、治理、FAQ、prior-art、quickstart
├── tests/                  # 86 条 unittest
└── .github/                # CI 工作流、Issue 模板、PR 模板
```

## 扩展

- **加模板**：在 `templates/<id>.yaml` 写一份模板（含 `inputs / steps / acceptance / sample_inputs`），登记到 `templates/index.yaml`，跑 `python scripts/ai-task.py template validate`。
- **加技能**：在 `skills/<id>.yaml` 写 `when_to_use / when_not_to_use / preconditions / permissions / cost / risk / failure_modes / examples / adapter`，登记到 `skills/index.yaml`，跑 `python scripts/ai-task.py skill validate`。高风险技能请设 `risk: high`（永不自动激活）。
- **加语料**：往 `fixtures/corpus/*.jsonl` 追加文档（字段见 `evidence.py` 的 `CORPUS_REQUIRED`），或改 `config/default.yaml` 的 `retrieval.corpus_dir`。
- **本地文件 / 外部检索**：`evidence build --local-files <仓库内路径...>` 直接以本地仓库文件为证据源（也可以在 `config/default.yaml` 的 `local_files.paths` 预设，来源记 `repo://<相对路径>`）；联网检索配置 `external.enabled: true` 与 `external.url` 后 `evidence build --online`。失败会进入 `degradation`，不会静默吞掉。契约见 [`docs/adapters.md`](docs/adapters.md)。
- **加评测任务**：往 `eval/tasks.yaml` 追加一条，`python scripts/eval.py --update-baseline` 刷新基线（先看报告再更新）。

## 设计原则

1. **证据优先**：没有带引用的 findings，就没有结论；证据不足时进入 `blocked` 并写清原因。
2. **可离线**：默认完全离线（本地夹具语料），联网检索必须显式开启；核心路径零第三方依赖。
3. **确定性**：同一输入 → 同一 `task_id` / `evidence_id` / 输出 / 哈希，便于逐字节复现与回归。
4. **先查再做**：新功能/新技能落地前先看 [`docs/prior-art.md`](docs/prior-art.md) 与其中的「什么时候不用本项目」。
5. **小步可回滚**：运行目录自带 manifest 与日志；所有状态迁移可审计。

## 边界与非目标

`ai-task` 不是 agent 运行时、不是搜索引擎、不是模型评测平台，也不内置任何大模型调用。它约束的是**过程**；`output.md` 的写作质量仍取决于执行器（内置的是确定性离线执行器，用于把协议跑通、把评测做成可回归的基线）。完整清单见 [`docs/non-goals.md`](docs/non-goals.md)。

## 文档索引

| 文档 | 内容 |
|---|---|
| [`docs/prior-art.md`](docs/prior-art.md) | 现有项目检索过程、候选对比、差异点与结论 |
| [`docs/quickstart.md`](docs/quickstart.md) | 从零到第一次 `done` 的分步教程 |
| [`docs/protocol.md`](docs/protocol.md) | 运行目录、四类文档、状态机、验收表达式上下文 |
| [`docs/skills.md`](docs/skills.md) | 技能字段、路由算法、激活与确认规则 |
| [`docs/templates.md`](docs/templates.md) | 模板格式、占位符、验收与模板编写 |
| [`docs/adapters.md`](docs/adapters.md) | 检索适配器契约、离线/在线、降级记录、证据包生成流水线 |
| [`docs/reproducibility.md`](docs/reproducibility.md) | manifest 字段、reproduce 检查项、能复现与不能复现的边界 |
| [`docs/evaluations.md`](docs/evaluations.md) | 评测集设计、指标定义、基线与更新流程 |
| [`docs/migration.md`](docs/migration.md) | 从手工对话/旧格式迁移，schema 破坏性变更流程 |
| [`docs/compatibility.md`](docs/compatibility.md) | Python/OS 支持、schema 版本策略 |
| [`docs/non-goals.md`](docs/non-goals.md) | 明确不做什么 |
| [`docs/governance.md`](docs/governance.md) | 贡献、评审、发布、安全披露 |
| [`docs/faq.md`](docs/faq.md) | 常见问题 |

## 许可与引用

- 代码与文档：MIT（见 [`LICENSE`](LICENSE)）
- 评测任务与合成语料：CC-BY-4.0（见 `eval/tasks.yaml` 头部声明）
- 引用信息：见 [`CITATION.cff`](CITATION.cff)

## 质量闸

提交前的四道闸，CI 与本地一致：

```bash
python scripts/check.py                   # 布局 + schema 夹具 + 模板/技能/样例 + skill 同步 + 样例运行复现 + 评测闸门 + 占位符扫描
python -m unittest discover -s tests -t . -v  # 86 条单元测试
python scripts/eval.py                        # 评测闸门（写本地生成物 eval/report.*，已 gitignore）
python scripts/reproduce_release.py           # 干净副本复现样例运行
```