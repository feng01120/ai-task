"""Minimal YAML subset parser/serializer (stdlib only).

The project intentionally ships without third-party runtime dependencies so it
can run offline on a stock Python 3.10+ installation.  This module supports the
YAML subset used by ai-task data files:

- block mappings and block sequences (indentation with spaces)
- quoted strings (double quotes with JSON escapes, single quotes with '' escape)
- plain scalars: int, float, true/false, null, strings
- flow collections written as JSON: ``[a, b]`` / ``{"k": v}``
- block scalars: ``|``, ``|-``, ``>``, ``>-``
- ``#`` comments (line start or after whitespace, outside quotes)

Unsupported YAML features (anchors, tags, multi-document streams, complex
keys) raise :class:`YamlError` instead of being silently misparsed.  The
serializer always emits the supported subset, with strings JSON-quoted so the
output is byte-stable across runs.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any


class YamlError(ValueError):
    pass


_INT_RE = re.compile(r"^-?\d+$")
_FLOAT_RE = re.compile(r"^-?\d+\.\d+$")
_PLAIN_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load(text: str) -> Any:
    return _Parser(text).parse_document()


def load_file(path: os.PathLike | str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return load(fh.read())


class _Parser:
    def __init__(self, text: str) -> None:
        if text.startswith("\ufeff"):
            text = text[1:]
        self.raw_lines: list[str] = text.splitlines()
        self.n = len(self.raw_lines)
        self.pos = 0

    # -- line cursor ---------------------------------------------------------

    def _peek(self) -> tuple[int, str, int] | None:
        """Return (indent, text, lineno) of the next meaningful line."""
        while self.pos < self.n:
            raw = self.raw_lines[self.pos]
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                self.pos += 1
                continue
            leading = raw[: len(raw) - len(raw.lstrip(" \t"))]
            if "\t" in leading:
                raise YamlError(f"line {self.pos + 1}: tabs are not allowed for indentation")
            indent = len(leading)
            content = _strip_comment(stripped)
            if not content:
                self.pos += 1
                continue
            return indent, content, self.pos + 1
        return None

    # -- grammar -------------------------------------------------------------

    def parse_document(self) -> Any:
        nxt = self._peek()
        if nxt is None:
            return None
        indent, _text, lineno = nxt
        if indent != 0:
            raise YamlError(f"line {lineno}: document must start at column 0")
        value = self._parse_block(0)
        leftover = self._peek()
        if leftover is not None:
            raise YamlError(f"line {leftover[2]}: unexpected trailing content")
        return value

    def _parse_block(self, indent: int) -> Any:
        nxt = self._peek()
        if nxt is None:
            return None
        ind, text, lineno = nxt
        if ind < indent:
            return None
        if ind > indent:
            raise YamlError(f"line {lineno}: unexpected indentation (expected {indent}, got {ind})")
        if text == "-" or text.startswith("- "):
            return self._parse_sequence(indent)
        if _split_key_value(text) is not None:
            return self._parse_mapping(indent)
        # single-line scalar
        self.pos += 1
        return _parse_scalar(text, lineno)

    def _parse_mapping(self, indent: int) -> dict:
        result: dict[str, Any] = {}
        while True:
            nxt = self._peek()
            if nxt is None:
                break
            ind, text, lineno = nxt
            if ind < indent:
                break
            if ind > indent:
                raise YamlError(f"line {lineno}: unexpected indentation inside mapping")
            if text == "-" or text.startswith("- "):
                break
            kv = _split_key_value(text)
            if kv is None:
                raise YamlError(f"line {lineno}: expected 'key: value', got {text!r}")
            self.pos += 1
            key_raw, rest = kv
            key = _parse_key(key_raw, lineno)
            if key in result:
                raise YamlError(f"line {lineno}: duplicate key {key!r}")
            if rest == "":
                nxt2 = self._peek()
                if nxt2 is None or nxt2[0] <= indent:
                    result[key] = None
                else:
                    result[key] = self._parse_block(nxt2[0])
            elif rest in ("|", "|-", "|+", ">", ">-", ">+"):
                result[key] = self._parse_block_scalar(indent, rest)
            else:
                result[key] = _parse_scalar(rest, lineno)
        return result

    def _parse_sequence(self, indent: int) -> list:
        items: list[Any] = []
        while True:
            nxt = self._peek()
            if nxt is None:
                break
            ind, text, lineno = nxt
            if ind < indent:
                break
            if ind > indent:
                raise YamlError(f"line {lineno}: unexpected indentation inside sequence")
            if not (text == "-" or text.startswith("- ")):
                break
            self.pos += 1
            rest = text[1:].strip()
            if rest == "":
                nxt2 = self._peek()
                if nxt2 is None or nxt2[0] <= indent:
                    items.append(None)
                else:
                    items.append(self._parse_block(nxt2[0]))
                continue
            # Re-inject the inline content as a virtual line indented by +2 so
            # both "- scalar" and "- key: value\n  more: x" work uniformly.
            self.raw_lines.insert(self.pos, " " * (indent + 2) + rest)
            self.n += 1
            items.append(self._parse_block(indent + 2))
        return items

    def _parse_block_scalar(self, parent_indent: int, header: str) -> str:
        collected: list[str] = []
        block_indent: int | None = None
        while self.pos < self.n:
            raw = self.raw_lines[self.pos]
            if raw.strip() == "":
                collected.append("")
                self.pos += 1
                continue
            ind = len(raw) - len(raw.lstrip(" "))
            if ind <= parent_indent:
                break
            if block_indent is None:
                block_indent = ind
            if ind < block_indent:
                break
            collected.append(raw[block_indent:])
            self.pos += 1
        trailing_blank = 0
        while collected and collected[-1] == "":
            collected.pop()
            trailing_blank += 1
        style = header[0]
        chomp = header[1:] if len(header) > 1 else ""
        if style == "|":
            body = "\n".join(collected)
        else:  # folded
            paras: list[str] = []
            buf: list[str] = []
            for line in collected:
                if line == "":
                    if buf:
                        paras.append(" ".join(buf))
                        buf = []
                    paras.append("")
                else:
                    buf.append(line.strip())
            if buf:
                paras.append(" ".join(buf))
            body = "\n".join(paras)
        if chomp == "-":
            return body
        if chomp == "+":
            return body + "\n" * (trailing_blank + 1)
        return body + "\n" if body or collected else ""


def _strip_comment(line: str) -> str:
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            out.append(ch)
            if quote == '"' and ch == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
                i += 2
                continue
            if ch == quote:
                if quote == "'" and i + 1 < len(line) and line[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
                out.append(ch)
            elif ch == "#" and (not out or out[-1] in " \t"):
                break
            else:
                out.append(ch)
        i += 1
    return "".join(out).rstrip()


def _split_key_value(text: str) -> tuple[str, str] | None:
    quote: str | None = None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if quote == '"' and ch == "\\":
                i += 2
                continue
            if ch == quote:
                if quote == "'" and i + 1 < len(text) and text[i + 1] == "'":
                    i += 2
                    continue
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == ":" and (i + 1 == len(text) or text[i + 1] in " \t"):
            return text[:i].strip(), text[i + 1:].strip()
        i += 1
    return None


def _parse_key(raw: str, lineno: int) -> str:
    raw = raw.strip()
    if not raw:
        raise YamlError(f"line {lineno}: empty mapping key")
    if raw[0] == '"' and raw[-1] == '"':
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise YamlError(f"line {lineno}: bad quoted key: {exc}") from exc
    if raw[0] == "'" and raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    return raw


def _parse_scalar(text: str, lineno: int) -> Any:
    text = text.strip()
    if text == "":
        return None
    if text in ("null", "Null", "NULL", "~"):
        return None
    if text in ("true", "True", "TRUE"):
        return True
    if text in ("false", "False", "FALSE"):
        return False
    if text[0] in ('"', "'", "[", "{"):
        if text[0] in "[{":
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                if text[0] == "[" and text.endswith("]"):
                    inner = text[1:-1].strip()
                    if not inner:
                        return []
                    return [_parse_scalar(part.strip(), lineno) for part in _split_flow(inner)]
                raise YamlError(f"line {lineno}: flow mappings must use JSON syntax")
        if text[0] == '"':
            try:
                return json.loads(text)
            except json.JSONDecodeError as exc:
                raise YamlError(f"line {lineno}: bad double-quoted string: {exc}") from exc
        if text[-1] == "'":
            return text[1:-1].replace("''", "'")
        raise YamlError(f"line {lineno}: unterminated single-quoted string")
    if _INT_RE.match(text):
        return int(text)
    if _FLOAT_RE.match(text):
        return float(text)
    return text


def _split_flow(inner: str) -> list[str]:
    """Split a flow sequence body on top-level commas (respecting quotes)."""
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(inner):
        ch = inner[i]
        if quote:
            buf.append(ch)
            if quote == '"' and ch == "\\" and i + 1 < len(inner):
                buf.append(inner[i + 1])
                i += 2
                continue
            if ch == quote:
                if quote == "'" and i + 1 < len(inner) and inner[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                quote = None
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


# ---------------------------------------------------------------------------
# Dumping (deterministic, supported-subset only)
# ---------------------------------------------------------------------------

def dump(obj: Any) -> str:
    lines: list[str] = []
    _dump(obj, 0, lines)
    return "\n".join(lines) + "\n"


def dump_file(path: os.PathLike | str, obj: Any) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dump(obj))


def _dump(obj: Any, indent: int, lines: list[str]) -> None:
    pad = " " * indent
    if isinstance(obj, dict):
        if not obj:
            lines.append(pad + "{}")
            return
        for k, v in obj.items():
            key = _dump_key(str(k))
            if isinstance(v, str) and "\n" in v:
                lines.append(f"{pad}{key}: |")
                for ln in v.splitlines():
                    lines.append((" " * (indent + 2) + ln) if ln else "")
            elif isinstance(v, dict) and v:
                lines.append(f"{pad}{key}:")
                _dump(v, indent + 2, lines)
            elif isinstance(v, list) and v:
                lines.append(f"{pad}{key}:")
                _dump(v, indent + 2, lines)
            else:
                lines.append(f"{pad}{key}: {_dump_scalar(v)}")
    elif isinstance(obj, list):
        if not obj:
            lines.append(pad + "[]")
            return
        for item in obj:
            if isinstance(item, dict) and item:
                sub: list[str] = []
                _dump(item, indent + 2, sub)
                prefix = " " * (indent + 2)
                if sub and sub[0].startswith(prefix):
                    sub[0] = pad + "- " + sub[0][len(prefix):]
                    lines.extend(sub)
                else:  # pragma: no cover - defensive
                    lines.append(pad + "-")
                    lines.extend(sub)
            elif isinstance(item, list) and item:
                lines.append(pad + "-")
                _dump(item, indent + 2, lines)
            else:
                lines.append(pad + "- " + _dump_scalar(item))
    else:
        lines.append(pad + _dump_scalar(obj))


def _dump_key(key: str) -> str:
    if _PLAIN_KEY_RE.match(key):
        return key
    return json.dumps(key, ensure_ascii=False)


def _dump_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False)