# Reproducibility — manifest、离线复现与发布级复现

`ai-task` 把「一次运行能不能被别人/未来的自己复现」拆成可检查的具体项：**哈希锁定 + 离线重建 + 逐项比对 + 干净副本验证**。本文件说明保证什么、不保证什么、以及怎么排查复现失败。

## 1. manifest.json

在运行进入 `done` 时由 `run.write_manifest` 写入（并在每次迁入 `done` 时重写）。字段：

| 字段 | 含义 |
|---|---|
| `schema_version` | manifest 自身遵循的 schema 版本（`1.0.0`） |
| `run_id` / `task_id` | 运行与任务标识 |
| `framework` | `{name: "ai-task", version: "<包版本>"}`（由 `src/ai_task/version.py` 决定） |
| `git_commit` | `git -C <root> rev-parse HEAD` 的输出；非 git 目录或失败时为 `"unknown"` |
| `schemas` | 四类文档 schema 版本的快照（当前均为 `1.0.0`） |
| `platform` | `os`（`platform.system()`）、`release`、`python`（如 `3.13.16`）——只做记录，不参与判定 |
| `dependency_lock` | `file: "requirements.lock"`、`sha256`（文件存在时的哈希，否则 `null`）、`note`（纯标准库说明） |
| `output_mode` | `builtin`（内置确定性执行器）或 `external`（AI/人工写入的 `output.md`） |
| `model` | 内置输出：`id: "offline-deterministic"`、`params: {temperature: 0, offline: true}`、`seed: 0`；外部输出：`id: "external-or-human"`、`params: {offline: false}`、`seed: null` |
| `hashes.template` | `templates/<template_id>.yaml` 的 sha256 |
| `hashes.skill_index` | `skills/index.yaml` 的 sha256 |
| `hashes.skills_used` | 本次运行 `skills_used.yaml` 的 sha256 |
| `hashes.retrieval_config` | `config/default.yaml` 与 `config/rewrites.yaml` 文件哈希的联合哈希（前 16 位 hex） |
| `hashes.evidence_config` | 证据包里的 `config_hash`（如 `sha256:...`） |
| `hashes.input` | `task.json` 的 sha256 |
| `hashes.evidence` | `evidence.json` 的 sha256 |
| `hashes.output` | `output.md` 的 sha256 |
| `execution_time_utc` | 写入时刻（UTC） |
| `metrics` | `duration_ms`、`tokens`、`cost_usd`、`retrieval_calls`、`skill_candidates`、`rework_count` |

## 2. `reproduce` 的检查项

`python scripts/reproduce.py <run_id|run_dir>`（等价 `python scripts/ai-task.py reproduce ...`）输出每项 PASS/FAIL：

| # | 检查名 | 内容 |
|---|---|---|
| 1 | `manifest_hash.input` | `sha256(run_dir/task.json)` 与 `manifest.hashes.input` 一致 |
| 2 | `manifest_hash.evidence` | `sha256(run_dir/evidence.json)` 与 `manifest.hashes.evidence` 一致 |
| 3 | `manifest_hash.output` | `sha256(run_dir/output.md)` 与 `manifest.hashes.output` 一致 |
| 4 | `evidence.normalized_equal` | 以离线模式重建证据包（每次都从语料/`retrieval.local_files` 重建，没有缓存），去掉时间类易变字段后与存档 `evidence.json` 规范 JSON 完全一致 |
| 5a | `output.equal`（内置输出） | 用任务 + 重建证据包重新合成输出，与存档 `output.md` **去掉末尾 `## 验收对照` 段落之后**逐字符一致（验收表是 `done` 时追加的） |
| 5b | `output.citations`（外部输出） | AI/人工用 `run write-output --file ...` 写入的 `output.md` 无法离线重新生成，改为检查其中每个 `[src-xxx]` 都存在于存档证据包的来源中，且至少有一条引用 |
| 5c | `output.acceptance`（外部输出） | 用任务验收表达式重新评估存档 `output.md`，仍全部 PASS |
| 6 | `evidence.valid` | 存档证据包仍通过 `validate_evidence`（schema + 引用完整性 + coverage 一致性） |

因此内置输出运行是 6 项检查，外部输出运行是 7 项检查（无 `output.equal`，增加 `output.citations` 与 `output.acceptance`）。
易变字段清单见 `util.VOLATILE_TIME_KEYS`（`generated_at`、`retrieved_at`、`created_at`、`updated_at`、`timestamp`、`at`、`duration_ms`、`execution_time_utc` 等）。
任何一项 FAIL 都会打印 `diff:` 并以退出码 1 结束；全部 PASS 打印 `reproduce OK: <run_id>`。

## 3. 发布级复现：`scripts/reproduce_release.py`

`reproduce` 用的是当前工作目录里的仓库文件。为了证明「换一个干净目录也能复现」，`reproduce_release.py`：

1. 把发布所需部分（`src/`、`schemas/`、`templates/`、`skills/`、`config/`、`fixtures/`、`runs/`、`scripts/`、`requirements.lock`）复制到一个临时目录（不含 `.git`、缓存、临时文件）；
2. 在**这个干净副本里**对 `runs/` 下每个运行目录执行 `reproduce_run`；
3. 报告 `PASS <run>: N/N checks`（内置输出 6 项，外部输出 7 项）或失败详情，全部通过退出 0。

选项：`--run <name>` 只验一个；`--json` 输出机器可读结果；`--keep` 保留临时副本路径便于检查。

## 4. 重新生成样例运行

当你改了证据生成、模板、技能、路由或输出合成逻辑后，已提交的样例运行会复现失败——这是**设计如此**（它是回归信号）。确认改动符合预期后：

```bash
python scripts/ai-task.py demo --force     # 重新生成 runs/sample-tech-survey（含 manifest.json）
python scripts/reproduce.py sample-tech-survey
python -m unittest discover -s tests -t .  # test_sample_run_reproduces_offline 等
```

`demo` 会先 `rmtree` 目标目录（仅当 `--force`），然后按 `start → evidence → route+confirm → execute → complete` 重跑一遍，最后执行 `reproduce`。

## 5. 可复现保证的范围

**保证（同一输入、同一仓库代码、同一 Python 主版本内逐字节一致）**：

- `task_id`、`evidence_id`（由内容哈希得出，不掺时间）；
- `evidence.json`（除 `generated_at` / `retrieved_at` 两个时间字段）；
- `output.md` 的正文部分（验收对照表之前的全部内容）；
- `skills_used.yaml` 的候选与选择结果（`generated_at` 除外）；
- 离线模式的检索结果（排序键完整确定：`(-score, url, title)` / `(-score, doc_id)`）。

**不保证 / 有意为之的差异**：

- 时间字段（`generated_at`、`retrieved_at`、`created_at`、`updated_at`、`execution_time_utc`）与耗时（`duration_ms`）；
- `manifest.platform`（OS/Python 小版本）、`manifest.git_commit`（提交变化）、`manifest.framework.version`；
- `eval/report.{json,md}` 为本地生成物（不入库），其中 `avg_latency_ms` 与单任务 `latency_ms` 随机器负载变化；`eval/baseline.json` 只记录确定性指标；
- 在线模式（`--online`）：外部来源的内容、排序、可用性都不由本项目控制；离线 `reproduce` 只重建本地部分，若存档包含 `external_http` 来源，第 4 项通常会失败——这是提醒你「在线结果不可离线复现」；
- 外部（AI/人工）写入的 `output.md`：用 `python scripts/ai-task.py run write-output <run_dir> --file <md>` 记录后，`run.json` 的 `output_mode=external`、manifest 的 `model.id=external-or-human`。此时 `reproduce` 不再比较 `output.equal`，而是校验存档哈希、证据可重建、输出内引用可追溯（`output.citations`）与验收仍通过（`output.acceptance`）；模型原文本身不会被离线重写；
- 本地文件证据（`--local-files`）：`evidence.retrieval.local_files` 随证据包入库，`reproduce` 用同一组路径重建；仓库文件内容变化会被检测为 `evidence.normalized_equal` 失败。注意本地文件必须是发布副本中存在的路径（`reproduce_release.py` 只复制发布所需目录，运行目录之外的仓库文件不会被复制）。

## 6. 常见复现失败与处理

| 现象 | 可能原因 | 处理 |
|---|---|---|
| `manifest_hash.*` 失败 | 运行目录里的文件在 `done` 之后被编辑过 | 若是有意修改（如人工润色 `output.md`），请重新走完流程生成新的 manifest；否则 `git checkout` 还原 |
| `evidence.normalized_equal` 失败 | 改了 `evidence.py` / `config/*.yaml` / `fixtures/corpus/` / 模板 / 技能（影响任务文本） | 确认改动符合预期后重新 `demo --force`（或重跑对应运行），并提交新的样例运行 |
| `output.equal` 失败（但哈希通过） | `run.compose_output_md` 或模板 `acceptance` 变了，或内置 `output.md` 被部分改写 | 同上；若你要用 AI/人工写输出，改用 `run write-output --file ...` 走外部输出模式（见 §5） |
| `output.citations` 失败（外部输出） | 输出缺 `[src-xxx]` 引用，或引用了证据包里不存在的来源 | 在 `output.md` 中为关键结论补上证据包来源引用后重新 `run complete`；引用造假在 `complete` 阶段也会被拒绝 |
| `output.acceptance` 失败（外部输出） | `output.md` 缺少模板要求的段落/条件（如对比矩阵、改造步骤、风险） | 补齐输出后重新 `run complete` |
| `evidence.valid` 失败 | 存档证据包被编辑成不符合 schema 或 coverage 不一致 | 还原文件；若是 schema 升级，按 `docs/migration.md` 走版本流程 |
| `git_commit` 是 `unknown` | 仓库尚未 `git init`，或环境里没有 `git` | 在仓库根 `git init && git add . && git commit`（manifest 只记录，不参与判定） |
| `dependency_lock.sha256` 是 `null` | 缺少 `requirements.lock` | 恢复该文件（纯标准库锁文件，内容见仓库根） |