# Non-goals — 明确不做什么

写下「不做什么」和写下「做什么」同样重要。以下内容**故意**不属于 `ai-task` 的范围；如果你需要它们，请使用 `docs/prior-art.md` 里列出的相邻项目，或把它们作为外部执行器/适配器接进来。

## 1. 不内置任何大模型调用

- `ai-task` 不调用 OpenAI / Anthropic / 任何模型 API，不存密钥，不管理 token 预算的计费；
- 内置执行器是**确定性离线合成器**（`run.compose_output_md`），把任务 + 证据包组合成 `output.md`，用于把协议跑通、把评测做成可回归基线；
- 想接模型执行器：在 `skills_selected → executing` 这一步用自己的脚本生成 `output.md`（保持内联 `[src-xxx]` 引用与模板要求的段落），然后继续 `run complete`。评测里的 `tokens` / `cost_usd` 字段就是为这种外部执行器预留的。

## 2. 不是 agent 运行时 / 任务调度器

- 不负责工具调用循环、上下文压缩、长期记忆、多 agent 编排、定时调度、重试与并发；
- `state.py` 只有 7 个状态和 1 个返工回边，刻意保持小、可读、可手改。

## 3. 不是搜索引擎 / 爬虫

- 离线模式只查 `fixtures/corpus/` 的 48 篇合成语料；在线模式只是一个可选的 HTTP JSON 端点适配器（`docs/adapters.md`），不做抓取、解析 HTML、遵守 robots、去重网页镜像等工作；
- 不内置向量化/语义检索；当前是词面匹配基线（英文词 + 中文二元组），以保证离线、可解释、可复现。

## 4. 不是通用 LLM / agent 评测平台

- `eval` 只有 24 条任务级回归任务与 4 项协议级指标，目的是**改规则之后不退化**；
- 不做模型排行榜、LLM-as-judge、RAG 指标（faithfulness/answer relevancy）、对话多轮评测、红队测试；这些请用 promptfoo / DeepEval / Ragas / Inspect AI 等（`docs/prior-art.md` §3.1）。

## 5. 不做多用户、服务端与权限系统

- 本地优先、单用户；不提供 HTTP 服务、账号体系、鉴权、协作、审批流；
- 文件系统权限就是你的权限；「高风险技能确认」是协议层的防呆，不是系统级安全边界。

## 6. 不做不可信模板/技能的沙箱

- `acceptance[].check` 表达式用 `eval` 求值（空 builtins + 少量内建），其安全性前提是**模板来自你信任的仓库**（见 `SECURITY.md`）；
- 不要直接运行来源不明的模板/技能 YAML。

## 7. 不做图形界面

- 交付形态是 CLI + 文件（JSON/YAML/Markdown/JSONL），方便脚本化、diff、提交到 Git；
- 没有 Web UI、桌面应用、可视化面板；`evidence.md`、`task.md`、`output.md` 是人类可读视图。

## 8. 不自动改写你的仓库

- `repo-patch-write` 只是一个 `risk: high` 的**技能声明**，用于演示「高风险技能永不自动激活」的门禁；
- 真正修改代码由外部执行器完成，并需要人工显式确认（`--high-risk-confirm` + `--selected`）。

## 9. 不提供数据迁移/同步服务

- `runs/` 目录自己管理（建议 Git 提交样例、`.gitignore` 忽略缓存）；不做云同步、多机合并、加密存储；
- 演变过程中的破坏性 schema 变更按 `docs/migration.md` 走版本流程，不保证向前兼容。

## 10. 什么时候**不要**用本项目

- 你只想要一个通用评测平台 → 用 promptfoo / DeepEval / Ragas / Inspect AI；
- 你只需要把 spec 写清楚 → 用 GitHub Spec Kit / OpenSpec；
- 你已经在用带技能路由与证据门禁的完整 agent 运行时（如 `opencode-agent-skill` / Pi Agent）→ 直接用它，或只把 `ai-task` 当作外层的任务协议、状态机与回归闸门；
- 你需要多人协作的任务看板 → 用普通项目管理工具；
- 你希望工具「自动回答」而不是「约束过程」→ 本项目不替你回答，它只保证回答有依据、可追溯、可复现。