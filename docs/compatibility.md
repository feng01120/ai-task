# Compatibility — 运行时、平台与版本兼容策略

## 1. Python 版本

| 项 | 值 |
|---|---|
| 最低版本 | **Python 3.11** |
| 开发/基线环境 | Python 3.13.16（写入 `requirements.lock`） |
| CI 矩阵 | 3.11、3.12、3.13（见 `.github/workflows/ci.yml`） |
| 第三方运行时依赖 | **无**（纯标准库） |
| 测试依赖 | 无（`unittest`） |

为什么要求 3.11+：源码使用了 `X | Y` 联合类型语法与 `from __future__ import annotations`、`str.removesuffix` 等 3.9+ 特性以及 3.11 起稳定的标准库行为；3.11 之前的版本未做测试，不承诺可用。

## 2. 操作系统与编码

- 纯 Python + 标准库；不调用平台专有 API。唯一的子进程是写 manifest 时的 `git rev-parse HEAD`（只读；不在 PATH 中时 `git_commit` 记为 `unknown`，不影响其它功能）。
- 所有文本文件为 **UTF-8（无 BOM）**、**LF 行尾**；`util.atomic_write_text` 显式 `newline="\n"`，写入使用「临时文件 + `os.replace`」原子替换。仓库以 `.gitattributes` 强制所有平台按 LF 检出，避免 Windows CI 上样例运行的文件哈希失配。
- 路径处理全部走 `pathlib`；`runs/` 内的相对引用使用 POSIX 风格相对路径（`util.rel_posix`）。
- CLI 启动时把 stdout/stderr 重配为 UTF-8（编码错误时替换字符），因此在 cp1252 等旧代码页的重定向环境里打印中文不会抛 `UnicodeEncodeError`。
- 已在 Windows（PowerShell 7，Python 3.13.16）实际运行全部命令，并在 GitHub Actions 覆盖 `ubuntu-latest`（3.11/3.12/3.13）与 `windows-latest`（3.13）；Docker 镜像基于 `python:3.13-slim`（纯离线，无额外系统包）。
- `miniyaml` 拒绝 Tab 缩进并报错（`YamlError`），避免 Windows 编辑器混用缩进导致的静默误解析。

## 3. Schema 版本策略

- 四类文档各自带 `schema_version`（当前均为 `"1.0.0"`），集中声明在 `config/schema-versions.yaml` 与 `schemas/index.yaml`。
- **1.x 内向后兼容**：新增可选字段、新增模板/技能/脚本、新增 CLI 子命令或可选参数都只升次版本号（minor）。
- **破坏性变更**（删除/重命名/改变字段类型或语义、收窄枚举、改 id 正则）必须升主版本号（major），并走 `docs/migration.md` §4 的流程（CHANGELOG Breaking 段 + 迁移说明 + 夹具与测试更新 + 重新生成样例运行与基线）。
- 校验器（`schema.py`）只按当前 schema 文件校验；不维护多版本并存校验。若需要同时兼容旧文档，在迁移脚本里转换。
- manifest 中的 `schemas` 字段记录一次运行所用的四类 schema 版本，方便日后判断旧运行属于哪个时代。

## 4. CLI 与 API 兼容性

- **CLI 子命令**（`schema / template / skill / evidence / start / run / reproduce / eval / demo`）及其现有参数在 0.x 内尽量保持；破坏性变更必须写进 `CHANGELOG.md`。
- **退出码**（见 `docs/protocol.md` §7）：`0` 成功、`1` 校验/闸门失败、`2` 预期内用户错误或参数错误——脚本可以直接依赖。
- **Python 包 `ai_task`**：`cli.main(argv)` 是稳定入口；`template / skill / evidence / run / reproduce / evaluate` 模块的函数签名视为半稳定 API（有类型标注与测试保护），重构会记入 CHANGELOG。
- **磁盘格式**：`runs/<run_id>/` 下的文件名（`task.json`、`run.json`、`evidence.json`、`skills_used.yaml`、`output.md`、`log.jsonl`、`review.md`、`manifest.json`）属于协议的一部分，改名即破坏性变更。
- **环境变量**：`AI_TASK_HOME` 指向仓库根（含 `schemas/task.schema.json` 与 `templates/index.yaml` 的目录）。未设置时从当前目录向上查找；也可用全局参数 `--root <dir>` 显式指定。

## 5. 数据与夹具兼容性

- `fixtures/schema/` 的正反例夹具随 schema 演进维护；`scripts/check.py` 会验证「`valid_*` 全部通过、`invalid_*` 全部被拒」。
- `fixtures/corpus/*.jsonl` 由 `scripts/build_fixtures.py` 生成（确定性），字段清单见 `docs/adapters.md` §3.1；改动语料会影响证据包与 `eval` 基线，需重新生成样例运行并刷新基线。
- `eval/tasks.yaml` 与 `eval/baseline.json` 随代码提交（`last_report` 只含确定性指标，跨机器重跑一致）；`eval/report.{json,md}` 与 `eval/failures/` 是本地生成物（已 gitignore，不入库），其中的 `generated_at`、`avg_latency_ms` 每次运行都会变化。

## 6. 与外部工具的兼容性

- 不读取也不写入任何专有格式；JSON 文件可被任意工具消费，YAML 只使用 `miniyaml.py` 支持的子集（块映射/块序列、引号字符串、纯量、JSON 风格 flow 集合、块标量 `|`/`>`、`#` 注释）。
- **不支持**的 YAML 特性：锚点/别名（`&`/`*`）、标签（`!!`）、多文档流（`---` 分隔多份）、复杂键、flow mapping 的非 JSON 写法——遇到会抛 `miniyaml.YamlError`，不会静默误读。
- 外部 HTTP 适配器的响应格式（`docs/adapters.md` §3.2）是本项目自定义的最小契约；不兼容任何特定搜索 API。

## 7. 不再支持的政策

- 0.1.0 内部原型不再支持，迁移说明见 `docs/migration.md` §3。
- 当 Python 3.11 到达生命周期终点（或 CI 镜像不再提供）时，在 `CHANGELOG.md` 宣布并更新本表。