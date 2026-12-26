# Adapters — 检索适配器、离线/在线模式与降级

`ai-task` 默认完全离线：证据包从仓库内的本地语料夹具（`fixtures/corpus/*.jsonl`）检索。需要针对自己的仓库做任务时，用 `--local-files PATH ...`（或 `local_files.paths`）直接检索本地文件，来源以 `repo://<相对路径>` 记录；外部检索（HTTP）是**显式开启**的可选适配器。无论哪种来源，结果都必须经过同一套规格化、去重、相关性门控、引用生成与降级记录流程。

## 1. 配置

`config/default.yaml`：

```yaml
schema_version: "1.0.0"
retrieval:
  top_k: 8              # 每个 query 每次检索返回上限
  max_sources: 8        # 证据包最多来源数
  max_findings: 8       # 证据包最多 findings 数
  corpus_dir: "fixtures/corpus"
relevance:
  min_primary_overlap: 2  # 强相关：与主输入值（topic/repo/symptom）至少共享的 token 数
  min_sources: 3          # 强相关不足时的最低来源数，用低相关候选补齐并在 unresolved 标明
local_files:
  enabled: true
  paths: []               # 仓库内相对路径（文件或目录）；非空时替代夹具语料
  max_file_bytes: 200000
  max_files: 200
  extensions: [".md", ".txt", ".py", ".yaml", ".yml", ".json", ".toml"]
external:
  enabled: false        # 外部 HTTP 适配器总开关
  url: ""               # 形如 https://example.org/search 的 JSON 检索端点
  timeout_seconds: 5
```

- `config/rewrites.yaml`：查询改写规则（`rules[].triggers[]` + `rules[].expansion`，以及 `default_expansion`）。
- `config/schema-versions.yaml`：schema 版本与兼容策略的集中声明。
- 状态机与技能路由规则不在配置里，分别以 `src/ai_task/state.py`、`src/ai_task/skill.py` 为唯一事实来源。

`load_config(root)` 返回 `{retrieval, relevance, local_files, external, rewrites}`。

## 2. 离线 / 在线模式

| 模式 | 触发 | 行为 |
|---|---|---|
| 离线（默认） | `evidence build <run_dir>` / `build_evidence(offline=True)` | 只用 `LocalCorpusAdapter`；`degradation` 记录 `external_http — skipped: offline mode ...`；不发起任何网络请求 |
| 本地文件 | `evidence build <run_dir> --local-files PATH ...`（或 `local_files.paths` 非空） | 用 `LocalFilesAdapter` 替代夹具语料；源 URL 为 `repo://<relpath>`；`evidence.retrieval.local_files` 记录路径，`reproduce` 据此重建；文件只能在仓库根内 |
| 在线且启用 | `evidence build <run_dir> --online`，且 `external.enabled: true` 且 `external.url` 非空 | 追加 `ExternalHttpAdapter`；失败记录为 `degradation: error` |
| 在线但未配置 | `--online` 但 `enabled: false` 或 `url` 为空 | 仅本地适配器；`degradation` 记录 `external_http — disabled: ...` |

技能权限与此对应：`web-search` 需要 `network` 权限，离线路由（默认权限 `{read, local}`）时会被排除并给出 `permission: network`；`skill route --online` 会授予 `network`。

## 3. 适配器契约

任何适配器需实现：

```python
class Adapter:
    name = "local_corpus"          # 写入 degradation.adapter
    source_type = "local_corpus"   # 写入 evidence.sources[].source_type
    def search(self, query: str, top_k: int = 8) -> list[dict]: ...
```

`search` 返回的每条结果（dict）字段：

| 字段 | 必需 | 说明 |
|---|---|---|
| `title` | 是 | 标题 |
| `url` | 是 | 来源链接（`http://`、`https://`、`file://` 或 `repo://`；最终会过 `uri` 格式校验） |
| `publisher` | 建议 | 发布方 |
| `published_at` | 否 | `YYYY-MM-DD` 或 `null` |
| `credibility` | 否 | `high` / `medium` / `low`（其它值回落为 `medium`） |
| `text` | 建议 | 正文（用于 snippet、hash、token 匹配） |
| `claims[]` | 否 | 可引用的结论句；为空时回退到正文第一句 |
| `topic` / `stance` | 否 | 冲突检测：同 topic 下出现 `supports` 与 `opposes` 会记录 `conflicts[]` |

可选传入自定义适配器：`build_evidence(task, root, extra_adapters=[...])`（库 API）。适配器抛出的任何异常都会被捕获成 `degradation` 记录（`status: "error"`, `detail: "<ExceptionType>: <msg>"`），不会中断整个证据包生成——这体现「失败必须可见，不能静默」的协议要求。

### 3.1 内置：`LocalCorpusAdapter`

- 语料：`fixtures/corpus/*.jsonl`（每行一条 JSON，字段 `doc_id, title, url, publisher, published_at, credibility, topic, stance, text, claims`；`load_corpus` 缺字段会抛 `AdapterError`）。
- 检索（`search_docs`）：查询与文档（title + text + claims）的分词交集；`score = |交集| + 2×|与标题的交集|`；按 `(-score, doc_id)` 排序取 `top_k`。
- 当前夹具语料：48 篇合成文档、16 个主题，由 `scripts/build_fixtures.py` 生成。

### 3.2 内置：`LocalFilesAdapter`

- 触发：`evidence build <run_dir> --local-files PATH [PATH ...]`，或 `config/default.yaml` 的 `local_files.paths` 非空（CLI 参数优先）。指定本地文件时**不混入**夹具语料。
- 路径：相对仓库根（或仓库根内的绝对路径）；指向目录时递归扫描（跳过 `.git`、`__pycache__`、隐藏目录、超限文件和不在 `extensions` 的文件）；显式传入的文件不看扩展名。路径越界/不存在 → `degradation` 记录为 `local_files — error`。
- 来源：`title` 为仓库相对路径，`url = repo://<relpath>`，`source_type = local_file`，`publisher = local file`，`credibility = high`，`hash` 为文件全文 sha256；`published_at = null`（mtime 不入证据，保证可复现）。
- 结论句：从文件中抽取与查询相关的内容行（`.py` 优先用 docstring 与注释，Markdown/文本跳过标题、分隔线与代码式数组），每份来源最多 2 条 claims。
- `evidence.retrieval.local_files` 记录传入的路径，`reproduce` 用同一组路径重建；任何被读取的文件内容变化都会体现在来源 hash 上并导致复现失败。

### 3.3 可选：`ExternalHttpAdapter`

- 请求：`GET <url>?q=<urlencoded query>&top_k=<k>`（若 `url` 已含 `?` 则用 `&` 拼接），`User-Agent: ai-task/<版本号>`，超时 `external.timeout_seconds`。
- 期望响应：`{"results": [{"title", "url", "publisher", "published_at", "credibility", "text", "claims", "topic", "stance"}]}`；最多取前 `top_k` 条。
- 没有鉴权/签名头支持；需要鉴权时请自建网关或通过 `extra_adapters` 注入。

## 4. 证据包生成流水线（`evidence.build_evidence`）

1. **查询**：`query = task.goal`；`rewrite_queries` 返回 `[query, query + " " + expansion]`（expansion 取 `config/rewrites.yaml` 中第一条触发词命中的规则，否则用 `default_expansion`）。
2. **检索**：对每个适配器 × 每条查询调用 `search(q, top_k)`；`retrieval_calls` 计数；异常 → `degradation`。不做任何缓存，每次都从语料重建——这是 `reproduce` 可信的前提。
3. **去重**：按归一化 URL（小写、去首尾空白、去尾部 `/`）去重，URL 为空时回退正文 sha256 前 16 位；重复项只保留更高分。
4. **相关性门控**：先去掉「任务框架套话」`GENERIC_INPUT_TOKENS`（如 `方案`、`对比`、`结论`、`数据`、`overview`、`none` 等，完整集合见 `evidence.py`），再用任务的主输入值（模板声明的第一个必填输入：`topic` / `repo` / `symptom`；不依赖 `task.json` 的键顺序）提取 token。结果与主输入 token 的重叠数必须 ≥ `relevance.min_primary_overlap`（默认 2；主输入 token 不足 2 个时要求全部命中），才算强相关；只命中单个关键词不再直接放行。若强相关来源少于 `relevance.min_sources`（默认 3），才用仍命中至少 1 个非套话输入 token 的次优候选补齐，并在 `unresolved` 写明「相关性不足…已用 N 条低相关候选补齐」。未入选的候选统一计入 `stats.filtered_irrelevant`（`raw_results == filtered_irrelevant + deduplicated + sources`）。若任务没有任何输入 token，则不做门控。
5. **打分排序**：`score = 2 × |全部输入 token 交集| + |全部查询 token 交集|`，强相关与低相关候选分别按 `(-score, url, title)` 排序。
6. **规格化**：按排名赋 `src-001…`；snippet 取正文压缩到 280 字符；`hash = "sha256:" + sha256(正文)`；`retrieved_at = now`。
7. **findings**：每条来源取前 2 条 `claims`（无 claims 用正文首句），生成 `f-001…`，`citations=[该来源 id]`，`confidence=来源可信度`，最多 `max_findings` 条。
8. **冲突**：同一 `topic` 下同时有 `supports` 与 `opposes` → `conflicts[]` + `unresolved` 追加「冲突未解决: <topic>」。
9. **未解决**：无 findings → 「未检索到可支持结论的证据」；强相关不足触发补齐 → 相关性不足说明；离线 → 「离线模式：结论仅基于本地语料夹具 / 本地文件，未覆盖互联网最新信息」；每条 degradation 也记一条「<adapter> 未提供结果（<status>）」。
10. **统计与哈希**：`stats.*`、`config_hash`、`evidence_id`（`ev-` + 12 位十六进制）；使用本地文件时额外写入 `retrieval.local_files` 并纳入 `config_hash`。

## 5. 降级记录（degradation）

| 场景 | `adapter` | `status` | 说明 |
|---|---|---|---|
| 离线模式 | `external_http` | `skipped` | `offline mode: external retrieval disabled` |
| 在线但未启用/未配 URL | `external_http` | `disabled` | `external.enabled is false or external.url is empty` |
| 适配器抛异常 | 适配器 `name` | `error` | `"<ExceptionType>: <message>"` |
| 本地文件超限/不可读/超出 `max_files` | `local_files` | `skipped` | 逐条说明被跳过的文件与原因 |

`validate_evidence` 会检查 degradation 字段结构；`render_evidence_md` 会在 `evidence.md` 的「降级说明」段落展示。

## 6. 接外部检索的最小步骤

1. 编辑 `config/default.yaml`：`external.enabled: true`，`external.url: "https://your-endpoint/search"`；
2. 确保端点返回 §3.3 的 JSON 契约（可以在本地起一个小服务自测）；
3. `python scripts/ai-task.py evidence build <run_dir> --online --advance`；
4. 检查 `evidence.json` 的 `degradation`（应无 `error`）与 `sources[].source_type`（应出现 `external_http`）；
5. 注意：`eval` 始终离线运行，外部适配器不会影响评测基线。