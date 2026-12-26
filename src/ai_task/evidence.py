"""Evidence pack generator: query rewriting, retrieval adapters, dedupe,
citable findings, conflicts and degradation notes.

The generator is deterministic and works fully offline against the fixture
corpus (``fixtures/corpus/*.jsonl``).  External retrieval is an opt-in adapter
configured in ``config/default.yaml`` (``external.enabled`` / ``external.url``)
and is never called in offline mode.  Nothing is cached: a pack is rebuilt from
the corpus on every call, which is what keeps ``reproduce`` honest.
"""

from __future__ import annotations

import ast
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
from .version import SCHEMA_VERSION, __version__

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
        "relevance": default.get("relevance") or {},
        "local_files": default.get("local_files") or {},
        "external": default.get("external") or {},
        "rewrites": rewrites,
    }


def rewrite_queries(query: str, rewrite_rules: dict) -> list[str]:
    """Return the original query plus one rewritten query (first matching rule)."""
    rules = (rewrite_rules or {}).get("rules") or []
    q_lower = query.lower()
    expansion = next(
        (str(rule["expansion"]) for rule in rules
         if rule.get("expansion") and any(t.lower() in q_lower for t in rule.get("triggers") or [])),
        None,
    )
    if not expansion:
        expansion = str((rewrite_rules or {}).get("default_expansion") or "overview")
    rewritten = f"{query} {expansion}".strip()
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
        req = urllib.request.Request(url, headers={"User-Agent": f"ai-task/{__version__}"})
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


class LocalFilesAdapter:
    """Retrieval over explicit local text files inside the repository root.

    Paths are repo-relative (or absolute paths inside the root) and every source
    gets a stable ``repo://<relpath>`` URI plus a sha256 of the file text, so a
    pack built from local files can still be rebuilt and compared offline.
    """

    name = "local_files"
    source_type = "local_file"
    SKIP_DIRS = frozenset({
        ".git", "__pycache__", ".venv", "venv", "node_modules",
        ".pytest_cache", ".mypy_cache", ".idea", ".vscode",
    })

    def __init__(
        self,
        root: os.PathLike | str,
        paths: list[str],
        max_file_bytes: int = 200000,
        max_files: int = 200,
        extensions: list[str] | None = None,
    ):
        self.root = Path(root).resolve()
        self.paths = [_normalize_local_pattern(self.root, p) for p in paths]
        self.max_file_bytes = int(max_file_bytes)
        self.max_files = int(max_files)
        self.extensions = {str(e).lower() for e in (extensions or [".md", ".txt", ".py", ".yaml", ".yml", ".json"])}
        self.skipped: list[str] = []
        self._files: list[tuple[str, str]] | None = None

    def _collect(self) -> list[tuple[str, str]]:
        if self._files is not None:
            return self._files
        files: list[tuple[str, str]] = []
        seen: set[Path] = set()
        for rel in self.paths:
            path = (self.root / rel).resolve()
            if not path.exists():
                raise AdapterError(f"local file path not found: {rel}")
            if path.is_file():
                candidates = [path]
            elif path.is_dir():
                candidates = sorted((p for p in path.rglob("*") if p.is_file()), key=lambda p: p.as_posix())
            else:
                raise AdapterError(f"local file path is neither file nor directory: {rel}")
            for candidate in candidates:
                resolved = candidate.resolve()
                try:
                    rel_file = resolved.relative_to(self.root).as_posix()
                except ValueError:
                    continue
                if resolved in seen:
                    continue
                if any(part in self.SKIP_DIRS or (part.startswith(".") and part not in (".", ".."))
                       for part in Path(rel_file).parts[:-1]):
                    continue
                if path.is_dir() and candidate.suffix.lower() not in self.extensions:
                    continue
                if len(files) >= self.max_files:
                    self.skipped.append(f"max_files={self.max_files} reached; remaining files ignored")
                    break
                try:
                    size = resolved.stat().st_size
                except OSError as exc:
                    self.skipped.append(f"{rel_file}: stat failed ({exc})")
                    continue
                if size > self.max_file_bytes:
                    self.skipped.append(f"{rel_file}: exceeds max_file_bytes={self.max_file_bytes}")
                    continue
                try:
                    text = resolved.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    self.skipped.append(f"{rel_file}: not readable as UTF-8 text")
                    continue
                if not text.strip():
                    continue
                seen.add(resolved)
                files.append((rel_file, text))
            if len(files) >= self.max_files:
                break
        files.sort(key=lambda item: item[0])
        self._files = files
        return files

    def search(self, query: str, top_k: int = 8) -> list[dict]:
        q_tokens = token_set(query)
        if not q_tokens:
            return []
        scored: list[tuple[int, str, str, set[str]]] = []
        for rel_file, text in self._collect():
            tokens = token_set(rel_file + "\n" + text)
            overlap = q_tokens & tokens
            if not overlap:
                continue
            title_overlap = q_tokens & token_set(rel_file)
            score = len(overlap) + 2 * len(title_overlap)
            scored.append((-score, rel_file, text, tokens))
        scored.sort(key=lambda item: (item[0], item[1]))
        results: list[dict] = []
        for neg_score, rel_file, text, _tokens in scored[:top_k]:
            results.append({
                "title": rel_file,
                "url": f"repo://{rel_file}",
                "publisher": "local file",
                "published_at": None,
                "credibility": "high",
                "text": text,
                "claims": _extract_claims(text, q_tokens, rel_file=rel_file),
                "topic": "local_file",
                "stance": "neutral",
                "score": -neg_score,
                "source_type": self.source_type,
            })
        return results


def _normalize_local_pattern(root: os.PathLike | str, raw: str) -> str:
    root = Path(root).resolve()
    text = str(raw).strip()
    if not text:
        raise AdapterError("local_files path is empty")
    path = Path(text)
    if path.is_absolute():
        try:
            rel = path.resolve().relative_to(root).as_posix()
        except ValueError as exc:
            raise AdapterError(f"local_files path is outside repo root: {raw}") from exc
    else:
        rel = Path(os.path.normpath(text)).as_posix()
    if rel in (".", "") or rel.startswith("../") or rel == "..":
        raise AdapterError(f"local_files path must stay inside repo root: {raw}")
    return rel


def _clean_claim_chunk(chunk: str) -> str:
    chunk = re.sub(r"\s+", " ", chunk).strip()
    if len(chunk) > 240:
        chunk = chunk[:239].rstrip() + "…"
    return chunk


def _extract_claims(text: str, q_tokens: set[str], limit: int = 2, rel_file: str = "") -> list[str]:
    """Pick up to ``limit`` query-relevant sentences from a local text file.

    Python files prefer docstrings/comments over raw code lines; markdown and
    other text files use content lines with headings/rules/code-ish arrays
    skipped.
    """
    focus = (q_tokens - GENERIC_INPUT_TOKENS) or q_tokens
    chunks: list[tuple[int, str]] = []
    if rel_file.lower().endswith(".py"):
        try:
            tree = ast.parse(text)
        except SyntaxError:
            tree = None
        if tree is not None:
            nodes: list[ast.AST] = [tree]
            nodes.extend(
                n for n in ast.walk(tree)
                if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            )
            seen_nodes: list[tuple[int, str]] = []
            for node in nodes:
                doc = ast.get_docstring(node, clean=True)
                if doc:
                    seen_nodes.append((int(getattr(node, "lineno", 0)), doc))
            for lineno, doc in sorted(seen_nodes, key=lambda item: item[0]):
                for part in re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+", doc):
                    part = _clean_claim_chunk(part)
                    if len(part) >= 8:
                        chunks.append((lineno, part))
            for lineno, raw_line in enumerate(text.splitlines(), 1):
                stripped = raw_line.strip()
                if stripped.startswith("#") and len(stripped) > 3:
                    comment = stripped.lstrip("#").strip()
                    if len(comment) >= 8:
                        chunks.append((lineno, _clean_claim_chunk(comment)))
    if not chunks:
        for lineno, raw in enumerate((text or "").splitlines()):
            line = raw.strip()
            if not line or line.startswith(("#", "```", "~~~", "<!--", "---", "===")):
                continue
            if re.fullmatch(r"[\s|:\-]+", line):
                continue
            if (line.count('"') >= 4 or line.count("'") >= 4) and "," in line:
                continue
            line = re.sub(r"^([-*+]|\d+[.)])\s+", "", line)
            line = re.sub(r"^>\s*", "", line)
            line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
            line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
            line = re.sub(r"`([^`]*)`", r"\1", line)
            for part in re.split(r"(?<=[。！？!?])\s*", line):
                part = _clean_claim_chunk(part)
                if len(part) >= 8:
                    chunks.append((lineno, part))
    if not chunks:
        return []
    scored = [(len(focus & token_set(chunk)), lineno, chunk) for lineno, chunk in chunks]
    ranked = sorted(scored, key=lambda item: (-item[0], item[1]))
    out: list[str] = []
    seen: set[str] = set()
    for _score, _lineno, chunk in ranked:
        if chunk in seen:
            continue
        seen.add(chunk)
        out.append(chunk)
        if len(out) >= limit:
            break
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


PRIMARY_INPUT_KEYS = ("topic", "repo", "symptom")


def _primary_input_text(task: dict, root: os.PathLike | str) -> str:
    """Return the value of the task's primary input field.

    Prefer the first required input declared by the task's template (topic /
    repo / symptom), falling back to well-known key names.  ``task.json`` stores
    ``inputs`` with sorted keys, so taking the first dict value would pick
    ``context`` (alphabetically before ``topic``) and measure relevance against
    the wrong field.
    """
    inputs = task.get("inputs") or {}
    if not inputs:
        return ""
    template_id = str(task.get("template_id") or "").strip()
    if template_id:
        template_path = Path(root) / "templates" / f"{template_id}.yaml"
        if template_path.is_file():
            try:
                template = miniyaml.load_file(template_path) or {}
                specs = template.get("inputs") or []
                for spec in specs:
                    name = spec.get("name") if isinstance(spec, dict) else spec
                    required = bool(spec.get("required", False)) if isinstance(spec, dict) else False
                    if required and name in inputs:
                        return str(inputs[name])
                for spec in specs:
                    name = spec.get("name") if isinstance(spec, dict) else spec
                    if name in inputs:
                        return str(inputs[name])
            except Exception:  # noqa: BLE001 - malformed template falls back below
                pass
    for key in PRIMARY_INPUT_KEYS:
        if key in inputs:
            return str(inputs[key])
    return str(next(iter(inputs.values())))


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build_evidence(
    task: dict,
    root: os.PathLike | str,
    offline: bool = True,
    generated_at: str | None = None,
    extra_adapters: list[Any] | None = None,
    local_files: list[str] | None = None,
) -> dict:
    """Build an evidence pack dict for ``task`` (see evidence.schema.json).

    When ``local_files`` (or ``local_files.paths`` in config) is non-empty, the
    fixture corpus is replaced by those repository files; otherwise the offline
    fixture corpus is used as before.
    """
    root = Path(root)
    cfg = load_config(root)
    rcfg = cfg["retrieval"]
    relcfg = cfg["relevance"]
    lfcfg = cfg["local_files"]
    top_k = int(rcfg.get("top_k", 8))
    max_sources = int(rcfg.get("max_sources", 8))
    max_findings = int(rcfg.get("max_findings", 8))
    min_primary_overlap = max(1, int(relcfg.get("min_primary_overlap", 2)))
    min_sources = max(0, int(relcfg.get("min_sources", 3)))
    corpus_dir = root / rcfg.get("corpus_dir", "fixtures/corpus")

    raw_local_paths: list[str] = []
    if local_files is not None:
        raw_local_paths = [str(p) for p in local_files if str(p).strip()]
    elif lfcfg.get("enabled", True) and lfcfg.get("paths"):
        raw_local_paths = [str(p) for p in (lfcfg.get("paths") or []) if str(p).strip()]

    query = str(task.get("goal", "")).strip()
    queries = rewrite_queries(query, cfg["rewrites"])
    now = generated_at or utc_now()

    adapters: list[Any] = []
    degradation: list[dict] = []
    docs: list[dict] = []
    local_patterns: list[str] = []
    if raw_local_paths:
        for p in raw_local_paths:
            try:
                local_patterns.append(_normalize_local_pattern(root, p))
            except AdapterError as exc:
                degradation.append({
                    "adapter": "local_files",
                    "status": "error",
                    "detail": f"{type(exc).__name__}: {exc}",
                })
        if local_patterns:
            adapters.append(LocalFilesAdapter(
                root,
                local_patterns,
                max_file_bytes=int(lfcfg.get("max_file_bytes", 200000)),
                max_files=int(lfcfg.get("max_files", 200)),
                extensions=lfcfg.get("extensions"),
            ))
    else:
        docs = load_corpus(corpus_dir)
        adapters.append(LocalCorpusAdapter(docs))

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
        for note in getattr(adapter, "skipped", []) or []:
            degradation.append({"adapter": adapter.name, "status": "skipped", "detail": str(note)})
    # Deduplicate identical degradation notes (e.g. adapter error repeated per query).
    seen_deg: set[tuple[str, str, str]] = set()
    deduped_degradation: list[dict] = []
    for d in degradation:
        key = (str(d.get("adapter")), str(d.get("status")), str(d.get("detail")))
        if key in seen_deg:
            continue
        seen_deg.add(key)
        deduped_degradation.append(d)
    degradation = deduped_degradation

    # Relevance gate ----------------------------------------------------------
    # Strong relevance is measured against the primary input value (topic / repo
    # / symptom): the result must overlap at least ``min_primary_overlap``
    # non-generic input tokens (or all of them when fewer exist). Single-keyword
    # matches no longer pass on their own. If fewer than ``min_sources`` strong
    # candidates remain, the top weak candidates that still share at least one
    # non-generic input token may be used to fill the floor; that fallback is
    # recorded in ``unresolved`` instead of being silent.
    all_query_tokens = token_set(" ".join(queries))
    input_values = [str(v) for v in (task.get("inputs") or {}).values() if v is not None]
    input_text = " ".join(input_values)
    raw_input_tokens = token_set(input_text)
    input_tokens = raw_input_tokens - GENERIC_INPUT_TOKENS
    primary_text = _primary_input_text(task, root)
    primary_tokens = token_set(primary_text) - GENERIC_INPUT_TOKENS
    if not primary_tokens:
        primary_tokens = set(input_tokens)
    gate_active = bool(primary_tokens)
    required_overlap = min(min_primary_overlap, len(primary_tokens)) if gate_active else 0

    unique: dict[str, dict] = {}
    duplicates = 0
    for adapter_name, _q, r in raw:
        key = normalize_url(str(r.get("url", ""))) or sha256_text(str(r.get("text", "")))[:16]
        tokens = _result_tokens(r)
        input_overlap = len(input_tokens & tokens) if input_tokens else 0
        primary_overlap = len(primary_tokens & tokens) if gate_active else 0
        best_score = 2 * input_overlap + len(all_query_tokens & tokens)
        strong = (not gate_active) or (primary_overlap >= required_overlap)
        if key in unique:
            duplicates += 1
            entry = unique[key]
            if best_score > entry["_score"]:
                entry["_score"] = best_score
            entry["_strong"] = entry["_strong"] or strong
            entry["_primary_overlap"] = max(entry.get("_primary_overlap", 0), primary_overlap)
            entry["_input_overlap"] = max(entry.get("_input_overlap", 0), input_overlap)
            continue
        item = dict(r)
        item["_adapter"] = adapter_name
        item["_score"] = best_score
        item["_tokens"] = tokens
        item["_strong"] = strong
        item["_primary_overlap"] = primary_overlap
        item["_input_overlap"] = input_overlap
        unique[key] = item

    def _rank_key(it: dict) -> tuple:
        return (-it["_score"], normalize_url(str(it.get("url", ""))), str(it.get("title", "")))

    strong_items = sorted((it for it in unique.values() if it["_strong"]), key=_rank_key)
    weak_items = sorted(
        (it for it in unique.values() if not it["_strong"] and (not gate_active or it.get("_input_overlap", 0) >= 1)),
        key=_rank_key,
    )
    ranked = strong_items[:max_sources]
    weak_filled = 0
    if gate_active and len(ranked) < min_sources:
        need = max(0, min(min_sources, max_sources) - len(ranked))
        fill = weak_items[:need]
        ranked.extend(fill)
        weak_filled = len(fill)
    ranked = ranked[:max_sources]
    filtered_irrelevant = max(0, len(unique) - len(ranked))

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
    if gate_active and weak_filled:
        unresolved.append(
            f"相关性不足：仅 {len(strong_items)} 条强相关来源（主输入词重叠≥{required_overlap}），"
            f"已用 {weak_filled} 条低相关候选补齐至 {len(ranked)} 条"
        )
    elif gate_active and len(ranked) < min_sources:
        unresolved.append(f"相关性不足：仅找到 {len(ranked)} 条来源（目标至少 {min_sources} 条）")
    for c in conflicts:
        unresolved.append(f"冲突未解决: {c['topic']}")
    for d in degradation:
        unresolved.append(f"{d['adapter']} 未提供结果（{d['status']}）")
    if offline:
        if raw_local_paths:
            unresolved.append("离线模式：结论仅基于本地文件，未覆盖互联网最新信息")
        else:
            unresolved.append("离线模式：结论仅基于本地语料夹具，未覆盖互联网最新信息")

    cited = sum(1 for f in findings if f.get("citations"))
    coverage = round(cited / len(findings), 4) if findings else 0.0

    config_material = {
        "offline": bool(offline),
        "top_k": top_k,
        "max_sources": max_sources,
        "max_findings": max_findings,
        "relevance": {"min_primary_overlap": min_primary_overlap, "min_sources": min_sources},
        "corpus_docs": [str(d["doc_id"]) for d in docs],
        "rewrite_rules": cfg["rewrites"],
        "adapters": [getattr(a, "name", type(a).__name__) for a in adapters],
    }
    if local_patterns:
        config_material["local_files"] = local_patterns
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
            "filtered_irrelevant": filtered_irrelevant,
            "deduplicated": duplicates,
            "findings": len(findings),
            "sources": len(sources),
            "citation_coverage": coverage,
            "retrieval_calls": retrieval_calls,
        },
    }
    if local_patterns:
        pack["retrieval"] = {"local_files": local_patterns}
    return pack


# ---------------------------------------------------------------------------
# Validation + rendering
# ---------------------------------------------------------------------------

_CITATION_REF_RE = re.compile(r"\[(src-\d{3,})\]")


def check_output_citations(output_text: str, pack: dict) -> tuple[bool, str]:
    """Check that an external (AI/human) output cites only known evidence sources.

    Returns ``(ok, detail)``; every inline ``[src-xxx]`` must exist in the
    stored pack and at least one citation is required.
    """
    known = {s["id"] for s in (pack.get("sources") or [])}
    refs = _CITATION_REF_RE.findall(output_text or "")
    if not refs:
        return False, "no inline [src-xxx] citation found in output.md"
    unknown = sorted({r for r in refs if r not in known})
    if unknown:
        return False, "unknown citation(s): " + ", ".join(unknown)
    return True, f"{len(refs)} inline citation(s) resolve to stored evidence"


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