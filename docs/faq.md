# FAQ — 常见问题

## 基础

**Q1. 需要联网吗？需要 API key 吗？**
不需要。默认全离线：证据来自 `fixtures/corpus/` 的本地语料，执行器是确定性合成器；不需要任何密钥。外部 HTTP 检索必须显式配置并 `evidence build --online` 才会启用。

**Q2. 它调用哪个大模型？**
不调用任何模型。内置执行器标识为 `offline-deterministic`（见 `manifest.model`）。`ai-task` 约束的是任务**过程**（证据、技能门禁、状态、验收、复现），模型执行器可以由你在 `skills_selected → executing` 之间外接。

**Q3. 为什么评测里的 tokens 和 cost 是 0？**
因为离线执行器不调用模型。字段保留是为了外接模型执行器后能直接进入 manifest 与报告。

**Q4. 它和 promptfoo / DeepEval / Ragas / Inspect AI 有什么区别？**
它们是通用 LLM 评测平台（数据集、判定、指标、看板）；`ai-task eval` 只是本框架自己的任务级回归闸门（24 条任务、完成率/技能命中/引用可追溯率）。两者是互补关系，见 `docs/prior-art.md` §3.1 与 §5。

**Q5. 它和 GitHub Spec Kit / OpenSpec 有什么区别？**
Spec Kit/OpenSpec 解决「先把 spec 写清楚」；`ai-task` 在此之上要求证据包、技能激活门禁、状态机、运行 manifest、离线复现与评测回归，且零依赖、面向任意个人任务（不止代码开发）。

## 使用

**Q6. 为什么 `run advance --to done` 报 `illegal state transition`？**
状态机不允许跳步：`draft → evidence_ready → skills_selected → executing → review → done`。用 `run complete` 让系统按验收结果自动走 `executing → review → done`；或逐步 `run advance`（每步都有先决条件）。

**Q7. 为什么 `evidence build` 之后 findings 是 0？**
你的输入（`topic`/`repo`/`symptom` 等）在离线语料里没有相关文档。这是**预期行为**：`evidence_ready` 会拒绝推进，正确操作是 `run block --reason "..."` 并补充来源。检查输入的关键词是否具体（例如把 `对比` 写成 `Milvus 与 Qdrant 本地部署`）。

**Q8. 为什么证据里偶尔有看起来不太相关的来源？**
证据检索先做「输入 token（去掉套话后）命中」门控再按分数排序，但仍是词面匹配（中文按二元组切分），会有边界情况。可以把 `evidence.json` 里的相关问题反馈为 issue，或在 `evidence.GENERIC_INPUT_TOKENS` 中补充你认为的套话；改动后要重跑 `eval` 与 `demo --force`，并刷新基线。

**Q9. `skill route --confirm` 之后还能改吗？**
可以，在 `evidence_ready` / `skills_selected` 状态下重新执行 `skill route <run_dir> --confirm --selected ... --override-reason "..."` 会覆盖 `skills_used.yaml`（`override: true` 记录人工覆盖）。已进入 `executing` 之后请通过 `review → executing` 返工（`rework_count` 会 +1）。

**Q10. 高风险技能 `repo-patch-write` 怎样才能被选中？**
两步都要：`skill route <run_dir> --online`（或库调用时显式授予 `write` 权限）让它进入候选，然后 `skill route <run_dir> --confirm --selected repo-patch-write --high-risk-confirm`。任何时候它都不会被自动选中。

**Q11. 可以只用其中一部分吗？**
可以。比如只用 `schema validate` 校验自己的 `task.json`/`evidence.json`；只用 `miniyaml` 解析配置；只用 `skill.route` 做技能排序；只用 `reproduce` 校验自己的运行目录。各模块是独立函数，按需 import（`sys.path.insert(0, "src")`）。

**Q12. 为什么不用 PyYAML / jsonschema？**
为了「零第三方依赖、可离线、单目录可跑」。代价是只支持 YAML 子集与 JSON Schema draft 2020-12 的常用子集（`type/required/properties/additionalProperties/items/enum/const/pattern/min/max/uniqueItems/format/$ref/allOf/anyOf/oneOf`）。不支持的 YAML 特性（锚点、标签、多文档）会抛 `YamlError`，不会误解析。详见 `docs/compatibility.md` §6。

**Q13. 中文为什么按二元组切分？不做语义检索吗？**
二元组无需词典、确定性好、对中英混排够用；语义检索（向量）需要模型与索引，与离线/零依赖/可复现的目标冲突。作为对比基线，本文档 `docs/evaluations.md` §7 诚实列出了词面路由的局限。未来若要加，必须保持确定性与 eval 可回归。

**Q14. 为什么 `reproduce` 有时报 `output.equal` 失败，但哈希都对？**
见 `docs/reproducibility.md` §5：内置执行器输出与重建逻辑不一致（改了 `compose_output_md`/模板），或内置 `output.md` 被手工改写，会出现「哈希是旧的/内容与重建不同」。前者请 `demo --force` 重新生成样例运行；如果输出本来就是 AI/人工写的，改用 `run write-output <run_dir> --file <md>` 记录（`output_mode=external`），此时 `reproduce` 检查 `output.citations` 与 `output.acceptance`，不再要求能重新合成原文。

**Q15. 能把 `runs/` 提交到 Git 吗？**
可以，样例运行 `runs/sample-tech-survey` 就是提交的（纯文本）。个人隐私/敏感数据不要放进 `inputs` 或语料——它们会被写入 `task.json`、`evidence.json`、`output.md` 与 manifest 哈希。

## 维护与发布

**Q16. 为什么项目叫 `ai-task`？不会有重名吗？**
确实有同名不同物的项目（见 `docs/prior-art.md` §3.2）。本地使用无影响；发布到 PyPI 前需要查重，必要时改 `pyproject.toml` 的发行名（命令名与包名可保留），迁移预案见 `docs/migration.md` §5。

**Q17. 怎么报告 bug 或提需求？**
用 `.github/ISSUE_TEMPLATE/` 的模板；功能类 issue/PR 请附 prior-art 检索记录（第 0 节硬门）。安全问题按 `SECURITY.md` 私下披露。

**Q18. 我不知道该改模板还是加技能？**
模板决定「任务长什么样、要什么证据、怎样算完成」；技能决定「用哪种能力去做、代价/风险/权限/前置条件是什么」。如果只是换输入、换验收标准 → 改模板；如果是全新的处理能力 → 加技能。