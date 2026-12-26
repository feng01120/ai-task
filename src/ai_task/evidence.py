"""Evidence pack generator: query rewriting, retrieval adapters, dedupe,
citable findings, conflicts and degradation notes.

The generator is deterministic and works fully offline against the fixture
corpus (``fixtures/corpus/*.jsonl``).  External retrieval is an opt-in adapter
configured in ``config/default.yaml`` (``external.enabled`` / ``external.url``)
and is never called in offline mode.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import miniyaml
from .errors import AdapterError
from .schema import validate_named
from .util import (
    hash_obj,
    sha256_text,
    token_set,
    utc_now,
)
from .version import SCHEMA_VERSION

CREDIBILITY_VALUES = ("high", "medium", "low")

# Task-framing words that appear in almost every template goal/input (方案、对比、
# 结论、数据 ...).  They are ignored when deciding whether a retrieved document is
# relevant to the task's own inputs (see build_evidence); without this, a Redis
# doc matching "数据/方案" would count as evidence for a vector-database survey.
GENERIC_INPUT_TOKENS = frozenset({
    "方案", "对比", "选型", "调研", "结论", "证据", "来源", "问题", "数据", "据库",
    "检索", "查询", "项目", "代码", "改造", "计划", "步骤", "排查", "假设", "验证",
    "方法", "输出", "整理", "资料", "内容", "使用", "实现", "给出", "需要", "可以",
    "进行", "支持", "系统", "工具", "技术", "主题", "候选", "建议", "最佳", "实践",
    "overview", "best", "practice", "practices", "guide", "none",
})


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def load_config(root: os.PathLike | str) -> dict:
    root = Path(root)
    default = miniyaml.load_file(root / "config" / "default.yaml") or {}
    rewrites = miniyaml.load_file(root / "config" / "rewrites.yaml") or {}
    return {
        "retrieval": default.get("retrieval") or {},
        "external": default.get("external") or {},
        "cache": default.get("cache") or {},
        "rewrites": rewrites,
    }


def rewrite_queries(query: str, rewrite_rules: dict) -> list[str]:
    """Return the original query plus at least one rewritten query."""
    rules = (rewrite_rules or {}).get("rules") or []
    expansions: list[str] = []
    q_lower = query.lower()
    for rule in rules:
        triggers = rule.get("triggers") or []
        if any(t.lower() in q_lower for t in triggers):
            exp = rule.get("expansion")
            if exp:
                expansions.append(str(exp))
    if not expansions:
        default = (rewrite_rules or {}).get("default_expansion") or "overview"
        expansions = [str(default)]
    rewritten = f"{query} {expansions[0]}".strip()
    if rewritten == query:
        rewritten = f"{query} overview"
    return [query, rewritten]


# ---------------------------------------------------------------------------
# Corpus + search
# ---------------------------------------------------------------------------

CORPUS_REQUIRED = (
    "doc_id", "title", "url", "publisher", "published_at",
    "credibility", "topic", "stance", "text", "claims",
)


def load_corpus(corpus_dir: os.PathLike | str) -> list[dict]:
    corpus_dir = Path(corpus_dir)
    docs: list[dict] = []
    if not corpus_dir.is_dir():
        raise AdapterError(f"corpus directory not found: {corpus_dir}")
    for path in sorted(corpus_dir.glob("*.jsonl")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                doc = json.loads(line)
            except json.JSONDecodeError as exc:
                raise AdapterError(f"{path.name}:{lineno}: invalid JSON: {exc}") from exc
            for field in CORPUS_REQUIRED:
                if field not in doc:
                    raise AdapterError(f"{path.name}:{lineno}: missing field {field!r}")
            docs.append(doc)
    docs.sort(key=lambda d: str(d["doc_id"]))
    return docs


def _doc_tokens(doc: dict) -> set[str]:
    text = " ".join([
        str(doc.get("title", "")),
        str(doc.get("text", "")),
        " ".join(str(c) for c in (doc.get("claims") or [])),
    ])
    return token_set(text)


def search_docs(docs: list[dict], query: str, top_k: int = 8) -> list[dict]:
    """Keyword search over corpus docs. Returns docs annotated with ``_score``."""
    q_tokens = token_set(query)
    if not q_tokens:
        return []
    scored: list[tuple[int, str, dict]] = []
    for doc in docs:
        tokens = _doc_tokens(doc)
        overlap = q_tokens & tokens
        if not overlap:
            continue
        title_overlap = q_tokens & token_set(str(doc.get("title", "")))
        score = len(overlap) + 2 * len(title_overlap)
        scored.append((-score, str(doc["doc_id"]), doc))
    scored.sort(key=lambda t: (t[0], t[1]))
    result = []
    for rank, (neg_score, _doc_id, doc) in enumerate(scored[:top_k]):
        item = dict(doc)
        item["_score"] = -neg_score
        item["_rank"] = rank
        result.append(item)
    return result


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------

class LocalCorpusAdapter:
    """Offline retrieval over the local fixture corpus."""

    name = "local_corpus"
    source_type = "local_corpus"

    def __init__(self, docs: list[dict]):
        self.docs = docs

    def search(self, query: str, top_k: int = 8) -> list[dict]:
        results = []
        for doc in search_docs(self.docs, query, top_k):
            results.append({
                "title": doc["title"],
                "url": doc["url"],
                "publisher": doc["publisher"],
                "published_at": doc.get("published_at"),
                "credibility": doc.get("credibility", "medium"),
                "text": doc.get("text", ""),
                "claims": doc.get("claims") or [],
                "topic": doc.get("topic", ""),
                "stance": doc.get("stance", "neutral"),
                "score": doc.get("_score", 0),
                "source_type": self.source_type,
            })
        return results


class ExternalHttpAdapter:
    """Opt-in HTTP JSON adapter.

    Contract: GET <url>?q=<query>&top_k=<k> returns
    ``{"results": [{"title", "url", "publisher", "published_at", "credibility",
    "text", "claims": [...], "topic", "stance"}]}``.
    Failures are captured as degradation records by the caller.
    """

    name = "external_http"
    source_type = "external_http"

    def __init__(self, url: str, timeout: float = 5.0):
        self.url = url
        self.timeout = timeout

    def search(self, query: str, top_k: int = 8) -> list[dict]:
        sep = "&" if "?" in self.url else "?"
        url = f"{self.url}{sep}q={urllib.parse.quote(query)}&top_k={top_k}"
        req = urllib.request.Request(url, headers={"User-Agent": "ai-task/0.1"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 - configured by user
            payload = json.loads(resp.read().decode("utf-8"))
        results = payload.get("results") or []
        out = []
        for r in results[:top_k]:
            out.append({
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "publisher": r.get("publisher", ""),
                "published_at": r.get("published_at"),
                "credibility": r.get("credibility", "medium"),
                "text": r.get("text") or r.get("snippet") or "",
                "claims": r.get("claims") or [],
                "topic": r.get("topic", ""),
                "stance": r.get("stance", "neutral"),
                "score": 0,
                "source_type": self.source_type,
            })
        return out


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_url(url: str) -> str:
    return (url or "").strip().lower().rstrip("/")


def snippet(text: str, limit: int = 280) -> str:
    collapsed = re.sub(r"\s+", " ", text or "").strip()
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def first_sentence(text: str) -> str:
    parts = re.split(r"[。.!?！？\n]+", text or "")
    for part in parts:
        part = part.strip()
        if part:
            return part
    return ""


def _result_tokens(item: dict) -> set[str]:
    return token_set(" ".join([
        str(item.get("title", "")),
        str(item.get("text", "")),
        " ".join(str(c) for c in (item.get("claims") or [])),
    ]))


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build_evidence(
    task: dict,
    root: os.PathLike | str,
    offline: bool = True,
    generated_at: str | None = None,
    extra_adapters: list[Any] | None = None,
    use_cache: bool | None = None,
) -> dict:
    """Build an evidence pack dict for ``task`` (see evidence.schema.json)."""
    root = Path(root)
    cfg = load_config(root)
    rcfg = cfg["retrieval"]
    top_k = int(rcfg.get("top_k", 8))
    max_sources = int(rcfg.get("max_sources", 8))
    max_findings = int(rcfg.get("max_findings", 8))
    corpus_dir = root / rcfg.get("corpus_dir", "fixtures/corpus")

    docs = load_corpus(corpus_dir)
    query = str(task.get("goal", "")).strip()
    queries = rewrite_queries(query, cfg["rewrites"])
    now = generated_at or utc_now()

    adapters: list[Any] = [LocalCorpusAdapter(docs)]
    degradation: list[dict] = []

    ext = cfg.get("external") or {}
    if offline:
        degradation.append({
            "adapter": "external_http",
            "status": "skipped",
            "detail": "offline mode: external retrieval disabled",
        })
    elif ext.get("enabled") and ext.get("url"):
        adapters.append(ExternalHttpAdapter(str(ext["url"]), float(ext.get("timeout_seconds", 5))))
    else:
        degradation.append({
            "adapter": "external_http",
            "status": "disabled",
            "detail": "external.enabled is false or external.url is empty",
        })
    if extra_adapters:
        adapters.extend(extra_adapters)

    raw: list[tuple[str, str, dict]] = []
    retrieval_calls = 0
    for adapter in adapters:
        for q in queries:
            retrieval_calls += 1
            try:
                results = adapter.search(q, top_k) or []
                for r in results:
                    raw.append((adapter.name, q, r))
            except Exception as exc:  # noqa: BLE001 - every failure becomes a degradation record
                degradation.append({
                    "adapter": adapter.name,
                    "status": "error",
                    "detail": f"{type(exc).__name__}: {exc}",
                })

    # Deduplicate by normalised URL (falling back to text hash) -----------------
    all_query_tokens = token_set(" ".join(queries))
    # Relevance gate: a result must share at least one token with the task's own
    # input values (topic / symptom / repo ...), not merely with generic template
    # wording such as "对比" or "方案" that appears in almost every goal.  Without
    # this gate an off-corpus topic still "finds" unrelated documents and dresses
    # them up as evidence.
    input_text = " ".join(str(v) for v in (task.get("inputs") or {}).values() if v is not None)
    raw_input_tokens = token_set(input_text)
    input_tokens = raw_input_tokens - GENERIC_INPUT_TOKENS
    unique: dict[str, dict] = {}
    duplicates = 0
    _filtered_irrelevant = 0
    for adapter_name, _q, r in raw:
        key = normalize_url(str(r.get("url", ""))) or sha256_text(str(r.get("text", "")))[:16]
        tokens = _result_tokens(r)
        input_overlap = len(input_tokens & tokens) if input_tokens else 0
        if raw_input_tokens and input_overlap == 0:
            _filtered_irrelevant += 1
            continue
        best_score = 2 * input_overlap + len(all_query_tokens & tokens)
        if key in unique:
            duplicates += 1
            entry = unique[key]
            if best_score > entry["_score"]:
                entry["_score"] = best_score
            continue
        item = dict(r)
        item["_adapter"] = adapter_name
        item["_score"] = best_score
        item["_tokens"] = tokens
        unique[key] = item

    ranked = sorted(
        unique.values(),
        key=lambda it: (-it["_score"], normalize_url(str(it.get("url", ""))), str(it.get("title", ""))),
    )[:max_sources]

    sources: list[dict] = []
    for i, item in enumerate(ranked, 1):
        text = str(item.get("text", ""))
        sources.append({
            "id": f"src-{i:03d}",
            "title": str(item.get("title") or "(untitled)"),
            "url": str(item.get("url") or ""),
            "source_type": str(item.get("source_type") or item.get("_adapter") or "local_corpus"),
            "publisher": str(item.get("publisher") or ""),
            "published_at": item.get("published_at"),
            "retrieved_at": now,
            "credibility": item.get("credibility") if item.get("credibility") in CREDIBILITY_VALUES else "medium",
            "snippet": snippet(text),
            "hash": "sha256:" + sha256_text(text),
        })

    # Findings: claims from the top-ranked sources, each with a citation ------
    findings: list[dict] = []
    for src, item in zip(sources, ranked):
        claims = [str(c).strip() for c in (item.get("claims") or []) if str(c).strip()]
        if not claims:
            fs = first_sentence(str(item.get("text", "")))
            claims = [fs] if fs else []
        for claim in claims[:2]:
            if len(findings) >= max_findings:
                break
            findings.append({
                "id": f"f-{len(findings) + 1:03d}",
                "statement": claim,
                "citations": [src["id"]],
                "confidence": src["credibility"],
            })

    # Conflicts: same topic with opposing stances ------------------------------
    conflicts: list[dict] = []
    by_topic: dict[str, list[tuple[dict, dict]]] = {}
    for src, item in zip(sources, ranked):
        topic = str(item.get("topic") or "").strip()
        if not topic:
            continue
        by_topic.setdefault(topic, []).append((src, item))
    for topic in sorted(by_topic):
        entries = by_topic[topic]
        stances = {str(it.get("stance") or "neutral") for _, it in entries}
        if "supports" in stances and "opposes" in stances:
            conflicts.append({
                "topic": topic,
                "source_ids": [s["id"] for s, _ in entries],
                "note": f"来源对 {topic} 持相反立场，结论需人工裁定",
            })

    unresolved: list[str] = []
    if not findings:
        unresolved.append("未检索到可支持结论的证据")
    for c in conflicts:
        unresolved.append(f"冲突未解决: {c['topic']}")
    for d in degradation:
        unresolved.append(f"{d['adapter']} 未提供结果（{d['status']}）")
    if offline:
        unresolved.append("离线模式：结论仅基于本地语料夹具，未覆盖互联网最新信息")

    cited = sum(1 for f in findings if f.get("citations"))
    coverage = round(cited / len(findings), 4) if findings else 0.0

    config_material = {
        "offline": bool(offline),
        "top_k": top_k,
        "max_sources": max_sources,
        "max_findings": max_findings,
        "corpus_docs": [str(d["doc_id"]) for d in docs],
        "rewrite_rules": cfg["rewrites"],
        "adapters": [getattr(a, "name", type(a).__name__) for a in adapters],
    }
    config_hash = "sha256:" + hash_obj(config_material)[:16]
    evidence_id = "ev-" + hash_obj({
        "query": query,
        "hashes": [s["hash"] for s in sources],
        "findings": [(f["statement"], f["citations"]) for f in findings],
    })[:12]

    pack = {
        "schema_version": SCHEMA_VERSION,
        "evidence_id": evidence_id,
        "task_id": task.get("task_id"),
        "query": query,
        "rewritten_queries": queries,
        "generated_at": now,
        "config_hash": config_hash,
        "sources": sources,
        "findings": findings,
        "conflicts": conflicts,
        "unresolved": unresolved,
        "degradation": degradation,
        "stats": {
            "queries": len(queries),
            "raw_results": len(raw),
            "deduplicated": duplicates,
            "findings": len(findings),
            "sources": len(sources),
            "citation_coverage": coverage,
            "retrieval_calls": retrieval_calls,
        },
    }

    # Optional raw-source cache (key = query + config hash) --------------------
    cache_cfg = cfg.get("cache") or {}
    cache_on = bool(cache_cfg.get("enabled", False)) if use_cache is None else use_cache
    if cache_on:
        cache_dir = root / str(cache_cfg.get("dir", "evidence/cache"))
        cache_key = sha256_text(f"{query}|{config_hash}")
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{cache_key}.json").write_text(
            json.dumps({"cache_key": cache_key, "query": query, "config_hash": config_hash,
                        "generated_at": now, "evidence": pack}, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    return pack


# ---------------------------------------------------------------------------
# Validation + rendering
# ---------------------------------------------------------------------------

def validate_evidence(pack: dict, root: os.PathLike | str) -> list[str]:
    errors = validate_named(pack, root, "evidence")
    if errors:
        return errors
    source_ids = [s["id"] for s in pack["sources"]]
    if len(set(source_ids)) != len(source_ids):
        errors.append("evidence: duplicate source ids")
    known = set(source_ids)
    cited = 0
    for f in pack["findings"]:
        refs = f.get("citations") or []
        if not refs:
            errors.append(f"evidence: finding {f.get('id')} has no citation")
        for ref in refs:
            if ref not in known:
                errors.append(f"evidence: finding {f.get('id')} cites unknown source {ref!r}")
        if refs and all(r in known for r in refs):
            cited += 1
    coverage = round(cited / len(pack["findings"]), 4) if pack["findings"] else 0.0
    if pack.get("stats", {}).get("citation_coverage") != coverage:
        errors.append(
            f"evidence: stats.citation_coverage={pack.get('stats', {}).get('citation_coverage')} "
            f"does not match computed {coverage}"
        )
    for s in pack["sources"]:
        if not str(s.get("url", "")).strip():
            errors.append(f"evidence: source {s.get('id')} has an empty url")
    return errors


def render_evidence_md(pack: dict) -> str:
    def esc(text: Any) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ")

    lines: list[str] = []
    lines.append(f"# Evidence Pack — {pack['query']}")
    lines.append("")
    lines.append(f"- evidence_id: `{pack['evidence_id']}`")
    lines.append(f"- generated_at: {pack['generated_at']}")
    lines.append(f"- config_hash: `{pack['config_hash']}`")
    lines.append("")
    lines.append("## 查询")
    lines.append(f"- 原查询: {pack['query']}")
    for q in pack.get("rewritten_queries", [])[1:]:
        lines.append(f"- 改写查询: {q}")
    lines.append("")
    lines.append("## 来源")
    lines.append("")
    lines.append("| id | 标题 | 发布方 | 时间 | 可信度 | 链接 |")
    lines.append("|---|---|---|---|---|---|")
    for s in pack["sources"]:
        lines.append(
            f"| {s['id']} | {esc(s['title'])} | {esc(s.get('publisher', ''))} | "
            f"{esc(s.get('published_at') or '')} | {s['credibility']} | {esc(s['url'])} |"
        )
    lines.append("")
    lines.append("## 关键结论")
    lines.append("")
    if pack["findings"]:
        for f in pack["findings"]:
            cites = ", ".join(f"[{c}]" for c in f["citations"])
            lines.append(f"- **{f['id']}** ({f['confidence']}) {f['statement']} {cites}")
    else:
        lines.append("- (无)")
    lines.append("")
    lines.append("## 冲突")
    lines.append("")
    if pack["conflicts"]:
        for c in pack["conflicts"]:
            lines.append(f"- {c['topic']}: {', '.join(c['source_ids'])} — {c['note']}")
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 未解决问题")
    lines.append("")
    if pack["unresolved"]:
        lines.extend(f"- {u}" for u in pack["unresolved"])
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 降级说明")
    lines.append("")
    if pack["degradation"]:
        for d in pack["degradation"]:
            lines.append(f"- {d['adapter']} — {d['status']}: {d['detail']}")
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 统计")
    lines.append("")
    for key, value in pack["stats"].items():
        lines.append(f"- {key}: {value}")
    lines.append("")
    return "\n".join(lines)