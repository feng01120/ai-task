# Quickstart — 从零到第一次 `done`

本教程用 10 分钟带你走完 `ai-task` 的完整闭环：建任务 → 建证据包 → 路由并确认技能 → 执行 → 验收 → 复现 → 评测。全部离线，无需安装任何依赖。

## 0. 准备

- Python ≥ 3.11（`python --version` 确认；Windows 用 `python`，macOS/Linux 可用 `python3`）
- 不需要 `pip install`；如果愿意：`pip install -e .` 后可直接用 `ai-task` 命令（后文仍以 `python scripts/ai-task.py` 写法为准）

先自检仓库（布局、schema 夹具、模板、技能、样例、评测闸门，约 1 秒）：

```bash
python scripts/check.py
```

看到 `check OK: 10 checks passed` 即可。

## 1. 跑一次 0.1 秒的演示

```bash
python scripts/ai-task.py demo --force
```

输出应类似：

```
demo run: .../runs/sample-tech-survey
state: done, selected skills: comparison-matrix, local-corpus-search, fact-check
reproduce: OK
```

它实际执行了完整链路：`start`（tech-survey 样例输入）→ `evidence build` → `skill route` + 确认 → `run execute` → `run complete` → `reproduce`。打开 `runs/sample-tech-survey/` 可以看到全部产物。

查看状态：

```bash
python scripts/ai-task.py run status runs/sample-tech-survey
```

## 2. 手工走一遍（用示例输入）

以 `examples/tech-survey` 为例（把输出目录换成你喜欢的任意路径）：

```bash
# ① 从模板建任务（状态：draft）
python scripts/ai-task.py start --template tech-survey \
  --input-file examples/tech-survey/inputs.json \
  --out /tmp/ai-task-demo

# ② 生成证据包并推进状态（draft -> evidence_ready）
python scripts/ai-task.py evidence build /tmp/ai-task-demo --advance

# ③ 看看路由到了哪些技能（不确认则不写 skills_used.yaml）
python scripts/ai-task.py skill route /tmp/ai-task-demo --verbose

# ④ 确认技能选择（evidence_ready -> skills_selected）
python scripts/ai-task.py skill route /tmp/ai-task-demo --confirm

# ⑤ 执行：离线确定性执行器合成 output.md（skills_selected -> executing）
python scripts/ai-task.py run execute /tmp/ai-task-demo

# ⑥ 验收并收尾（executing -> review -> done，写 manifest.json 与 review.md）
python scripts/ai-task.py run complete /tmp/ai-task-demo

# ⑦ 离线复现这套运行
python scripts/ai-task.py reproduce /tmp/ai-task-demo
```

每一步你都可以打开对应文件看看：

- `task.json`：任务被展开成什么样（目标、步骤、证据要求、验收标准）
- `evidence.json`：来源与带引用的 findings、冲突、未解决问题、降级说明
- `skills_used.yaml`：Top-3 候选、命中理由、被排除的技能及原因、`confirmed: true`
- `output.md`：结论 + 模板专属段落 + 验收对照表
- `manifest.json`：所有哈希与元数据

## 3. 换一个模板试试

```bash
# 代码库改造计划
python scripts/ai-task.py start --template codebase-plan \
  --input-file examples/codebase-plan/inputs.json \
  --out /tmp/ai-task-plan
python scripts/ai-task.py evidence build /tmp/ai-task-plan --advance
python scripts/ai-task.py skill route /tmp/ai-task-plan --confirm
python scripts/ai-task.py run execute /tmp/ai-task-plan
python scripts/ai-task.py run complete /tmp/ai-task-plan

# 故障排查
python scripts/ai-task.py start --template troubleshoot \
  --input-file examples/troubleshoot/inputs.json \
  --out /tmp/ai-task-trouble
python scripts/ai-task.py evidence build /tmp/ai-task-trouble --advance
python scripts/ai-task.py skill route /tmp/ai-task-trouble --confirm
python scripts/ai-task.py run execute /tmp/ai-task-trouble
python scripts/ai-task.py run complete /tmp/ai-task-trouble
```

也可以直接内联 JSON 传输入：

```bash
python scripts/ai-task.py start --template troubleshoot \
  --input '{"symptom": "Docker 退出码 137", "environment": "Linux 8GB"}' \
  --out /tmp/ai-task-trouble2
```

## 4. 用本地文件证据与 AI 写的输出

默认离线检索的是 `fixtures/corpus` 夹具；对自己的仓库做任务时用 `--local-files`（路径必须在仓库根内，指定后不混入夹具语料）：

```bash
python scripts/ai-task.py start --template codebase-plan \
  --input '{"repo": "ai-task 证据与复现模块", "goal_detail": "梳理 evidence.py 与 reproduce.py 的职责边界"}' \
  --out /tmp/ai-task-local
python scripts/ai-task.py evidence build /tmp/ai-task-local --advance \
  --local-files README.md src/ai_task/evidence.py src/ai_task/reproduce.py docs/adapters.md
python scripts/ai-task.py skill route /tmp/ai-task-local --confirm

# 输出由 AI/人工撰写时，不用 `run execute`，改用 write-output 记录（mode=external）
python scripts/ai-task.py run write-output /tmp/ai-task-local --file my-output.md --actor external-ai
python scripts/ai-task.py run complete /tmp/ai-task-local
python scripts/ai-task.py reproduce /tmp/ai-task-local
```

外部输出进入 `complete` 前会校验 `[src-xxx]` 引用：至少一条，且全部能对应存档证据包的来源；`reproduce` 不再重写输出原文，而是校验哈希、证据可重建、`output.citations` 与 `output.acceptance`。

## 5. 体验「证据优先」的拦截

想亲眼看到门禁生效，可以做两个小实验：

**实验 A：证据不足不能前进。** 用一个语料里完全不存在的话题：

```bash
python scripts/ai-task.py start --template tech-survey \
  --input '{"topic": "zzzz qqqq xyzzy plugh", "context": "none"}' \
  --out /tmp/ai-task-empty
python scripts/ai-task.py evidence build /tmp/ai-task-empty
# findings=0；此时推进会被拒绝：
python scripts/ai-task.py run advance /tmp/ai-task-empty --to evidence_ready
# 预期：error: evidence pack has no findings; missing evidence must block, ...（退出码 2）
python scripts/ai-task.py run block /tmp/ai-task-empty --reason "语料无相关资料，需补充来源"
```

**实验 B：跳步会被拒绝。**

```bash
python scripts/ai-task.py start --template tech-survey --out /tmp/ai-task-skip
python scripts/ai-task.py run advance /tmp/ai-task-skip --to done
# 预期：error: illegal state transition draft -> done; ...
```

**实验 C：高风险技能不会自动激活。** `repo-patch-write` 的 `risk` 是 `high`。即使它进入了候选，也需要
`skill route ... --confirm --selected repo-patch-write --high-risk-confirm` 才会被选中；否则会被门禁挡掉。

## 6. 跑评测与自检

```bash
python scripts/eval.py                      # 24 条评测任务 + 阈值闸门（报告为本地生成物，已 gitignore）
python scripts/check.py                     # 仓库全量自检
python -m unittest discover -s tests -t .   # 86 条单元测试
python scripts/reproduce_release.py         # 干净副本复现样例运行
```

## 7. 下一步

- 想加自己的任务类型 → [`docs/templates.md`](templates.md)
- 想加技能或调路由规则 → [`docs/skills.md`](skills.md)
- 想接外部检索 → [`docs/adapters.md`](adapters.md)
- 想理解每个文件/字段 → [`docs/protocol.md`](protocol.md)
- 想改动评测集/基线 → [`docs/evaluations.md`](evaluations.md)
- 常见问题 → [`docs/faq.md`](faq.md)