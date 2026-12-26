# 本地向量数据库方案（Milvus、Qdrant、pgvector） 技术调研与方案对比

- task_id: `task-tech-survey-c29b790b`
- template: `tech-survey`
- goal: 调研并对比 本地向量数据库方案（Milvus、Qdrant、pgvector） 的候选方案，给出可追溯证据的选型结论

## 结论

- 本地部署场景下 Qdrant 与 pgvector 更轻量，Milvus 更重 [src-001]（置信度: high）
- 向量数据库选型需权衡数据规模、部署难度、索引能力与 Python 生态 [src-001]（置信度: high）
- Milvus 是开源向量数据库，支持十亿级向量检索与分布式部署 [src-002]（置信度: high）
- Milvus 本地部署通常依赖 Docker Compose，运维复杂度较高 [src-002]（置信度: high）
- 小团队不建议在本地部署 Milvus，应优先考虑 Qdrant 或 pgvector [src-003]（置信度: medium）
- 使用 Docker Compose 的单机 Milvus 本地部署同样稳定 [src-004]（置信度: medium）
- Chroma 是面向原型验证的轻量向量数据库，适合本地实验 [src-005]（置信度: medium）
- Chroma 在大规模生产场景下能力有限 [src-005]（置信度: medium）

## 对比矩阵

| 来源 | 标题 | 发布方 | 时间 | 可信度 |
|---|---|---|---|---|
| src-001 | Milvus、Qdrant、pgvector 选型对比 | Example Docs | 2025-12-15 | high |
| src-002 | Milvus 向量数据库架构与部署指南 | Example Docs | 2025-11-10 | high |
| src-003 | 为什么小团队不建议本地部署 Milvus | Example Blog | 2025-10-05 | medium |
| src-004 | 单机也能跑好 Milvus：本地部署实践 | Example Blog | 2025-11-01 | medium |
| src-005 | Chroma 向量数据库快速上手 | Example Docs | 2025-08-15 | medium |
| src-006 | pgvector：在 PostgreSQL 中做向量检索 | Example Docs | 2025-09-20 | high |

## 未解决问题

- 冲突未解决: vector-db-local
- external_http 未提供结果（skipped）
- 离线模式：结论仅基于本地语料夹具，未覆盖互联网最新信息

## 参考来源

- [src-001] Milvus、Qdrant、pgvector 选型对比 — https://example.org/vector-db-compare
- [src-002] Milvus 向量数据库架构与部署指南 — https://example.org/milvus-guide
- [src-003] 为什么小团队不建议本地部署 Milvus — https://example.org/milvus-not-local
- [src-004] 单机也能跑好 Milvus：本地部署实践 — https://example.org/milvus-local-ok
- [src-005] Chroma 向量数据库快速上手 — https://example.org/chroma-quickstart
- [src-006] pgvector：在 PostgreSQL 中做向量检索 — https://example.org/pgvector

## 验收对照

| id | 验收标准 | 结果 | 说明 |
|---|---|---|---|
| citations | 关键结论 100% 带引用 | PASS | check: citation_coverage >= 1.0 and findings_count >= 1 |
| sources | 证据来源不少于 3 条 | PASS | check: sources_count >= 3 |
| matrix | 输出包含对比矩阵 | PASS | check: '对比矩阵' in output_text |
| gaps | 列出未解决问题或冲突 | PASS | check: unresolved_count + conflicts_count >= 1 |
