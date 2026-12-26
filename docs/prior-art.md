# 第 0 节：现有项目检索（prior art）

> 本文是 `ai-task` 的「先查再做」记录：在动手实现之前，先系统检索是否已有现成项目/规范解决了同样的问题，
> 避免二次造轮子；同时明确本项目**不做什么**、**哪些部分应当复用而不是重写**、**差异点到底在哪**。
> 任何新增模板、技能、适配器或协议字段之前，请先按文末「维护约定」重跑检索并在此追加记录。

- 检索日期：2026-12-26
- 检索工具：通用网页搜索（中英文检索式，见 §2）
- 结论摘要：相邻现成物很多，覆盖单点问题（技能路由、引用校验、评测框架、spec 驱动、run manifest、trace 标准），
  但**未发现把「任务模板 → 证据包 → 技能路由与激活 → 状态机 → manifest → 离线复现 → 评测回归」整条链路
  以零依赖、本地优先、可离线运行的方式收进同一份协议层并提供参考实现 + 公开评测集的项目**。
  这是本项目的差异点候选，也决定了「单点不重造、整链做粘合」的实现策略。

---

## 1. 我们到底要检索什么

`ai-task` 想解决的问题可以拆成 7 个环节：

| # | 环节 | 关键问题 |
|---|---|---|
| ① | 任务模板 | 任务能不能被结构化表达（目标/输入/步骤/证据要求/验收标准），而不是一句 prompt？ |
| ② | 证据包 | 结论能不能 100% 挂到可回溯的来源上？冲突/未解决问题/降级有没有显式记录？ |
| ③ | 技能索引与路由 | 什么时候该激活哪个技能？没权限、缺前置条件、超预算的技能能不能被挡住？ |
| ④ | 激活与确认 | 候选 ≠ 激活；高风险技能能不能被门禁拦住，必须人工显式确认？ |
| ⑤ | 状态化执行 | 做到哪一步了？跳步能不能被拒绝？返工次数能不能被统计？ |
| ⑥ | 运行清单与复现 | 一次运行留下了什么，换一台机器/一个目录能不能复现？ |
| ⑦ | 评测与回归 | 改完模板/技能/路由规则之后，效果是变好还是变差？有没有不达标的退出码？ |

检索时按这 7 个环节逐一对照：每一环「有谁做过」「成熟度如何」「能不能拿来就用」。

## 2. 检索过程

### 2.1 第一轮：设计前（2026-12-26）

围绕 7 个环节、用中英文关键词与定向站点/文件类型检索：

| 检索方向 | 代表性检索式 |
|---|---|
| 技能注册与路由 | `LLM skill routing registry agent skills router python`、`agent toolkit SKILL_ROUTING` |
| 证据/引用/引用校验 | `LLM citation verification evidence ledger`、`Anthropic Citations API`、`citeformer`、`evidence-ledger-mcp` |
| 评测与回归 | `LLM evaluation frameworks comparison promptfoo DeepEval Ragas Inspect AI` |
| 可观测性与 trace | `OpenTelemetry GenAI agent harness instrumentation`、`agent trace benchmark evaluation` |
| 个人自动化 harness | `personal automation harness LLM reproducible workflow paper` |
| spec 驱动开发 | `spec-driven development GitHub Spec Kit OpenSpec Kiro GSD` |
| 证据 + 运行清单 | `ai-safe2 Unified Evidence Run Manifest` |

结果按以下标准筛选：与上述 7 环之一直接相关；有可检索到的公开页面/文档/源码；能说清「它解决哪一环、与本项目什么关系」。
未核实到许可证的项目在表中明确标注，不做推测。

### 2.2 第二轮：发布前复查（命名冲突与同域新项目）

在仓库基本成型后，为确认没有同名/同域项目被第一轮遗漏，追加两组检索：

| 检索式 | 目的 |
|---|---|
| `"ai-task" CLI github evidence-first task framework templates skill routing manifest` | 命名冲突检查 |
| `open-source "evidence pack" "skill routing" task state machine reproducible run manifest framework github` | 同域新项目复查 |

这一轮发现了**同名不同物**的项目（见 §3.2）以及两个较新的相邻实现（`opencode-agent-skill`、`dsh-wiki-notes`），
已补进 §3.1。

## 3. 检索结果

### 3.1 相邻项目清单

> 「关系」列的含义：**借鉴** = 设计时参考了它的概念；**相邻** = 解决部分重叠问题，但定位/形态不同；
> **可替换** = 如果用户已有它，本项目对应环节可以不重复建设。

| # | 项目 | 类别 | 它解决什么 / 可借鉴点 | 与 ai-task 的关系 | 来源链接 |
|---|---|---|---|---|---|
| 1 | `openai-agents-skills` | Python 包 | 面向 agent 的技能注册与路由（SkillRegistry / LLMSkillRouter） | 相邻；本项目 ③ 的确定性、零依赖、带排除理由的轻量路由参考了「注册表 + 路由」这一思路 | [pypi.org/project/openai-agents-skills](https://pypi.org/project/openai-agents-skills/) |
| 2 | `agent-toolkit` — `SKILL_ROUTING.md` | 规范文档 | 用文档约定技能在什么条件下被路由/触发 | 相邻；本项目 `skills/*.yaml` 的 `when_to_use` / `when_not_to_use` 与之一致：技能路由首先是一份可审阅的声明 | [raw.githubusercontent.com/.../SKILL_ROUTING.md](http://raw.githubusercontent.com/ulises-jeremias/agent-toolkit/HEAD/docs/SKILL_ROUTING.md) |
| 3 | `opencode-agent-skill` | npm 包（Pi Agent 运行时） | 48 个技能的机器可读契约（意图、任务类、能力/工具、禁止动作、输出契约、验证要求）+ 路由器按任务意图与历史有效性排序、激活 1–3 个；证据门禁的验证 | 高度相邻，但绑定特定运行时（Node ≥ 22 / Pi Agent），面向代码工程任务；本项目是语言/运行时无关的本地协议层，并把「技能激活」接到显式状态机与离线复现上 | [npmjs.com/package/opencode-agent-skill](https://www.npmjs.com/package/opencode-agent-skill) |
| 4 | `ai-safe2` — Unified Evidence Run Manifest | Python 包 | 统一的「证据 + 运行清单」结构 | 相邻；本项目把 manifest 聚焦在一次任务运行的可复现字段（哈希、git commit、依赖锁、平台、模型标识）并与 `reproduce` 校验闭环 | [pypi.org/project/ai-safe2](https://pypi.org/project/ai-safe2/) |
| 5 | Syll — 个人自动化 harness（论文） | 论文 | 个人自动化 harness 的架构与经验 | 相邻；用于对照「个人、本地优先」定位，本项目不实现常驻 harness，只定义任务协议 | [arxiv.org/pdf/2606.07594.pdf](https://arxiv.org/pdf/2606.07594.pdf) |
| 6 | LLM 评测框架对比（promptfoo / DeepEval / Ragas / Inspect AI） | 评测框架 | 数据集驱动的评测、断言、回归 | **可替换**；本项目 ⑦ 只做「任务级」的完成率/技能命中/引用可追溯性闸门，重型评测应交给它们（见 §5） | [evalsml.com/.../llm-evaluation-frameworks-comparison](https://evalsml.com/posts/llm-evaluation-frameworks-comparison/) |
| 7 | OpenTelemetry GenAI agent harness instrumentation | 标准/博客 | 用 OTel 对 agent harness 做可观测性埋点 | **可替换/互补**；本项目用 `log.jsonl` + `manifest.json` 做最小离线审计，规模化可观测性交给 OTel | [opentelemetry.io/blog/2026/agent-harness-genai-instrumentation](https://opentelemetry.io/blog/2026/agent-harness-genai-instrumentation/) |
| 8 | AgentTraceBench | 基准/论文 | agent 轨迹评测 | 相邻；本项目 `eval/tasks.yaml` 是任务级回归集，不做轨迹级基准 | [zenodo.org/records/21194993/.../AgentTraceBench_MDPI_Software.pdf](https://zenodo.org/records/21194993/files/AgentTraceBench_MDPI_Software.pdf?download=1) |
| 9 | Anthropic Citations API | 模型 API 能力 | 模型输出自带可回溯引用 | **互补**；本项目不依赖任何模型供应商，引用约束在证据包与验收层强制（`citation_coverage`、`[src-xxx]`） | [docs.anthropic.com/.../citations](https://docs.anthropic.com/en/docs/build-with-claude/citations) |
| 10 | `citeformer` | Python 包 | 引用格式化/校验类工具 | **可替换**；证据包做引用回溯，格式/校验可复用现有工具 | [pypi.org/project/citeformer](https://pypi.org/project/citeformer/) |
| 11 | `evidence-ledger-mcp` | MCP 服务 | 以 MCP 形态提供「证据账本」 | **可替换/迁移路径**；本项目的 `evidence.json` 结构简单，未来可映射到证据账本类服务 | [pypi.org/project/evidence-ledger-mcp](https://pypi.org/project/evidence-ledger-mcp/) |
| 12 | `dsh-wiki-notes` | npm 包 | 本地 Markdown 知识库的只读网关：召回、证据包、答案核验、调用审计 | 相邻；它偏向「个人知识库检索/核验」，本项目偏向「任务级协议 + 状态机 + 复现 + 评测」，二者可在适配器层衔接 | [npmjs.com/search?...（检索结果页）](https://www.npmjs.com/search?page=47&q=%E3%80%90p26.pw%E3%80%91%E5%A5%A7%E9%81%8B%E6%9C%83%E5%BC%95%E6%B5%81.260324111618) |
| 13 | GitHub Spec Kit | 工具链 | spec-driven 开发：先写结构化 spec 再让 agent 执行 | 相邻（上游）；本项目模板里的「目标/步骤/验收」与 spec 思路同源，但 Spec Kit 面向代码开发流程，不涉及证据包、技能门禁、manifest 与离线复现 | [github.github.io/spec-kit/quickstart.html](https://github.github.io/spec-kit/quickstart.html) |
| 14 | OpenSpec | 规范/schema | spec-driven 的 schema 与文档约定 | 相邻（上游）；本项目没有另造一个通用 spec 语言，只在 YAML 模板里保留最小字段 | [openspec.dev/docs/schemas/spec-driven](https://openspec.dev/docs/schemas/spec-driven) |
| 15 | Spec-driven development（CloudSail 博客） | 博客 | spec 驱动开发的实践梳理 | 背景参考；未借鉴具体实现 | [cloudsail.com/blog/spec-driven-development](https://cloudsail.com/blog/spec-driven-development/) |

### 3.2 命名冲突检查

| 名称 | 是什么 | 结论 |
|---|---|---|
| `ai-task`（GitLab: `jamesoundb/ai_agents` 的 `skills/ai-task`） | 一个给 AI 编程工作流用的「workspace + problem 文件 + 时间戳 worklog + 每个仓库一个 git worktree」技能 | **同名不同物**：它解决工作区/工作日志，不涉及证据包、技能路由、manifest、复现、评测。不影响本地使用，但**发布到 PyPI 前必须查重并考虑更换发行名**（如 `ai-task-protocol`），CLI 名可保留 `ai-task` |
| `ai-task-manager`（GitLab） | 带验收标准与 agent 认领标记的任务看板 | 相邻领域（任务管理），不是同一问题；无冲突 |
| `@vinsonw2/asset-compound` | 把项目材料沉淀为可追溯、可验收资产（Node/TS） | 弱相关，未借鉴；记录以证明检索覆盖 |

> 命名检查给我们的实际教训：通用英文名 `ai-task` 并不唯一。本项目当前定位为本地优先、离线可复现的协议层，
> `README.md` 首行已写明全称「证据优先的个人 AI 任务框架（开源可复现版）」；**PyPI/项目改名待发布前决定**。

### 3.3 覆盖矩阵：7 个环节分别有没有现成物

| 环节 | 现成实现（举例） | 成熟度 | 本项目怎么做 | 是否重复造轮子 |
|---|---|---|---|---|
| ① 任务模板 | Spec Kit / OpenSpec / 各类 prompt 模板 | 高（但面向代码开发） | 3 个通用 YAML 模板 + 机器可验收的 `acceptance` 表达式 | 否：只保留最小子集，未造通用 spec 语言 |
| ② 证据包 | Anthropic Citations API、citeformer、evidence-ledger-mcp、dsh-wiki-notes | 中–高（单点） | `evidence.json`：来源、findings+citations、冲突、未解决、降级、统计；引用不足拒绝进入下一状态 | 部分：格式是自主设计的最小协议，未复用某一家 |
| ③ 技能路由 | openai-agents-skills、SKILL_ROUTING、opencode-agent-skill | 高（多在运行时内） | 零依赖确定性路由：`skills_allowed` → `when_not_to_use` → 前置条件 → 权限 → 预算 → 关键词/短语打分 → Top-K + 排除理由 | 是（轻量实现）；交换的是「可审计、可离线、无运行时绑定」 |
| ④ 激活与确认 | opencode-agent-skill 的最小激活集合 | 中 | 候选 ≠ 激活；`--confirm` 才写 `skills_used.yaml`；`risk: high` 永不自动激活，需 `--high-risk-confirm` + 手选 | 否：在 ③ 的路由结果上补门禁与确认记录 |
| ⑤ 状态机 | 多见于工作流/编排引擎 | 中（重） | 7 状态小状态机 + 每步先决条件 + 只追加 `log.jsonl` + `review.md` | 是（约 40 行状态表）；交换的是零依赖与可读性 |
| ⑥ manifest + 复现 | ai-safe2、OTel GenAI | 中（偏记录/观测，少「离线复现校验」） | `manifest.json` + `reproduce` 四项校验 + `reproduce_release.py` 干净副本复现 | 部分：manifest 字段是自主定义，但刻意保持扁平可读 |
| ⑦ 评测回归 | promptfoo / DeepEval / Ragas / Inspect AI、AgentTraceBench | 高（通用） | 24 条任务级回归集（3 模板 × 8）+ 4 项指标 + 阈值闸门 + 基线文件 | 否：只做本框架自己的任务级闸门，重型评测交给 §5 的框架 |

## 4. 结论：差异点与不重复造轮子的策略

**差异点（候选，未经穷尽证明）**：把 7 个环节以**一份可读的本地协议 + 零依赖参考实现**串成一条闭环，并且
「证据不足 → 必须 `blocked`」「高风险技能 → 必须人工确认」「改规则 → 用公开任务集做回归闸门」「换目录 → 仍可离线复现」
这四条约束同时成立。我们没有找到同类项目；但这只代表**本次检索范围内**的观察，不代表全网不存在。

**不重复造轮子的策略**：

1. 单点能力（评测引擎、引用格式化、trace、通用 spec、知识库检索、agent 运行时）**不重写**，在
   [`docs/adapters.md`](adapters.md)、[`docs/evaluations.md`](evaluations.md)、[`docs/non-goals.md`](non-goals.md) 里写明接缝与替代方案；
2. `skills/*.yaml` 的字段设计对齐业界技能定义习惯（`when_to_use` / 前置条件 / 权限 / 成本 / 风险 / 失败模式 / 正反例），
   便于从别的技能清单迁移（见 [`docs/migration.md`](migration.md)）；
3. 评测集与基线只覆盖本框架的协议约束（完成率、技能 Top-3 命中、引用可追溯率），不企图替代通用 LLM 评测平台；
4. 若用户已经使用 §3.1 中某个可替换项目，本项目优先作为其**前置/后置的协议层**（例如用 promptfoo 做模型级评测，用本项目做任务级闸门）。

## 5. 如果已有这些项目，可以怎么组合

| 你已有的东西 | 建议用法 |
|---|---|
| promptfoo / DeepEval / Ragas / Inspect AI | 把 `runs/*/output.md` 与 `evidence.json` 当作它们的数据集输入；本项目的 `eval` 只守协议级底线 |
| Anthropic Citations API 或其它带引用输出的模型 | 作为执行器的上游；本项目的 `citation_coverage` 与 `reproduce` 负责「模型说带引用」之后的独立核验 |
| OpenTelemetry GenAI 埋点 | 保留 `log.jsonl` 作为离线最小审计，把同样的事件映射到 OTel span，便于集中观测 |
| GitHub Spec Kit / OpenSpec | 用它们产出 spec，再把 spec 的关键字段落进 `templates/*.yaml` 的输入与验收 |
| evidence-ledger-mcp / dsh-wiki-notes | 作为检索适配器的上游（见 `docs/adapters.md` 的外部适配器契约），本项目负责把结果规格化为证据包并施加状态门禁 |
| opencode-agent-skill / Pi Agent | 如果已经在用，技能路由环节可直接复用；本项目只在其外部补任务协议、状态机、manifest 与评测闸门 |

## 6. 我们明确没有采用的方案及原因

| 方案 | 不采用的原因 |
|---|---|
| 直接依赖 PyYAML / jsonschema | 与「零第三方依赖、可离线、单文件可跑」目标冲突；改为 `miniyaml.py` 子集解析 + 自研 draft 2020-12 子集校验器，并在文档中写明不支持的 YAML 特性会抛错而非误解析 |
| 把技能路由做成向量检索 | 路由需要可解释（每条排除都要有理由）、可离线、可确定性复现；token/短语打分在这个规模（9 个技能）下足够且可审计 |
| 把证据存成 SQLite/外部数据库 | 单用户、本地优先，JSON 文件可直接 diff、可直接哈希进 manifest，也更适合 Git 提交样例运行 |
| 内置大模型调用 | 会让评测不可复现、引入密钥与网络依赖；内置执行器刻意做成确定性离线合成器，模型调用留给外部执行器 |

## 7. 检索的局限

- 通用网页搜索不是穷举：私有仓库、未公开文档、非中英文项目以及未建索引的内容可能漏检；
- 对多数相邻项目只阅读了检索摘要与公开说明页，**没有逐个跑通它们的源码**，因此表格里的「它解决什么」是摘要级判断；
- 许可证未逐项核实，表格未列许可证；若要把某个项目的代码片段引入本项目，必须先核实其许可证兼容性（本项目代码为 MIT）；
- 「没有发现同类项目」是弱结论：它只说明在本节的检索式与时间点下未出现，不代表不存在。

## 8. 维护约定（给未来的改动）

1. 新增模板 / 技能 / 适配器 / 协议字段 / 脚本前，先按 §2 的方式做一次检索（中英文各至少 2 条检索式），
   并在 PR 描述里写：检索式、Top 结果、为什么仍需新增、能否复用或包装现成物。
2. 若发现同类项目：在上表追加一行，并更新 §3.3 矩阵与 §4 差异点；若差异点不再成立，应在 `docs/non-goals.md` 里写明并考虑转向「组合/集成」。
3. 每次发布前复查 §3.2 命名冲突；若改名，按 `docs/migration.md` 记录 CLI 名称与导入路径的迁移方式。
4. 本文件是第 0 节硬门的一部分：`scripts/check.py` 会检查它存在；评审一个新增能力时，先看它有没有更新本文。