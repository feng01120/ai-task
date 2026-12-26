"""Shared utilities: deterministic JSON, hashing, paths, time, tokens."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


# ---------------------------------------------------------------------------
# Time
# ---------------------------------------------------------------------------

def utc_now() -> str:
    """Return the current UTC time in ISO 8601 format with a trailing Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# JSON / hashing
# ---------------------------------------------------------------------------

def canonical_json(obj: Any) -> str:
    """Stable, compact JSON serialization (sorted keys, UTF-8 preserved)."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def sha256_file(path: os.PathLike | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: os.PathLike | str, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    atomic_write_text(path, text)


def write_text(path: os.PathLike | str, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, text)


def atomic_write_text(path: os.PathLike | str, text: str) -> None:
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def read_json(path: os.PathLike | str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_text(path: os.PathLike | str) -> str:
    return Path(path).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Normalisation for reproducibility comparisons
# ---------------------------------------------------------------------------

VOLATILE_TIME_KEYS = {
    "generated_at",
    "retrieved_at",
    "created_at",
    "updated_at",
    "completed_at",
    "started_at",
    "timestamp",
    "at",
    "duration_ms",
    "execution_time_utc",
}


def strip_volatile(obj: Any, extra_keys: Iterable[str] = ()) -> Any:
    """Return a deep copy with volatile time fields removed.

    Used by `reproduce` to compare two artifacts whose only legitimate
    difference is the wall-clock time at which they were produced.
    """
    drop = VOLATILE_TIME_KEYS | set(extra_keys)

    def _walk(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: _walk(v) for k, v in value.items() if k not in drop}
        if isinstance(value, list):
            return [_walk(v) for v in value]
        return value

    return _walk(obj)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def find_repo_root(start: os.PathLike | str | None = None) -> Path:
    """Locate the ai-task data root (the directory holding schemas/ and templates/).

    Resolution order:
      1. ``$AI_TASK_HOME`` if set;
      2. walk upward from ``start`` (default: current working directory).
    """
    env = os.environ.get("AI_TASK_HOME")
    if env:
        p = Path(env).resolve()
        if _is_repo_root(p):
            return p
        raise FileNotFoundError(
            f"AI_TASK_HOME={env!r} does not look like an ai-task root "
            "(expected schemas/task.schema.json and templates/index.yaml)"
        )
    cur = Path(start or os.getcwd()).resolve()
    for candidate in (cur, *cur.parents):
        if _is_repo_root(candidate):
            return candidate
    raise FileNotFoundError(
        "Cannot locate an ai-task root (schemas/task.schema.json + templates/index.yaml). "
        "Run from inside the repository, or set AI_TASK_HOME."
    )


def _is_repo_root(p: Path) -> bool:
    return (p / "schemas" / "task.schema.json").is_file() and (p / "templates" / "index.yaml").is_file()


def rel_posix(path: os.PathLike | str, root: os.PathLike | str) -> str:
    """Best-effort POSIX path relative to root (falls back to the bare name)."""
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except Exception:
        return Path(path).name


# ---------------------------------------------------------------------------
# Identifiers
# ---------------------------------------------------------------------------

_ID_SAFE = re.compile(r"[^a-z0-9-]+")


def slugify(text: str, max_len: int = 40) -> str:
    s = _ID_SAFE.sub("-", text.lower()).strip("-")
    s = re.sub(r"-+", "-", s)
    return s[:max_len].strip("-") or "item"


def make_id(prefix: str, seed: Any, length: int = 8) -> str:
    digest = hash_obj(seed)[:length]
    return f"{prefix}-{digest}"


# ---------------------------------------------------------------------------
# Tokenisation (English words + CJK bigrams) used by retrieval and routing
# ---------------------------------------------------------------------------

_ASCII_WORD = re.compile(r"[a-z0-9][a-z0-9.+_-]*")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "are", "be", "by", "at", "as", "it", "this", "that", "from",
    "如何", "怎么", "什么", "一个", "一下", "是否", "可以", "需要", "进行",
}


def tokenize(text: str) -> list[str]:
    """Tokenise mixed Chinese/English text deterministically.

    English: lower-cased words (length >= 2, stopwords removed).
    Chinese: overlapping bigrams (single characters are dropped).
    """
    text = (text or "").lower()
    tokens: list[str] = []
    for m in _ASCII_WORD.finditer(text):
        w = m.group(0).strip("._-")
        if len(w) >= 2 and w not in _STOPWORDS:
            tokens.append(w)
    for m in _CJK_RUN.finditer(text):
        run = m.group(0)
        for i in range(len(run) - 1):
            bg = run[i:i + 2]
            if bg not in _STOPWORDS:
                tokens.append(bg)
    return tokens


def token_set(text: str) -> set[str]:
    return set(tokenize(text))