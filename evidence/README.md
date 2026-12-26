# evidence/ — 证据缓存目录规范

本目录用于存放 `evidence build` 生成的**原始检索缓存**（当前实现只写不读，见下）。

## 目录与文件命名

- 默认缓存目录：`evidence/cache/`（由 `config/default.yaml` 的 `cache.dir` 配置，默认 `evidence/cache`）；
- 每个缓存文件名为 `sha256("<query>|<config_hash>").json`（64 位十六进制 + `.json`）；
- 该目录被 `.gitignore` 忽略（`evidence/cache/`），**不随仓库分发**，可随时整体删除。

## 文件内容

```json
{
  "cache_key": "<64 位 sha256>",
  "query": "<任务 goal / 查询原文>",
  "config_hash": "sha256:<16 位 hex>",
  "generated_at": "2026-12-26T00:00:00Z",
  "evidence": { /* 完整的 evidence pack，同证据包 schema 1.0.0 */ }
}
```

- `cache_key` 的输入是 `query` 与 `config_hash`；`config_hash` 覆盖离线标志、`top_k`、`max_sources`、`max_findings`、语料文档 id 列表、改写规则、适配器名称——任一项变化都会得到不同的缓存键；
- 写入时机：`build_evidence(..., use_cache=None)` 且配置 `cache.enabled: true` 时写入；
- **当前实现不读取缓存**：缓存仅作检索留痕/排障用途。`reproduce`、`eval`、`demo`、`scripts/check.py` 均显式 `use_cache=False`，保证判断不依赖缓存状态。

## 安全与隐私

- 缓存里包含检索到的来源标题、链接、片段与 findings，可能含有敏感内容；
- 不要提交到版本库（已忽略）；多人共享机器时请按需清理；
- 缓存文件名由查询与配置哈希得到，不包含明文查询。

## 维护提示

- 修改证据生成逻辑或语料后，旧缓存不会生效（`config_hash` 或查询哈希变化），可直接删除 `evidence/cache/`；
- 如果未来实现「读缓存」：必须保持「离线默认不依赖缓存即可复现」的约定，并给缓存增加版本字段以便失效。