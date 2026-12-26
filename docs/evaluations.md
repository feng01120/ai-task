# Evaluations — 公开评测集、指标与回归闸门

`ai-task eval` 用一组固定的任务检查「改完模板/技能/路由/证据逻辑之后，协议约束还成立吗」。它不是通用 LLM 评测平台（那类需求请用 promptfoo / DeepEval / Ragas / Inspect AI，见 `docs/prior-art.md` §5），而是本框架自己的**任务级回归闸门**。

## 1. 评测集 `eval/tasks.yaml`

- 规模：**24 条**任务 —— `tech-survey` 8 条、`codebase-plan` 8 条、`troubleshoot` 8 条；
- 覆盖：3 个模板全部覆盖，9 个技能全部出现在至少一条任务的 `expected_skills` 中（由 `tests/test_reproduce_eval.py` 断言）；
- 数据：全部为**合成任务**，证据来自合成离线语料 `fixtures/corpus/`（48 篇、16 个主题，域名 `example.org`）；
- 许可证：`CC-BY-4.0`（文件头部声明，每条任务也带 `license` / `source` 字段）。

每条任务字段：

| 字段 | 说明 |
|---|---|
| `id` | `eval-tech-001` / `eval-code-001` / `eval-trouble-001` 形式，唯一 |
| `template` | 模板 id |
| `name` / `goal` | 展示名与目标（`goal` 会覆盖模板渲染的 goal，作为证据检索的 query） |
| `inputs` | 模板输入（`topic/context`、`repo/goal_detail`、`symptom/environment`） |
| `expected_skills[]` | 期望出现在 Top-3 候选里的技能（命中任意一个即 `skill_hit`） |
| `required_evidence[]` | 人工审阅依据：该任务应具备的证据特征 |
| `failure_modes[]` | 常见失败模式（也用于失败样本记录） |
| `license` / `source` | `CC-BY-4.0` / `synthetic` |

## 2. 指标定义

对每条任务，`evaluate.run_eval` 走完整离线链路：`instantiate → build_evidence → validate_evidence → skill.route(topk=3, offline=True, evidence_present=True) → compose_output_md → evaluate_acceptance`。

| 指标 | 定义 |
|---|---|
| `completed`（单任务） | 证据校验无错误 **且** `skill_hit` **且** 全部验收 PASS **且** findings ≥ 1 **且** 所有 findings 可追溯 |
| `completion_rate` | `completed` 任务数 / 总任务数 |
| `skill_top3_hit_rate` | `any(s in top3 for s in expected_skills)` 的任务数 / 总任务数 |
| `citation_traceability_rate` | 所有任务的「带有效引用（引用存在于 sources 且 source.url 非空）的 findings 数」/ findings 总数 |
| `rework_rate` | 单遍离线流水线的返工率，当前恒为 `0.0`（保留字段，用于未来多轮执行器） |
| `avg_latency_ms` | 所有任务端到端耗时（毫秒）/ 任务数（仅追踪，不作阈值） |
| `tokens` / `cost_usd` | 离线确定性执行器不调用模型，恒为 `0` / `0.0`（追踪字段） |

`eval` 生成评测用的路由权限为 `{read, local, network, write}`，目的是让所有技能都参与打分排序（排序评测），**不会**因此执行任何网络或写入动作；`allow_high_risk=False` 仍然生效。

## 3. 阈值、基线与闸门

默认阈值（`evaluate.DEFAULT_THRESHOLDS`，可在 `eval/baseline.json` 的 `thresholds` 里覆盖）：

| 阈值 | 默认值 |
|---|---|
| `completion_rate` | `0.95` |
| `skill_top3_hit_rate` | `0.80` |
| `citation_traceability_rate` | `0.90` |

- `gate_passed = all(metrics[k] >= thresholds[k])`；
- `eval` 命令在 `gate_passed` 为真时退出 0，否则退出 1 并打印失败任务（`id`、`errors`、`hit`、`top3`）；
- 每条未完成任务会写一份失败样本到 `eval/failures/<task_id>.json`（用于复盘：失败在证据、路由还是验收）；
- `--update-baseline` 会把当前**确定性指标**写入 `eval/baseline.json` 的 `last_report`（保留 `thresholds`；不写 `generated_at` / `avg_latency_ms`，跨机器重跑结果一致）。

当前基线（`eval/baseline.json` → `last_report`）：24/24 完成，`completion_rate=1.0`、`skill_top3_hit_rate=1.0`、`citation_traceability_rate=1.0`、`rework_rate=0.0`、`tokens=0`、`cost_usd=0.0`。

## 4. 报告产物

| 文件 | 是否入库 | 内容 |
|---|---|---|
| `eval/report.json` | 否（运行时生成，gitignore） | 完整报告：`generated_at`、`metrics`、`thresholds`、`gate_passed`、`gate`、`results[]`（每条含 `id/template/completed/skill_hit/expected_skills/top3/traceable_findings/total_findings/acceptance/errors/latency_ms`） |
| `eval/report.md` | 否（运行时生成，gitignore） | 人类可读摘要：指标表 + 每条任务结果表 |
| `eval/failures/<id>.json` | 否（运行时生成，gitignore） | 未通过任务的失败样本（含 `failure_modes` 与未通过的验收项） |
| `eval/baseline.json` | 是 | 阈值与最近一次基线（仅确定性指标） |

报告里的 `generated_at` 与 `avg_latency_ms` 每次运行都会变化，所以它们只存在于本地生成的报告里；运行 `python scripts/eval.py` 不会让工作区出现改动。

## 5. 标准流程

```bash
python scripts/eval.py                     # 写 eval/report.{json,md}（已 gitignore），按 baseline 阈值判定闸门
python scripts/eval.py --out /tmp/eval-out # 报告写到别处
python scripts/eval.py --update-baseline   # 确认指标变化符合预期后刷新基线（确定性指标，重跑无 diff）
```

`scripts/check.py` 会在临时目录里跑一次 `eval`（不覆盖仓库报告），`eval.gate` 必须通过；CI 同样执行。

## 6. 添加或修改评测任务

1. 往 `eval/tasks.yaml` 的 `tasks:` 追加一条（照现有格式；`id` 唯一）；
2. `inputs` 要能命中 `fixtures/corpus/` 里的相关文档（否则 findings 为空，任务必然失败）；
3. `expected_skills` 写 1–3 个该任务合理的技能；新技能必须被至少一条任务覆盖；
4. `python scripts/eval.py` 查看 `eval/report.md`；通过后 `python scripts/eval.py --update-baseline`；
5. 如果改动是「修复了某个失败模式」，把对应 `failure_modes` 保持不变，作为回归说明。

## 7. 已知局限（请诚实地引用）

- **离线执行器不是语言模型**：`completion_rate=1.0` 说明的是「任务能被模板实例化、证据包有带引用的 findings、验收表达式成立、技能 Top-3 里有期望技能」，**不**代表输出文本的写作质量；
- **Top-3 命中率是宽松指标**：`expected_skills` 命中任意一个即算命中，且每个模板的 Top-3 候选高度稳定（`comparison-matrix`、`local-corpus-search`、`fact-check` 等词面分高）；它衡量的是「期望技能有没有进入候选」，不是排序质量的完整刻画（排序质量可看 `report.json` 里每条任务的 `top3` 顺序）；
- **路由是词面匹配基线**（英文词 + 中文二元组 + 触发短语加分），不理解同义改写；同义改写的评测任务可能不命中；
- **语料是合成且很小**（48 篇 / 16 主题），任务与语料同源，存在「同分布」偏差；
- **tokens / cost 恒为 0**：接入真实模型执行器后，这两个指标才有意义，届时应把它们纳入阈值或在报告中区分执行器类型；
- 24 条任务样本量小，阈值的统计意义有限，它的定位是「回归护栏」而不是「能力排行榜」。