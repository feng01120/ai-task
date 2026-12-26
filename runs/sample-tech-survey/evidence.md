# Evidence Pack — 调研并对比 本地向量数据库方案（Milvus、Qdrant、pgvector） 的候选方案，给出可追溯证据的选型结论

- evidence_id: `ev-d43f23ba6b5d`
- generated_at: 2026-12-26T12:59:19Z
- config_hash: `sha256:47c34fbf4309297f`

## 查询
- 原查询: 调研并对比 本地向量数据库方案（Milvus、Qdrant、pgvector） 的候选方案，给出可追溯证据的选型结论
- 改写查询: 调研并对比 本地向量数据库方案（Milvus、Qdrant、pgvector） 的候选方案，给出可追溯证据的选型结论 对比 比较 优缺点 选型 comparison

## 来源

| id | 标题 | 发布方 | 时间 | 可信度 | 链接 |
|---|---|---|---|---|---|
| src-001 | Milvus、Qdrant、pgvector 选型对比 | Example Docs | 2025-12-15 | high | https://example.org/vector-db-compare |
| src-002 | Milvus 向量数据库架构与部署指南 | Example Docs | 2025-11-10 | high | https://example.org/milvus-guide |
| src-003 | 为什么小团队不建议本地部署 Milvus | Example Blog | 2025-10-05 | medium | https://example.org/milvus-not-local |
| src-004 | 单机也能跑好 Milvus：本地部署实践 | Example Blog | 2025-11-01 | medium | https://example.org/milvus-local-ok |

## 关键结论

- **f-001** (high) 本地部署场景下 Qdrant 与 pgvector 更轻量，Milvus 更重 [src-001]
- **f-002** (high) 向量数据库选型需权衡数据规模、部署难度、索引能力与 Python 生态 [src-001]
- **f-003** (high) Milvus 是开源向量数据库，支持十亿级向量检索与分布式部署 [src-002]
- **f-004** (high) Milvus 本地部署通常依赖 Docker Compose，运维复杂度较高 [src-002]
- **f-005** (medium) 小团队不建议在本地部署 Milvus，应优先考虑 Qdrant 或 pgvector [src-003]
- **f-006** (medium) 使用 Docker Compose 的单机 Milvus 本地部署同样稳定 [src-004]

## 冲突

- vector-db-local: src-003, src-004 — 来源对 vector-db-local 持相反立场，结论需人工裁定

## 未解决问题

- 冲突未解决: vector-db-local
- external_http 未提供结果（skipped）
- 离线模式：结论仅基于本地语料夹具，未覆盖互联网最新信息

## 降级说明

- external_http — skipped: offline mode: external retrieval disabled

## 统计

- queries: 2
- raw_results: 16
- filtered_irrelevant: 4
- deduplicated: 8
- findings: 6
- sources: 4
- citation_coverage: 1.0
- retrieval_calls: 2
