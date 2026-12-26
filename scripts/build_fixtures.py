#!/usr/bin/env python3
"""Generate fixtures/corpus/corpus.jsonl (public synthetic corpus, CC-BY-4.0).

All documents are synthetic examples written for offline tests; URLs use the
reserved example.org domain and are not real pages.  Run:

    python scripts/build_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "fixtures" / "corpus" / "corpus.jsonl"


def doc(doc_id, title, slug, publisher, published_at, credibility, topic, stance, text, claims):
    return {
        "doc_id": doc_id,
        "title": title,
        "url": f"https://example.org/{slug}",
        "publisher": publisher,
        "published_at": published_at,
        "credibility": credibility,
        "topic": topic,
        "stance": stance,
        "text": text,
        "claims": claims,
    }


DOCS = [
    # --- vector databases ---------------------------------------------------
    doc("doc-001", "Milvus 向量数据库架构与部署指南", "milvus-guide", "Example Docs", "2025-11-10", "high",
        "vector-db", "supports",
        "Milvus 是开源向量数据库，支持十亿级向量检索与分布式部署，提供 HNSW、IVF 等索引。Milvus 本地单机部署需要 Docker Compose 或 Kubernetes，运维复杂度较高，适合中大规模向量检索场景。",
        ["Milvus 是开源向量数据库，支持十亿级向量检索与分布式部署",
         "Milvus 本地部署通常依赖 Docker Compose，运维复杂度较高"]),
    doc("doc-002", "Qdrant 单机部署与过滤检索实践", "qdrant-practice", "Example Docs", "2025-12-01", "high",
        "vector-db", "supports",
        "Qdrant 使用 Rust 编写，单机部署简单，支持 payload 过滤检索和 HNSW 索引。Qdrant 适合本地部署和中小规模向量检索，官方提供 Docker 镜像和 Python 客户端。",
        ["Qdrant 使用 Rust 编写，单机部署简单，支持过滤检索",
         "Qdrant 适合本地部署与中小规模向量检索"]),
    doc("doc-003", "pgvector：在 PostgreSQL 中做向量检索", "pgvector", "Example Docs", "2025-09-20", "high",
        "vector-db", "supports",
        "pgvector 是 PostgreSQL 扩展，可以直接在已有关系数据库中进行向量相似度检索，适合中小规模数据和需要事务一致性的场景。pgvector 的索引类型包括 IVFFlat 和 HNSW。",
        ["pgvector 是 PostgreSQL 扩展，可直接在关系数据库中做向量检索",
         "pgvector 适合中小规模且需要事务一致性的场景"]),
    doc("doc-004", "Chroma 向量数据库快速上手", "chroma-quickstart", "Example Docs", "2025-08-15", "medium",
        "vector-db", "neutral",
        "Chroma 是面向原型验证的轻量向量数据库，API 简单，适合本地实验和教学。Chroma 在大规模生产场景下的性能与运维能力有限。",
        ["Chroma 是面向原型验证的轻量向量数据库，适合本地实验",
         "Chroma 在大规模生产场景下能力有限"]),
    doc("doc-005", "Milvus、Qdrant、pgvector 选型对比", "vector-db-compare", "Example Docs", "2025-12-15", "high",
        "vector-db", "neutral",
        "在本地部署场景下，Qdrant 与 pgvector 更轻量，Milvus 功能更全但运维复杂。选型需要权衡数据规模、部署成本与生态。对比维度包括部署难度、索引能力、过滤检索和 Python 生态。",
        ["本地部署场景下 Qdrant 与 pgvector 更轻量，Milvus 更重",
         "向量数据库选型需权衡数据规模、部署难度、索引能力与 Python 生态"]),
    doc("doc-006", "为什么小团队不建议本地部署 Milvus", "milvus-not-local", "Example Blog", "2025-10-05", "medium",
        "vector-db-local", "opposes",
        "Milvus 依赖多个组件，单机本地部署运维负担重，小团队不建议在本地部署 Milvus，应优先考虑 Qdrant 或 pgvector。",
        ["小团队不建议在本地部署 Milvus，应优先考虑 Qdrant 或 pgvector"]),
    doc("doc-007", "单机也能跑好 Milvus：本地部署实践", "milvus-local-ok", "Example Blog", "2025-11-01", "medium",
        "vector-db-local", "supports",
        "使用 Docker Compose 的单机 Milvus 部署在本地同样稳定，本地部署 Milvus 可以满足十亿级向量检索的需求。",
        ["使用 Docker Compose 的单机 Milvus 本地部署同样稳定"]),

    # --- python packaging ---------------------------------------------------
    doc("doc-008", "uv：极速 Python 包管理与依赖锁定", "uv-guide", "Example Docs", "2025-12-10", "high",
        "python-packaging", "supports",
        "uv 是 Astral 开发的 Python 打包工具，速度快，支持虚拟环境、依赖锁定与 lockfile。uv 兼容 pip 命令，适合从 pip 与 Poetry 迁移。",
        ["uv 是 Astral 开发的 Python 打包工具，支持依赖锁定与 lockfile",
         "uv 兼容 pip 命令，适合从 pip 与 Poetry 迁移"]),
    doc("doc-009", "Poetry 依赖管理与打包指南", "poetry-guide", "Example Docs", "2025-07-12", "high",
        "python-packaging", "neutral",
        "Poetry 提供依赖管理、虚拟环境管理与打包一体化流程，使用 pyproject.toml 和 poetry.lock 锁定依赖。Poetry 的解析速度慢于 uv。",
        ["Poetry 提供依赖管理与打包一体化流程，使用 poetry.lock 锁定依赖",
         "Poetry 的依赖解析速度慢于 uv"]),
    doc("doc-010", "pip 与 venv 标准工作流", "pip-venv", "Example Docs", "2025-06-01", "high",
        "python-packaging", "neutral",
        "pip 是 Python 官方推荐的包安装工具，配合 venv 创建虚拟环境。pip 默认不提供锁文件，需要 requirements.txt 配合 hash 固定依赖。",
        ["pip 是 Python 官方包安装工具，配合 venv 使用",
         "pip 默认不提供锁文件，需要 requirements.txt 固定依赖"]),
    doc("doc-011", "uv、pip、Poetry 打包工具对比与迁移建议", "python-packaging-compare", "Example Docs", "2025-12-20", "high",
        "python-packaging", "neutral",
        "对比 uv、pip 与 Poetry：uv 速度最快并内置锁文件，Poetry 生态成熟但解析较慢，pip 最通用但缺少锁文件。从 pip 迁移到 uv 可以用 uv pip 兼容命令；迁移建议是先导出现有依赖再生成 lockfile。",
        ["uv 速度最快并内置锁文件，Poetry 生态成熟但较慢，pip 最通用但缺少锁文件",
         "从 pip 迁移到 uv 可先用 uv pip 兼容命令，再生成 lockfile"]),

    # --- web frameworks -----------------------------------------------------
    doc("doc-012", "FastAPI 异步 Web 框架指南", "fastapi", "Example Docs", "2025-11-05", "high",
        "web-framework", "supports",
        "FastAPI 是基于 Python 类型注解的异步 Web 框架，自动生成 OpenAPI 文档，性能好，适合构建 API 服务。",
        ["FastAPI 基于类型注解并自动生成 OpenAPI 文档，适合构建 API 服务"]),
    doc("doc-013", "Flask 轻量 Web 框架", "flask", "Example Docs", "2025-10-01", "high",
        "web-framework", "neutral",
        "Flask 是轻量级 Python Web 框架，灵活易上手，生态丰富，适合小型服务与原型。Flask 默认同步模型，需要扩展支持异步。",
        ["Flask 是轻量级 Python Web 框架，灵活易上手",
         "Flask 默认同步模型，异步需要扩展支持"]),
    doc("doc-014", "Django 全栈 Web 框架", "django", "Example Docs", "2025-09-01", "high",
        "web-framework", "neutral",
        "Django 是自带 ORM、后台管理与认证的全栈 Web 框架，适合内容型与管理系统，约定优于配置。",
        ["Django 自带 ORM、后台管理与认证，适合管理系统"]),
    doc("doc-015", "FastAPI、Flask 与 Django 技术选型对比", "web-framework-compare", "Example Docs", "2025-12-11", "high",
        "web-framework", "neutral",
        "技术选型对比：FastAPI 适合 API 服务与异步场景，Flask 适合轻量灵活的小型服务，Django 适合需要 ORM 与后台的全栈项目。",
        ["FastAPI 适合 API 与异步场景，Flask 适合轻量服务，Django 适合全栈项目"]),

    # --- cache ----------------------------------------------------------------
    doc("doc-016", "Redis 缓存方案：数据结构与持久化", "redis-cache", "Example Docs", "2025-10-20", "high",
        "cache", "supports",
        "Redis 是内存键值缓存与数据库，支持字符串、哈希、列表与过期策略，提供 RDB/AOF 持久化，适合缓存与计数场景。",
        ["Redis 支持多种数据结构与过期策略，适合缓存场景"]),
    doc("doc-017", "Memcached 分布式内存缓存", "memcached", "Example Docs", "2025-08-22", "high",
        "cache", "neutral",
        "Memcached 是简单的分布式内存缓存，多线程性能好，但不支持持久化与复杂数据结构，适合纯缓存。",
        ["Memcached 多线程性能好，但不支持持久化与复杂数据结构"]),
    doc("doc-018", "Redis 与 Memcached 缓存方案对比", "cache-compare", "Example Docs", "2025-12-02", "high",
        "cache", "neutral",
        "对比 Redis 与 Memcached：需要持久化与复杂数据结构选 Redis，只需要简单键值缓存可以选 Memcached。缓存方案对比还要看内存成本与运维。",
        ["需要持久化与复杂数据结构选 Redis，简单键值缓存可选 Memcached",
         "缓存方案对比需要关注持久化、数据结构与内存成本"]),

    # --- CI -------------------------------------------------------------------
    doc("doc-019", "GitHub Actions CI 工作流", "github-actions", "Example Docs", "2025-11-18", "high",
        "ci", "supports",
        "GitHub Actions 与代码仓库深度集成，按工作流 YAML 编排 CI，支持矩阵构建，公共仓库免费额度充足，私有仓库按分钟计费。",
        ["GitHub Actions 按工作流 YAML 编排 CI，支持矩阵构建",
         "GitHub Actions 公共仓库免费，私有仓库按分钟计费"]),
    doc("doc-020", "GitLab CI 流水线", "gitlab-ci", "Example Docs", "2025-10-12", "high",
        "ci", "neutral",
        "GitLab CI 通过 .gitlab-ci.yml 定义流水线，与 GitLab 仓库和 Runner 集成，支持自托管 Runner。",
        ["GitLab CI 通过 .gitlab-ci.yml 定义流水线并可自托管 Runner"]),
    doc("doc-021", "GitHub Actions 与 GitLab CI 功能与成本对比", "ci-compare", "Example Docs", "2025-12-05", "high",
        "ci", "neutral",
        "功能与成本对比：GitHub Actions 生态与 Marketplace 更丰富，GitLab CI 自托管与一体化 DevOps 更强。成本方面取决于仓库托管平台与 Runner 费用。",
        ["GitHub Actions 生态更丰富，GitLab CI 自托管与一体化更强",
         "CI 成本取决于仓库托管平台与 Runner 费用"]),

    # --- LLM evaluation -----------------------------------------------------
    doc("doc-022", "promptfoo：LLM 评测与回归测试", "promptfoo", "Example Docs", "2025-11-22", "high",
        "llm-eval", "supports",
        "promptfoo 使用 YAML 配置断言，对提示词与模型做回归测试，支持 CI 集成与红队测试，许可证为 MIT。",
        ["promptfoo 使用 YAML 断言对提示词与模型做回归测试，支持 CI 集成"]),
    doc("doc-023", "DeepEval LLM 评测框架", "deepeval", "Example Docs", "2025-09-10", "high",
        "llm-eval", "neutral",
        "DeepEval 是 Python 评测框架，提供 G-Eval、RAG 与 agent 指标，可与 pytest 集成。",
        ["DeepEval 是 Python 评测框架，提供 RAG 与 agent 指标并可与 pytest 集成"]),
    doc("doc-024", "promptfoo 与 DeepEval 对比", "llm-eval-compare", "Example Docs", "2025-12-18", "high",
        "llm-eval", "neutral",
        "对比 promptfoo 与 DeepEval：promptfoo 偏 YAML 配置与 CI 回归，DeepEval 偏 Python 单测风格与指标库。",
        ["promptfoo 偏 YAML 配置与 CI 回归，DeepEval 偏 Python 单测风格"]),

    # --- python project layout ----------------------------------------------
    doc("doc-025", "Python 项目 src 布局最佳实践", "src-layout", "Example Docs", "2025-10-08", "high",
        "python-layout", "supports",
        "Python 项目推荐使用 src 布局：把包放在 src/ 下，测试放在 tests/ 下，并在 pyproject.toml 中配置打包发现。src 布局可以避免本地目录遮蔽已安装包。",
        ["Python 项目推荐使用 src 布局，包放 src/、测试放 tests/",
         "src 布局可以避免本地目录遮蔽已安装的包"]),
    doc("doc-026", "Python 项目打包与目录结构资料整理", "python-layout-notes", "Example Docs", "2025-11-28", "medium",
        "python-layout", "neutral",
        "资料整理：Python 项目常见目录结构包括 src 布局与平铺布局，迁移到 src 布局时需要同步修改 pyproject.toml 的 packages 配置与测试导入路径。",
        ["迁移到 src 布局需要修改 pyproject.toml 的 packages 配置与测试导入路径"]),

    # --- codebase refactor ---------------------------------------------------
    doc("doc-027", "单体应用模块化拆分实践", "monolith-modular", "Example Docs", "2025-11-15", "high",
        "refactor", "supports",
        "单体应用拆分应从模块边界开始：按业务域划分模块，先做模块化单体再考虑服务拆分，做渐进式拆分。每次只迁移一个模块并补齐回归测试。",
        ["单体应用拆分应先按业务域划分模块，做模块化单体",
         "渐进式拆分每次只迁移一个模块并补齐回归测试"]),
    doc("doc-028", "Strangler Fig 渐进式重构", "strangler-fig", "Example Docs", "2025-09-28", "high",
        "refactor", "supports",
        "Strangler Fig 模式通过新旧实现并行、路由切换逐步替换遗留代码，适合单体应用渐进式重构，支持随时回滚。",
        ["Strangler Fig 模式新旧并行、路由切换，适合渐进式重构并支持回滚"]),
    doc("doc-029", "配置外置与 12-Factor 实践", "config-external", "Example Docs", "2025-08-30", "high",
        "refactor", "neutral",
        "配置外置：把硬编码的配置移到环境变量或配置文件，遵循 12-Factor App 原则，便于部署和测试。",
        ["配置外置应把硬编码配置移到环境变量或配置文件，遵循 12-Factor 原则"]),
    doc("doc-030", "为旧项目补齐测试的改造方法", "legacy-tests", "Example Docs", "2025-10-18", "high",
        "refactor", "neutral",
        "给没有测试的旧项目补齐测试：先围绕核心路径写特征测试（characterization test），再逐步重构。前端仓库可以先补关键组件测试。",
        ["为旧项目补齐测试应先写特征测试锁定现有行为，再逐步重构",
         "前端仓库可以先补关键组件测试"]),
    doc("doc-031", "模块依赖治理与循环依赖消除", "dependency-governance", "Example Docs", "2025-11-25", "high",
        "refactor", "neutral",
        "模块依赖治理：绘制模块依赖图，消除循环依赖，建立分层约束，并用导入检查工具在 CI 中守护。",
        ["模块依赖治理要绘制依赖图、消除循环依赖并建立分层约束"]),
    doc("doc-032", "单体仓库 CI 流程拆分", "monorepo-ci-split", "Example Docs", "2025-12-08", "high",
        "refactor", "neutral",
        "单体仓库可以把 CI 流程按模块拆分，使用路径过滤与缓存，减少每次构建时间，并拆分为多阶段流水线。",
        ["单体仓库可按模块拆分 CI 流程并用路径过滤和缓存加速"]),
    doc("doc-033", "技术债清单与清理改造", "tech-debt", "Example Docs", "2025-10-30", "high",
        "refactor", "neutral",
        "技术债清理：先建立技术债清单并按影响与成本排序，再小步改造、持续验收，避免一次性大重写。",
        ["技术债清理应先建立清单并按影响与成本排序，再小步改造"]),
    doc("doc-034", "集中式日志改造", "central-logging", "Example Docs", "2025-11-08", "high",
        "refactor", "neutral",
        "日志分散时可以做集中日志改造：统一日志格式，集中采集到日志系统，并保留检索与告警能力。",
        ["集中日志改造要统一日志格式、集中采集并保留检索能力"]),

    # --- troubleshooting -----------------------------------------------------
    doc("doc-035", "Docker 容器退出码 137 原因排查", "docker-137", "Example Docs", "2025-11-12", "high",
        "docker-137", "supports",
        "Docker 容器退出码 137 通常表示进程被 SIGKILL 杀死，最常见原因是容器内存超过 cgroup 限制触发 OOM Killer。排查方法：docker inspect 查看 OOMKilled 字段和内存限制。",
        ["Docker 退出码 137 通常是被 SIGKILL 杀死，常见原因是容器 OOM",
         "排查 137 要看 docker inspect 的 OOMKilled 字段与内存限制"]),
    doc("doc-036", "容器内存限制与 OOM 排查", "container-oom", "Example Docs", "2025-10-16", "high",
        "docker-137", "neutral",
        "容器内存限制可通过 docker stats 与 cgroup memory.max 查看。OOM 排查要对比应用内存曲线与容器内存上限。",
        ["容器 OOM 排查可用 docker stats 与 cgroup memory.max 对比内存上限"]),
    doc("doc-037", "Nginx 502 Bad Gateway 原因分析", "nginx-502", "Example Docs", "2025-11-06", "high",
        "nginx-502", "supports",
        "Nginx 502 Bad Gateway 表示上游服务返回无效响应或无法连接，常见原因包括上游服务未启动、端口配置错误、上游超时。",
        ["Nginx 502 表示上游服务无法连接或返回无效响应",
         "502 常见原因是上游未启动、端口配置错误或超时"]),
    doc("doc-038", "Nginx 502 排查步骤", "nginx-502-steps", "Example Docs", "2025-10-22", "high",
        "nginx-502", "neutral",
        "排查 Nginx 502：检查 nginx error.log，确认 upstream 地址与端口，验证上游服务是否存活，并检查超时配置。",
        ["排查 502 要查看 nginx error.log、确认 upstream 地址端口并验证上游存活"]),
    doc("doc-039", "Connection refused 报错原因", "connection-refused", "Example Docs", "2025-09-15", "high",
        "connection-refused", "neutral",
        "Connection refused 通常表示目标端口没有进程监听，或被防火墙拒绝连接。",
        ["Connection refused 通常表示目标端口没有进程监听或被防火墙拒绝"]),
    doc("doc-040", "Connection refused 排查方法", "connection-refused-steps", "Example Docs", "2025-09-18", "high",
        "connection-refused", "neutral",
        "排查 Connection refused：用 ss -lntp 检查端口监听，确认服务绑定地址，检查防火墙与安全组规则。",
        ["排查 Connection refused 可用 ss -lntp 检查端口监听与防火墙规则"]),
    doc("doc-041", "DNS 解析失败原因", "dns-fail", "Example Docs", "2025-08-08", "high",
        "dns", "neutral",
        "DNS 解析失败常见原因：/etc/resolv.conf 配置错误、DNS 服务器不可达、本地缓存污染。",
        ["DNS 解析失败常见原因是 resolv.conf 配置错误或 DNS 服务器不可达"]),
    doc("doc-042", "DNS 排查：dig 与缓存", "dns-steps", "Example Docs", "2025-08-12", "high",
        "dns", "neutral",
        "排查 DNS 解析失败：使用 dig 或 nslookup 验证解析，检查 /etc/resolv.conf，清除 nscd 或 systemd-resolved 缓存。",
        ["排查 DNS 可用 dig 验证解析并检查 resolv.conf 与本地缓存"]),
    doc("doc-043", "CI 构建随机失败原因", "ci-flaky", "Example Docs", "2025-10-25", "high",
        "ci-flaky", "neutral",
        "CI 构建随机失败常见原因：测试并发竞争、缓存污染、外部依赖超时。CI flaky 需要通过重复运行与日志定位。",
        ["CI 构建随机失败常见原因是并发竞争、缓存污染与外部依赖超时"]),
    doc("doc-044", "CI 随机失败排查方法", "ci-flaky-steps", "Example Docs", "2025-10-28", "medium",
        "ci-flaky", "neutral",
        "排查 CI 随机失败：收集失败日志，固定随机种子，隔离并发测试，检查缓存键。",
        ["排查 CI 随机失败要收集日志、固定随机种子、隔离并发测试并检查缓存键"]),
    doc("doc-045", "应用内存持续增长与内存泄漏排查", "memory-leak", "Example Docs", "2025-09-22", "high",
        "memory-leak", "neutral",
        "应用内存持续增长常见于内存泄漏：排查堆快照、对象引用与缓存未淘汰。内存持续增长最终会触发 OOM。",
        ["内存持续增长常见原因是内存泄漏，需排查堆快照与未淘汰缓存"]),
    doc("doc-046", "内存泄漏排查与 OOM 定位", "memory-leak-steps", "Example Docs", "2025-09-25", "high",
        "memory-leak", "neutral",
        "内存泄漏排查可用 heap profile 对比不同时间点的堆占用，定位持续增长的对象类型，并检查连接与缓冲未释放。",
        ["内存泄漏排查可对比 heap profile 并检查连接与缓冲未释放"]),
    doc("doc-047", "Git 推送被拒绝 permission denied 排查", "git-permission", "Example Docs", "2025-07-20", "high",
        "git-push", "neutral",
        "Git 推送被拒绝（permission denied）常见原因：SSH 公钥未添加到账号、仓库权限不足、远端地址协议错误。",
        ["git push permission denied 常见原因是 SSH 公钥未添加或仓库权限不足"]),
    doc("doc-048", "Git 推送被拒绝排查步骤", "git-permission-steps", "Example Docs", "2025-07-22", "medium",
        "git-push", "neutral",
        "排查 git 推送被拒绝：用 ssh -T 测试认证，检查 remote 地址，确认账号对仓库有写权限。",
        ["排查 git 推送被拒绝要用 ssh -T 测试认证并确认仓库写权限"]),
]


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        for d in DOCS:
            fh.write(json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"wrote {len(DOCS)} docs -> {OUT}")


if __name__ == "__main__":
    main()