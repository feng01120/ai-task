---
name: ai-task
description: "证据优先的个人 AI 任务框架 ai-task（内置 v0.2.2 离线运行时）：把调研、方案对比、代码库改造、故障排查变成带引用的可验收、可复现流程。用户提到 ai-task、证据优先、证据包、带引用交付、reproduce、验收对照，或需要技术调研、方案对比、代码库改造计划、故障排查并留下可复现运行记录时使用；简单问答、闲聊、一次性小改不用。"
---

# ai-task：证据优先的任务流程

用内置 `ai-task` 运行时把一次任务跑成可审计的运行目录：任务实例 → 证据包 → 技能路由 → 输出 → 验收 → 离线复现。核心约束是**没有带 [src-xxx] 引用的证据就没有结论；证据不足就 block，不编造**。

## 运行时与命令入口

- 本文件所在目录记为 `$SKILL`；运行时在 `$SKILL/scripts/ai-task/`（纯 Python 标准库，无需安装依赖）。
- 统一用包装脚本调用，它在任意工作目录下都能找到运行时（设置 `AI_TASK_HOME`），命令行里的相对路径仍相对当前目录：

```bash
python "$SKILL/scripts/run_ai_task.py" --version      # 预期 ai-task 0.2.2
python "$SKILL/scripts/run_ai_task.py" template list
```

- 需要先了解模板/技能细节或遇到报错时，读 `$SKILL/references/workflow.md`。

## 何时使用

- 用户明确说「用 ai-task / 走证据优先流程 / 要可复现、可验收的交付」。
- 任务是 `tech-survey`（技术调研与方案对比）、`codebase-plan`（代码库改造计划）、`troubleshoot`（故障排查）。
- 需要把过程留痕：任务输入、来源哈希、未解决问题、技能选择、验收结果、manifest 哈希都能复查。

不要用它做：闲聊、简单事实问答、不需要留痕的一次性小改动。

## 标准流程

设 `CLI="python \"$SKILL/scripts/run_ai_task.py\""`，运行目录放在用户项目或指定交付目录下（例如 `runs/<slug>`，不要写进技能目录）。

1. **建任务**（状态 `draft`）
   - 先 `template show <id>` 看必填输入与验收项。
   - `start --template <id> --input-file <utf8.json> --out <run_dir>`，或 `--input '<json>'`。
2. **建证据包**（`draft → evidence_ready`）
   - 默认离线夹具语料：`evidence build <run_dir> --advance`。
   - 本地文件证据：`evidence build <run_dir> --advance --local-files <path> <path> ...`。路径相对**内置运行时根** `$SKILL/scripts/ai-task/`（不是当前目录），且必须留在该根内；它替代夹具语料，来源记为 `repo://<相对路径>`、`source_type=local_file`。要引用外部项目文件时，先把稳定版本复制到 `$SKILL/scripts/ai-task/_sources/<run>/` 再传 `_sources/<run>/...`。
   - 读完 `evidence.md` / `evidence.json`：必须有 findings；注意 `unresolved` 里的「相关性不足」「离线模式」「冲突未解决」以及 `degradation`。无 findings 时不要推进，改走 `run block <run_dir> --reason "..."` 并向用户要来源。
3. **技能路由并确认**（`evidence_ready → skills_selected`）
   - `skill route <run_dir> --verbose` 看 Top-K 与排除原因；
   - `skill route <run_dir> --confirm` 记录 `skills_used.yaml`。人工指定用 `--selected a,b --override-reason "..."`；高风险技能必须显式 `--high-risk-confirm`。
4. **写真实输出并登记**（`skills_selected → executing`）
   - **不要用 `run execute` 当最终交付**（它是内置占位级合成器，只用于 demo/测试）。
   - 由你（AI）基于证据包撰写 markdown 草稿，保存为独立文件（如 `<run_dir>/../draft-<slug>.md`），然后登记：
     `run write-output <run_dir> --file <draft.md> --actor <agent-name>`
   - 硬性要求：关键结论都带 `[src-xxx]` 引用，且每个 id 都存在于 `evidence.md` 的来源列表；至少一条引用；覆盖模板验收段落（见下表）；把 `unresolved` 与 `conflicts` 如实写进输出。
5. **验收收尾**（`executing → review → done`）
   - `run complete <run_dir>`。若被拒绝（引用无效或验收失败），修正草稿后再次 `run write-output`（此时仍为 `executing`，允许覆盖）再 `run complete`。
   - 成功会写 `manifest.json`（`output_mode=external`、`model.id=external-or-human`）和 `review.md`。
6. **离线复现**
   - `reproduce <run_dir>`。外部输出运行应 7/7 PASS：3 项 manifest 哈希、`evidence.normalized_equal`、`output.citations`、`output.acceptance`、`evidence.valid`（没有 `output.equal`）。
   - 若你用了本地文件证据且文件被改动，`reproduce` 会报 stale；不要把改动后的文件塞回已 done 的运行，新建一次运行重跑。
7. **交付**
   - 最终产物是 `<run_dir>/output.md`、`review.md`；把运行目录保留给用户，并在最终回复摘要结论、证据来源、未解决问题与复现结果。文件交付优先用 `present_files` 指向 `output.md`。

## 三个模板的验收硬门槛

| 模板 | 必填输入（默认值） | 输出必须包含 | 其他条件 |
|---|---|---|---|
| `tech-survey` | `topic`，`context`（默认「本地部署、单人使用优先」） | 正文出现 `对比矩阵` | 来源 ≥3，findings ≥1，未解决或冲突 ≥1 |
| `codebase-plan` | `repo`，`goal_detail` | 正文出现 `改造步骤` 与 `风险` | 来源 ≥2，findings ≥1，`steps_count` 来自模板固定 4 步 |
| `troubleshoot` | `symptom`，`environment`（默认 Linux/Docker） | 正文出现 `根因假设` 与 `验证方法` | 来源 ≥2，findings ≥1，未解决或冲突 ≥1 |

验收里的 `citation_coverage >= 1.0` 检查的是**证据包** findings 全部带引用，不是草稿文本；草稿文本由 `output.citations` 检查引用真实性。

## 常见报错与处理

| 报错/现象 | 含义与处理 |
|---|---|
| `evidence pack has no findings; missing evidence must block` | 语料没有相关内容。`run block <run_dir> --reason "..."`，向用户说明缺什么来源 |
| `unresolved` 出现「相关性不足：仅 N 条强相关来源…低相关候选补齐」 | 相关性门控已启用但强来源不足，低相关候选只是补齐。输出中必须明说，不要把弱候选当强证据 |
| `external output citations invalid: unknown citation(s): src-999` | 草稿引用了证据包里不存在的来源。改成真实 `src-xxx` 后重新 `run write-output`，再 `run complete` |
| `complete` 报验收不通过 | 读 `run.json` 的 `acceptance_results` / 命令输出，补上表里要求的段落后重走 write-output → complete |
| `write-output requires state skills_selected/executing` | 先 `run status <run_dir>` 看当前状态；未确认技能就先 `skill route --confirm` |
| `reproduce FAILED: evidence.normalized_equal` | 证据重建不一致：语料/配置/本地文件变了。确认是否有意改动；有意则新建运行，不要手改 `evidence.json` |
| 报 `Cannot locate an ai-task root` | 没有通过包装脚本调用；改用 `python "$SKILL/scripts/run_ai_task.py" ...` |

## 红线

- 不编造来源、引用或数据；不使用未出现在 `evidence.md` 来源表中的 `[src-xxx]`。
- 不手改 `run.json`、`evidence.json`、`manifest.json` 绕过校验；状态迁移只走 CLI。
- 不把 `run execute` 的内置合成输出当真实成果交付；真实输出一律走 `run write-output`。
- 证据不足、只有弱相关补齐或关键冲突未解决时，必须在输出和回复里显式说明。
- 不把个人隐私写进 `inputs` 或证据文件：它们会进入 `task.json`、`evidence.json`、`output.md` 与 manifest 哈希。