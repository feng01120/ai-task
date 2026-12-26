# 本地向量数据库方案（Milvus、Qdrant、pgvector） 技术调研与方案对比

- task_id: `task-tech-survey-c29b790b`
- template: `tech-survey`
- status: `draft`
- created_at: 2026-12-26T12:59:19Z

## 目标

调研并对比 本地向量数据库方案（Milvus、Qdrant、pgvector） 的候选方案，给出可追溯证据的选型结论

## 输入

- topic: 本地向量数据库方案（Milvus、Qdrant、pgvector）
- context: 单机部署、离线可用、Python 生态

## 约束

- 只使用证据包中的来源得出结论，关键结论必须带引用
- 检索不可用时必须说明降级，不得静默失败或编造来源
- 至少对比 2 个候选方案或 2 个来源

## 步骤

1. 改写查询并检索本地语料（离线模式使用夹具）
2. 对结果去重并整理来源的可信度与时效性
3. 提取带引用的关键结论，标注冲突与未解决问题
4. 输出对比矩阵与选型建议

## 检查清单

- [ ] 每个结论都带 [src-xxx] 引用
- [ ] 已列出冲突或未解决问题
- [ ] 已给出对比矩阵

## 证据要求

- 至少 3 条可回溯来源
- 关键结论 100% 带引用
- 标明冲突与未解决问题

## 允许技能

- local-corpus-search
- web-search
- doc-reader
- comparison-matrix
- fact-check
- outline-writer

## 验收标准

- `citations` 关键结论 100% 带引用
- `sources` 证据来源不少于 3 条
- `matrix` 输出包含对比矩阵
- `gaps` 列出未解决问题或冲突
