# Governance — 维护、决策、发布与弃用

`ai-task` 是一个小型、单维护者主导的开源项目。本文件把「事情怎么定、版本怎么发、功能怎么退」写清楚，避免贡献者和使用者在流程上猜。

## 1. 角色

| 角色 | 职责 |
|---|---|
| 维护者（maintainer） | 合并 PR、发布版本、维护 `docs/prior-art.md`、执行发布清单、处理安全披露 |
| 贡献者（contributor） | 提 issue / PR、按模板填写 prior-art 检索记录、补测试与文档 |
| 使用者（user） | 提 bug、写模板/技能、反馈评测集问题 |

当前只有一位维护者（仓库所有者）。新的维护者由现任维护者在持续贡献者中邀请产生。

## 2. 决策规则

1. **第 0 节硬门**：任何新模板、技能、适配器、协议字段或脚本，PR 必须包含 prior-art 检索记录（检索式 + Top 结果 + 为什么仍需新增/不能复用现成物），并同步更新 `docs/prior-art.md` 的相邻项目表与覆盖矩阵。缺少这一项的 PR 不进入评审。
2. **先讨论后实现（大改动）**：涉及 schema 破坏性变更、路由算法、评测指标、状态机的 PR，先开 issue 说明动机与影响，维护者确认方向后再实现。
3. **小改动直接 PR**：文档修正、错别字、测试补充、新的评测任务（不改阈值）可直接提 PR。
4. **合并条件**：CI 全绿（`bootstrap --run-check`、`unittest`、`eval`、`check.py`、`reproduce_release.py`）；至少 1 位维护者批准；无未解决的 blocking 评审意见。
5. **懒共识**：非争议 PR 在 7 天内无反对即视为通过（由维护者合并）；有争议则以维护者裁决为准，并在 PR 中记录理由。
6. **不得悄悄改基线**：`eval/baseline.json` 的阈值变更或 `--update-baseline` 的提交必须在 PR 描述里贴出 before/after 指标；不得为了「让闸门通过」而降低阈值（降阈值需要 issue 讨论并记录在 CHANGELOG）。

## 3. 版本发布

采用语义化版本 `MAJOR.MINOR.PATCH`（见 `docs/compatibility.md` §3）。发布清单：

1. 确认 `CHANGELOG.md` 的 `## [Unreleased]` 已写清 Added / Changed / Fixed / Breaking / Known limitations；
2. 更新 `src/ai_task/version.py` 的 `__version__` 与 `pyproject.toml`、`CITATION.cff` 的 `version`、`date-released`；
3. 若是 schema 破坏性变更：确认 `docs/migration.md` 新章节、`fixtures/schema/` 正反例、`schemas/index.yaml`、`config/schema-versions.yaml` 均已更新；
4. 重新生成样例运行与基线：`python scripts/ai-task.py demo --force` → `python scripts/eval.py --update-baseline`；
5. 跑完整质量闸：`python scripts/bootstrap.py --run-check`、`python -m unittest discover -s tests -t .`、`python scripts/eval.py`、`python scripts/reproduce.py sample-tech-survey`、`python scripts/reproduce_release.py`；
6. `git tag -a vX.Y.Z -m "ai-task X.Y.Z"` 并推送；在托管平台创建 Release，正文取 CHANGELOG 对应段落；
7. 发布后复查 `docs/prior-art.md` §3.2 的命名冲突（尤其是发布到 PyPI 前）。

## 4. 弃用政策

- 公开的 CLI 子命令、参数、磁盘协议文件、schema 字段在弃用前必须至少保留一个 minor 版本；
- 弃用须在 `CHANGELOG.md` 的 `### Deprecated` 中注明替代方案与移除时间，并在代码里保留可运行的兼容路径（或显式报错说明迁移方式）；
- 移除只允许发生在 major 版本，并在 `docs/migration.md` 给出迁移步骤。

## 5. 安全披露

见 [`SECURITY.md`](../SECURITY.md)。摘要：不要开公开 issue；通过托管平台的安全通告私下报告；7 天内确认、30 天内给出处置结论。

## 6. 行为准则

参与者需遵守 [`CODE_OF_CONDUCT.md`](../CODE_OF_CONDUCT.md)。违规可通过 `SECURITY.md` 里列出的联系渠道私下向维护者报告。

## 7. 评测集与语料的治理

- `eval/tasks.yaml` 与 `fixtures/corpus/` 的改动会直接影响指标可比性：新增任务可以，删除/改判已有任务需在 PR 中说明原因并刷新基线；
- 语料必须为合成数据或明确可再分发许可的数据，**不得**加入未授权的版权内容；
- 评测集许可证为 CC-BY-4.0，代码与文档为 MIT，二者边界不要混用。

## 8. 争议与分歧升级

对技术判断有分歧时，按以下顺序升级：issue 讨论 → 在 PR 中给出可复现的实验/数据（例如两种路由权重的 `eval/report.md` 对比）→ 维护者裁决并记录。裁决依据优先级：协议约束（证据优先、离线可复现）> 评测数据 > 直觉偏好。