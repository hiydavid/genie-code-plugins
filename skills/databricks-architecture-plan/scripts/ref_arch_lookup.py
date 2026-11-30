#!/usr/bin/env python3
"""Deterministic, strictly read-only CLI lookup for Databricks Reference Architectures.

Reads machine-readable YAML/JSON assets served by the Databricks Reference Architecture
Explorer (or a local directory mirror via --local-dir) and emits compact JSON or
Markdown summaries to stdout without writing any files.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover - exercised in environments without PyYAML
    yaml = None  # type: ignore[assignment]

DEFAULT_BASE_URL = (
    "https://databricks-industry-solutions.github.io/"
    "databricks-reference-architecture/app"
)
DEFAULT_CLOUD = "aws"
DEFAULT_FORMAT = "json"
DEFAULT_TIMEOUT = 15.0
DEFAULT_TOP = 5
MAX_INDUSTRIES = 2
MAX_IMPLEMENTATION_DOCS = 25
VALID_CLOUDS = ("aws", "azure", "gcp")
VALID_FORMATS = ("json", "markdown")
INDUSTRY_ID_RE = re.compile(r"^[a-z0-9_]+$")

STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "of",
        "on",
        "or",
        "the",
        "to",
        "with",
    }
)

EXIT_OK = 0
EXIT_INVALID_ARG = 2
EXIT_NOT_FOUND = 3
EXIT_NETWORK_ERROR = 4
EXIT_PARSE_ERROR = 5


@dataclass
class RefArchLookupError(Exception):
    """Structured error surfaced cleanly as JSON on stdout with a non-zero exit code."""

    code: str
    message: str
    exit_code: int = EXIT_INVALID_ARG
    hint: str | None = None
    details: dict[str, Any] | None = None

    def to_payload(self) -> dict[str, Any]:
        err: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
        }
        if self.hint:
            err["hint"] = self.hint
        if self.details:
            err.update(self.details)
        return {"ok": False, "error": err}


# ---------------------------------------------------------------------------
# Minimal pure-Python YAML fallback (used ONLY when PyYAML is not installed)
# ---------------------------------------------------------------------------


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if in_double and ch == "\\":
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line.rstrip()


def _split_flow_items(inner: str) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    in_single = False
    in_double = False
    escaped = False
    for ch in inner:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if in_double and ch == "\\":
            buf.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
                buf.append(ch)
            elif ch in "]}":
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                items.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _find_unquoted_colon(text: str) -> int:
    in_single = False
    in_double = False
    escaped = False
    depth = 0
    for idx, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if in_double and ch == "\\":
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth = max(0, depth - 1)
            elif ch == ":" and depth == 0:
                if idx + 1 == len(text) or text[idx + 1].isspace():
                    return idx
    return -1


def _parse_yaml_scalar(raw: str) -> Any:
    val = raw.strip()
    if not val:
        return None
    if val[0] in "&*":
        raise RefArchLookupError(
            code="parse_error",
            message="PyYAML is required to parse YAML anchors/aliases.",
            exit_code=EXIT_PARSE_ERROR,
            hint="Install PyYAML (e.g. `pip install pyyaml`) or run with a Python environment that includes `yaml`.",
        )
    if (val.startswith('"') and val.endswith('"')) and len(val) >= 2:
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return val[1:-1]
    if (val.startswith("'") and val.endswith("'")) and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_yaml_scalar(part) for part in _split_flow_items(inner)]
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, Any] = {}
        for part in _split_flow_items(inner):
            colon_idx = _find_unquoted_colon(part)
            if colon_idx == -1:
                raise RefArchLookupError(
                    code="parse_error",
                    message=f"Invalid inline mapping entry in YAML: {part!r}",
                    exit_code=EXIT_PARSE_ERROR,
                )
            k = str(_parse_yaml_scalar(part[:colon_idx]))
            v = _parse_yaml_scalar(part[colon_idx + 1 :])
            result[k] = v
        return result
    lower = val.lower()
    if lower in ("null", "~"):
        return None
    if lower == "true":
        return True
    if lower == "false":
        return False
    if re.fullmatch(r"[+-]?[0-9]+", val):
        return int(val)
    if re.fullmatch(r"[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", val):
        return float(val)
    return val


def _fallback_parse_yaml(text: str) -> Any:
    """Parse standard block/flow YAML when PyYAML is unavailable."""
    raw_lines = text.splitlines()
    entries: list[tuple[int, str, str]] = []
    for raw in raw_lines:
        stripped_comment = _strip_yaml_comment(raw)
        if not stripped_comment.strip():
            continue
        if stripped_comment.strip() in ("---", "..."):
            continue
        indent = len(stripped_comment) - len(stripped_comment.lstrip(" "))
        entries.append((indent, stripped_comment.lstrip(" "), raw))

    if not entries:
        return {}

    def read_block_scalar(start_idx: int, parent_indent: int, style: str) -> tuple[str, int]:
        # Collect raw lines from original text after start_idx's line by tracking entries.
        # Since entries omit blank lines, collect using line indents cleanly.
        lines: list[str] = []
        idx = start_idx
        block_indent: int | None = None
        while idx < len(entries):
            ind, _content, raw_line = entries[idx]
            if ind <= parent_indent:
                break
            if block_indent is None:
                block_indent = ind
            lines.append(raw_line[block_indent:] if len(raw_line) >= block_indent else "")
            idx += 1
        joined = "\n".join(lines) if style.startswith("|") else " ".join(
            part.strip() for part in lines
        )
        return joined, idx

    def parse_block(idx: int, min_indent: int) -> tuple[Any, int]:
        if idx >= len(entries):
            return None, idx
        first_indent, first_content, _ = entries[idx]
        if first_indent < min_indent:
            return None, idx
        if first_content == "-" or first_content.startswith("- "):
            return parse_seq(idx, first_indent)
        return parse_map(idx, first_indent)

    def parse_seq(idx: int, seq_indent: int) -> tuple[list[Any], int]:
        result: list[Any] = []
        while idx < len(entries):
            ind, content, _ = entries[idx]
            if ind < seq_indent:
                break
            if ind > seq_indent or not (content == "-" or content.startswith("- ")):
                break
            rest = content[1:].lstrip(" ")
            idx += 1
            if not rest:
                if idx < len(entries) and entries[idx][0] > seq_indent:
                    val, idx = parse_block(idx, seq_indent + 1)
                    result.append(val)
                else:
                    result.append(None)
                continue

            colon_idx = _find_unquoted_colon(rest)
            if colon_idx != -1:
                key_raw = rest[:colon_idx].strip()
                val_raw = rest[colon_idx + 1 :].strip()
                item_indent = seq_indent + 2
                item_map: dict[str, Any] = {}
                key = str(_parse_yaml_scalar(key_raw))
                if val_raw in ("|", "|-", "|+", ">", ">-", ">+"):
                    val, idx = read_block_scalar(idx, item_indent, val_raw)
                    item_map[key] = val
                elif val_raw:
                    item_map[key] = _parse_yaml_scalar(val_raw)
                else:
                    if idx < len(entries) and entries[idx][0] > item_indent:
                        val, idx = parse_block(idx, item_indent + 1)
                        item_map[key] = val
                    elif (
                        idx < len(entries)
                        and entries[idx][0] == item_indent
                        and (entries[idx][1] == "-" or entries[idx][1].startswith("- "))
                    ):
                        val, idx = parse_seq(idx, item_indent)
                        item_map[key] = val
                    else:
                        item_map[key] = None
                if idx < len(entries) and entries[idx][0] >= item_indent:
                    extra_map, idx = parse_map(idx, entries[idx][0])
                    item_map.update(extra_map)
                result.append(item_map)
            else:
                result.append(_parse_yaml_scalar(rest))
        return result, idx

    def parse_map(idx: int, map_indent: int) -> tuple[dict[str, Any], int]:
        result: dict[str, Any] = {}
        while idx < len(entries):
            ind, content, _ = entries[idx]
            if ind < map_indent:
                break
            if ind > map_indent:
                break
            if content == "-" or content.startswith("- "):
                break
            colon_idx = _find_unquoted_colon(content)
            if colon_idx == -1:
                raise RefArchLookupError(
                    code="parse_error",
                    message=f"Could not parse YAML line without PyYAML: {content!r}",
                    exit_code=EXIT_PARSE_ERROR,
                    hint="Install PyYAML (`pip install pyyaml`) for full YAML parsing.",
                )
            key_raw = content[:colon_idx].strip()
            val_raw = content[colon_idx + 1 :].strip()
            key = str(_parse_yaml_scalar(key_raw))
            idx += 1
            if val_raw in ("|", "|-", "|+", ">", ">-", ">+"):
                val, idx = read_block_scalar(idx, map_indent, val_raw)
                result[key] = val
            elif val_raw:
                result[key] = _parse_yaml_scalar(val_raw)
            else:
                if idx < len(entries) and entries[idx][0] > map_indent:
                    val, idx = parse_block(idx, map_indent + 1)
                    result[key] = val
                elif (
                    idx < len(entries)
                    and entries[idx][0] == map_indent
                    and (entries[idx][1] == "-" or entries[idx][1].startswith("- "))
                ):
                    val, idx = parse_seq(idx, map_indent)
                    result[key] = val
                else:
                    result[key] = None
        return result, idx

    parsed, _ = parse_block(0, 0)
    return parsed


def load_yaml_text(text: str, source_label: str) -> Any:
    """Parse YAML safely using PyYAML when installed, else deterministic stdlib fallback."""
    if yaml is not None:
        try:
            data = yaml.safe_load(text)
            return {} if data is None else data
        except Exception as exc:  # noqa: BLE001
            raise RefArchLookupError(
                code="parse_error",
                message=f"Failed to parse YAML from {source_label}: {exc}",
                exit_code=EXIT_PARSE_ERROR,
            ) from exc
    return _fallback_parse_yaml(text)


# ---------------------------------------------------------------------------
# Read-only data fetcher (remote HTTPS or --local-dir)
# ---------------------------------------------------------------------------


class AssetReader:
    """Strictly read-only asset reader for remote HTTP(S) or local directory fixtures."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        local_dir: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.local_root: Path | None = None

        if local_dir is not None:
            root = Path(local_dir).expanduser().resolve()
            if not root.exists() or not root.is_dir():
                raise RefArchLookupError(
                    code="invalid_argument",
                    message=f"Local directory does not exist or is not a directory: {local_dir}",
                    exit_code=EXIT_INVALID_ARG,
                )
            self.local_root = root
        else:
            parsed = urlparse(self.base_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise RefArchLookupError(
                    code="invalid_argument",
                    message=f"Invalid --base-url (must use http or https): {base_url}",
                    exit_code=EXIT_INVALID_ARG,
                )

    @property
    def origin(self) -> str:
        return "local" if self.local_root is not None else "remote"

    def _safe_local_path(self, rel_path: str) -> Path:
        assert self.local_root is not None
        candidate = (self.local_root / rel_path).resolve()
        try:
            candidate.relative_to(self.local_root)
        except ValueError as exc:
            raise RefArchLookupError(
                code="invalid_industry_id",
                message=f"Blocked path traversal attempt for path: {rel_path}",
                exit_code=EXIT_INVALID_ARG,
            ) from exc
        return candidate

    def read_text(self, rel_path: str, *, required: bool = True) -> str | None:
        clean_rel = rel_path.lstrip("/")
        if self.local_root is not None:
            path = self._safe_local_path(clean_rel)
            if not path.is_file():
                if not required:
                    return None
                raise RefArchLookupError(
                    code="not_found",
                    message=f"Asset not found in local directory: {clean_rel}",
                    exit_code=EXIT_NOT_FOUND,
                    details={"path": clean_rel},
                )
            try:
                return path.read_text(encoding="utf-8")
            except OSError as exc:
                raise RefArchLookupError(
                    code="io_error",
                    message=f"Unable to read local asset {clean_rel}: {exc}",
                    exit_code=EXIT_NETWORK_ERROR,
                ) from exc

        url = f"{self.base_url}/{clean_rel}"
        req = Request(
            url,
            headers={
                "User-Agent": "databricks-architecture-plan-ref-arch-lookup/1.0",
                "Accept": "application/json, application/yaml, text/yaml, text/plain, */*",
            },
        )
        try:
            with urlopen(req, timeout=self.timeout) as resp:  # noqa: S310
                charset = resp.headers.get_content_charset() or "utf-8"
                return resp.read().decode(charset, errors="replace")
        except HTTPError as exc:
            if exc.code == 404:
                if not required:
                    return None
                raise RefArchLookupError(
                    code="not_found",
                    message=f"Remote asset not found (HTTP 404): {url}",
                    exit_code=EXIT_NOT_FOUND,
                    details={"url": url, "http_status": 404},
                ) from exc
            raise RefArchLookupError(
                code="network_error",
                message=f"HTTP error {exc.code} while fetching {url}: {exc.reason}",
                exit_code=EXIT_NETWORK_ERROR,
                hint=(
                    "Outbound access may be restricted (for example, by Compliance Security "
                    "Profile or corporate proxy). Record Reference Architecture lookup as "
                    "unavailable in Unresolved or configure the arch-explorer MCP server."
                ),
                details={"url": url, "http_status": exc.code},
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", str(exc))
            raise RefArchLookupError(
                code="network_error",
                message=f"Network error while fetching {url}: {reason}",
                exit_code=EXIT_NETWORK_ERROR,
                hint=(
                    "Outbound internet access may be blocked (e.g. Compliance Security "
                    "Profile, firewall, or offline environment). Skip gracefully and note "
                    "the gap in Unresolved, or use --local-dir / arch-explorer MCP."
                ),
                details={"url": url, "reason": str(reason)},
            ) from exc

    def read_json(self, rel_path: str, *, required: bool = True) -> Any:
        text = self.read_text(rel_path, required=required)
        if text is None:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise RefArchLookupError(
                code="parse_error",
                message=f"Failed to parse JSON from {rel_path}: {exc}",
                exit_code=EXIT_PARSE_ERROR,
                details={"path": rel_path},
            ) from exc

    def read_yaml(self, rel_path: str, *, required: bool = True) -> Any:
        text = self.read_text(rel_path, required=required)
        if text is None:
            return None
        return load_yaml_text(text, rel_path)


# ---------------------------------------------------------------------------
# Normalization & matching helpers
# ---------------------------------------------------------------------------


def validate_industry_id(raw_id: str) -> str:
    """Strictly validate an industry ID against ^[a-z0-9_]+$ to prevent path traversal."""
    cleaned = raw_id.strip()
    if not cleaned or not INDUSTRY_ID_RE.fullmatch(cleaned):
        raise RefArchLookupError(
            code="invalid_industry_id",
            message=(
                f"Invalid industry ID {raw_id!r}. Industry IDs must match ^[a-z0-9_]+$ "
                "(lowercase letters, digits, and underscores only)."
            ),
            exit_code=EXIT_INVALID_ARG,
            hint="Use --list or --search <query> to find valid industry IDs.",
            details={"invalid_id": raw_id},
        )
    return cleaned


def parse_industry_args(raw_values: list[str]) -> list[str]:
    """Parse comma-separated or repeated --industry values (max 2 unique industries)."""
    ids: list[str] = []
    seen: set[str] = set()
    for raw_arg in raw_values:
        parts = raw_arg.split(",")
        for part in parts:
            validated = validate_industry_id(part)
            if validated not in seen:
                seen.add(validated)
                ids.append(validated)
    if not ids:
        raise RefArchLookupError(
            code="invalid_argument",
            message="At least one valid industry ID is required with --industry.",
            exit_code=EXIT_INVALID_ARG,
        )
    if len(ids) > MAX_INDUSTRIES:
        raise RefArchLookupError(
            code="too_many_industries",
            message=(
                f"At most {MAX_INDUSTRIES} adjacent industries may be inspected at once "
                f"(received {len(ids)}: {', '.join(ids)})."
            ),
            exit_code=EXIT_INVALID_ARG,
            hint="Select the single closest industry board, or up to 2 adjacent boards.",
            details={"requested_ids": ids, "max_allowed": MAX_INDUSTRIES},
        )
    return ids


def normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def tokenize(text: str, *, drop_stop_words: bool = True) -> list[str]:
    tokens = [tok for tok in normalize_text(text).split() if tok]
    if not drop_stop_words:
        return tokens
    filtered = [tok for tok in tokens if tok not in STOP_WORDS]
    return filtered or tokens


def trim_text(value: Any, max_len: int = 260) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    if not text:
        return None
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            if isinstance(item, str):
                cleaned = item.strip()
                if cleaned:
                    out.append(cleaned)
            elif isinstance(item, dict):
                label = item.get("name") or item.get("title") or item.get("label") or item.get("id")
                if label:
                    out.append(str(label).strip())
        return out
    return []


def normalize_manifest(raw: Any) -> list[dict[str, Any]]:
    """Normalize architectures/manifest.json regardless of list vs dict wrapper shape."""
    items: list[dict[str, Any]] = []
    if isinstance(raw, dict):
        for key in ("industries", "architectures", "boards", "items"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
        else:
            # Dict keyed by industry id
            for ind_id, meta in raw.items():
                if not isinstance(ind_id, str):
                    continue
                if isinstance(meta, dict):
                    items.append(
                        {
                            "id": str(meta.get("id") or ind_id),
                            "label": str(
                                meta.get("label")
                                or meta.get("name")
                                or meta.get("title")
                                or ind_id
                            ),
                            "built": bool(meta.get("built", True)),
                            "_extra_text": " ".join(
                                str(meta.get(k) or "")
                                for k in ("sector", "category", "description", "keywords")
                            ).strip(),
                        }
                    )
                else:
                    items.append(
                        {
                            "id": ind_id,
                            "label": str(meta) if meta else ind_id,
                            "built": True,
                            "_extra_text": "",
                        }
                    )
            return items

    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict):
                ind_id = str(entry.get("id") or entry.get("slug") or "").strip()
                if not ind_id:
                    continue
                label = str(
                    entry.get("label")
                    or entry.get("name")
                    or entry.get("title")
                    or ind_id
                ).strip()
                built = bool(entry.get("built", True))
                extra_parts: list[str] = []
                for field in ("sector", "category", "description"):
                    if entry.get(field):
                        extra_parts.append(str(entry[field]))
                for field in ("keywords", "aliases", "tags"):
                    extra_parts.extend(as_str_list(entry.get(field)))
                items.append(
                    {
                        "id": ind_id,
                        "label": label,
                        "built": built,
                        "_extra_text": " ".join(extra_parts).strip(),
                    }
                )
            elif isinstance(entry, str) and entry.strip():
                items.append(
                    {
                        "id": entry.strip(),
                        "label": entry.strip().replace("_", " ").title(),
                        "built": True,
                        "_extra_text": "",
                    }
                )
    return items


def normalize_aliases(
    raw: Any,
    known_ids: set[str],
    industry_corpora: dict[str, str] | None = None,
) -> dict[str, list[str]]:
    """Normalize resources/aliases.json into {industry_id: [alias, ...]}."""
    result: dict[str, list[str]] = {}
    if raw is None:
        return result

    def add(ind_id: str, values: list[str]) -> None:
        bucket = result.setdefault(ind_id, [])
        for val in values:
            cleaned = val.strip()
            if cleaned and cleaned not in bucket:
                bucket.append(cleaned)

    if isinstance(raw, dict):
        # Unwrap {"aliases": ...} if present and not an industry id
        if "aliases" in raw and "aliases" not in known_ids and len(raw) == 1:
            raw = raw["aliases"]

    if isinstance(raw, dict):
        for key, val in raw.items():
            if not isinstance(key, str):
                continue
            if key in known_ids:
                if isinstance(val, dict):
                    terms: list[str] = []
                    for subkey in ("aliases", "keywords", "synonyms", "terms"):
                        terms.extend(as_str_list(val.get(subkey)))
                    add(key, terms)
                else:
                    add(key, as_str_list(val))
            else:
                # Reverse mapping: alias -> industry_id or [industry_id, ...]
                targets = as_str_list(val)
                matched_targets = [t for t in targets if t in known_ids]
                if matched_targets:
                    for target in matched_targets:
                        add(target, [key])
                elif industry_corpora and isinstance(val, str):
                    canonical = normalize_text(val)
                    if canonical:
                        for industry_id, corpus in industry_corpora.items():
                            if f" {canonical} " in corpus:
                                add(industry_id, [key])
                elif isinstance(val, list) and all(isinstance(x, str) for x in val):
                    # Unknown id key with list of aliases; store anyway in case manifest is partial
                    add(key, val)
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            ind_id = entry.get("id") or entry.get("industry") or entry.get("industry_id")
            if isinstance(ind_id, str) and ind_id.strip():
                terms = []
                for field in ("aliases", "keywords", "synonyms", "alias", "term"):
                    terms.extend(as_str_list(entry.get(field)))
                add(ind_id.strip(), terms)
    return result


def _collect_search_text(raw: Any) -> str:
    chunks: list[str] = []
    ignored_keys = {"url", "urls", "link", "links", "citation_index", "citations"}

    def walk(value: Any, key: str | None = None) -> None:
        if key and key.lower() in ignored_keys:
            return
        if isinstance(value, str):
            chunks.append(value)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            for child_key, child_value in value.items():
                walk(child_value, str(child_key))

    walk(raw)
    normalized = normalize_text(" ".join(chunks))
    return f" {normalized} " if normalized else ""


def enrich_manifest_search_text(
    reader: AssetReader,
    manifest_items: list[dict[str, Any]],
) -> dict[str, str]:
    """Add board content to manifest search text without exposing raw board payloads."""

    def load_board(item: dict[str, Any]) -> tuple[str, str]:
        industry_id = str(item.get("id") or "")
        try:
            validate_industry_id(industry_id)
            board = reader.read_yaml(f"architectures/{industry_id}.yaml", required=False)
        except RefArchLookupError:
            return industry_id, ""
        return industry_id, _collect_search_text(board)

    loaded: dict[str, str] = {}
    if reader.origin == "remote":
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = {
                executor.submit(load_board, item): item
                for item in manifest_items
                if item.get("built", True)
            }
            for future in as_completed(futures):
                industry_id, corpus = future.result()
                loaded[industry_id] = corpus
    else:
        for item in manifest_items:
            if item.get("built", True):
                industry_id, corpus = load_board(item)
                loaded[industry_id] = corpus

    for item in manifest_items:
        corpus = loaded.get(item["id"], "")
        if corpus:
            item["_extra_text"] = " ".join(
                part for part in (item.get("_extra_text", ""), corpus) if part
            )
    return loaded


def score_industry_match(
    query: str,
    industry: dict[str, Any],
    aliases: list[str],
) -> tuple[float, list[str]]:
    """Deterministically score an industry against a search query."""
    norm_q = normalize_text(query)
    if not norm_q:
        return 0.0, []
    q_tokens = tokenize(query)

    ind_id = industry["id"]
    norm_id = normalize_text(ind_id)
    norm_label = normalize_text(industry["label"])
    norm_extra = normalize_text(industry.get("_extra_text", ""))
    norm_aliases = [normalize_text(a) for a in aliases if normalize_text(a)]

    score = 0.0
    reasons: list[str] = []

    # 1. Exact phrase matches
    if norm_q == norm_id or norm_q == ind_id.lower():
        score += 120.0
        reasons.append("exact_id")
    if norm_q == norm_label:
        score += 110.0
        reasons.append("exact_label")
    if norm_q in norm_aliases:
        score += 100.0
        reasons.append("exact_alias")

    # 2. Full query substring matches
    if norm_q != norm_id and norm_q in norm_id:
        score += 60.0
        reasons.append("id_substring")
    if norm_q != norm_label and norm_q in norm_label:
        score += 55.0
        reasons.append("label_substring")
    elif norm_label and len(norm_label) >= 4 and norm_label in norm_q:
        score += 45.0
        reasons.append("query_contains_label")

    for alias_raw, norm_a in zip(aliases, norm_aliases):
        if norm_q != norm_a and norm_q in norm_a:
            score += 50.0
            reasons.append(f"alias_substring:{alias_raw}")
            break
        if len(norm_a) >= 3 and norm_a in norm_q:
            score += 45.0
            reasons.append(f"query_contains_alias:{alias_raw}")
            break

    # 3. Token overlap scoring
    primary_tokens = set(tokenize(f"{ind_id} {industry['label']}"))
    alias_tokens = set()
    for a in norm_aliases:
        alias_tokens.update(tokenize(a))
    extra_tokens = set(tokenize(norm_extra)) if norm_extra else set()

    matched_q_tokens = 0
    for qt in q_tokens:
        if qt in primary_tokens:
            score += 25.0
            matched_q_tokens += 1
        elif qt in alias_tokens:
            score += 20.0
            matched_q_tokens += 1
        elif qt in extra_tokens:
            score += 12.0
            matched_q_tokens += 1
        elif len(qt) >= 3 and any(
            pt.startswith(qt) or qt.startswith(pt) for pt in primary_tokens if len(pt) >= 3
        ):
            score += 14.0
            matched_q_tokens += 1
        elif len(qt) >= 3 and any(
            at.startswith(qt) or qt.startswith(at) for at in alias_tokens if len(at) >= 3
        ):
            score += 11.0
            matched_q_tokens += 1
        elif len(qt) >= 4 and any(qt in pt or pt in qt for pt in primary_tokens if len(pt) >= 4):
            score += 8.0
            matched_q_tokens += 1

    if q_tokens and matched_q_tokens > 0:
        coverage = matched_q_tokens / len(q_tokens)
        score += round(15.0 * coverage, 2)
        reasons.append(f"token_coverage:{matched_q_tokens}/{len(q_tokens)}")

    # 4. Deterministic fuzzy fallback for typos (e.g. "retial_cpg")
    if score == 0.0:
        candidates = [norm_id, norm_label, *norm_aliases]
        best_ratio = max(
            (difflib.SequenceMatcher(None, norm_q, cand).ratio() for cand in candidates if cand),
            default=0.0,
        )
        if best_ratio >= 0.55:
            score = round(best_ratio * 25.0, 2)
            reasons.append(f"fuzzy:{best_ratio:.2f}")

    if score > 0.0 and industry.get("built"):
        score += 2.0

    return round(score, 2), reasons


def search_industries(
    query: str,
    manifest_items: list[dict[str, Any]],
    aliases_map: dict[str, list[str]],
    *,
    top: int = DEFAULT_TOP,
) -> list[dict[str, Any]]:
    ranked: list[tuple[float, bool, str, dict[str, Any], list[str]]] = []
    for item in manifest_items:
        ind_aliases = aliases_map.get(item["id"], [])
        score, reasons = score_industry_match(query, item, ind_aliases)
        if score > 0.0:
            ranked.append((score, bool(item["built"]), item["id"], item, reasons))

    ranked.sort(key=lambda row: (-row[0], not row[1], row[2]))

    results: list[dict[str, Any]] = []
    for score, built, ind_id, item, reasons in ranked[:top]:
        entry: dict[str, Any] = {
            "id": ind_id,
            "label": item["label"],
            "built": built,
            "score": score,
            "matched_on": reasons,
        }
        if aliases_map.get(ind_id):
            entry["aliases"] = aliases_map[ind_id][:6]
        results.append(entry)
    return results


# ---------------------------------------------------------------------------
# Industry blueprint & resources summarization
# ---------------------------------------------------------------------------


def _normalize_connectors(raw: Any) -> list[dict[str, Any]]:
    """Normalize resources/connectors.json into a list of connector records."""
    records: list[dict[str, Any]] = []
    if raw is None:
        return records

    def make_rec(cid: str, obj: Any) -> dict[str, Any]:
        if isinstance(obj, dict):
            name = str(
                obj.get("name")
                or obj.get("label")
                or obj.get("title")
                or obj.get("n")
                or cid
            ).strip()
            terms = [cid, name]
            for field in ("aliases", "keywords", "sources", "matches", "systems"):
                terms.extend(as_str_list(obj.get(field)))
            return {
                "id": str(obj.get("id") or cid).strip(),
                "name": name,
                "type": obj.get("type") or obj.get("category") or obj.get("ingestion_type"),
                "stage": obj.get("stage") or obj.get("status") or obj.get("maturity"),
                "url": obj.get("url") or obj.get("doc_url") or obj.get("docs"),
                "_regex": obj.get("reSrc"),
                "_regex_flags": obj.get("reFlags"),
                "_terms": [normalize_text(t) for t in terms if normalize_text(t)],
            }
        label = str(obj).strip() if obj else cid
        return {
            "id": cid,
            "name": label,
            "type": None,
            "stage": None,
            "url": None,
            "_terms": [normalize_text(t) for t in (cid, label) if normalize_text(t)],
        }

    if isinstance(raw, dict):
        for key in ("connectors", "items", "lakeflow_connect"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
        else:
            for key, val in raw.items():
                if isinstance(val, list):
                    for idx, item in enumerate(val):
                        if isinstance(item, dict):
                            cid = str(item.get("id") or item.get("name") or f"{key}_{idx}")
                            rec = make_rec(cid, item)
                            if not rec["type"]:
                                rec["type"] = key
                            records.append(rec)
                        elif isinstance(item, str):
                            rec = make_rec(normalize_text(item).replace(" ", "_"), item)
                            rec["type"] = key
                            records.append(rec)
                else:
                    records.append(make_rec(str(key), val))
            return records

    if isinstance(raw, list):
        for idx, item in enumerate(raw):
            if isinstance(item, dict):
                cid = str(item.get("id") or item.get("name") or f"connector_{idx}")
                records.append(make_rec(cid, item))
            elif isinstance(item, str):
                records.append(make_rec(normalize_text(item).replace(" ", "_"), item))
    return records


def _match_connectors_for_source(
    source_item: dict[str, Any],
    connectors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not connectors:
        return []
    explicit_refs: set[str] = set()
    for field in ("connector", "connector_id", "connectors", "lakeflow_connector", "ingestion"):
        for val in as_str_list(source_item.get(field)):
            norm = normalize_text(val)
            if norm:
                explicit_refs.add(norm)

    source_name = normalize_text(str(source_item.get("name") or ""))
    source_id = normalize_text(str(source_item.get("id") or ""))
    source_tokens = set(tokenize(f"{source_name} {source_id}"))

    matched: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for conn in connectors:
        cid = conn["id"]
        if cid in seen_ids:
            continue
        conn_terms = conn["_terms"]
        is_match = False
        regex_source = conn.get("_regex")
        if isinstance(regex_source, str) and regex_source and source_item.get("name"):
            flags = re.IGNORECASE if "i" in str(conn.get("_regex_flags") or "") else 0
            try:
                is_match = re.search(regex_source, str(source_item["name"]), flags) is not None
            except re.error:
                is_match = False
        if not is_match and explicit_refs and any(term in explicit_refs for term in conn_terms):
            is_match = True
        elif source_name and any(
            term == source_name
            or (len(term) >= 3 and term in source_name)
            or (len(source_name) >= 3 and source_name in term)
            for term in conn_terms
        ):
            is_match = True
        elif source_id and any(term == source_id for term in conn_terms):
            is_match = True
        elif source_tokens:
            for term in conn_terms:
                term_tokens = set(tokenize(term))
                if term_tokens and term_tokens.issubset(source_tokens) and len(term) >= 3:
                    is_match = True
                    break

        if is_match:
            seen_ids.add(cid)
            entry: dict[str, Any] = {"id": cid, "name": conn["name"]}
            if conn.get("type"):
                entry["type"] = conn["type"]
            if conn.get("stage"):
                entry["stage"] = conn["stage"]
            if conn.get("url"):
                entry["url"] = conn["url"]
            matched.append(entry)
    return matched


def _summarize_data_out(raw_data_out: Any) -> dict[str, Any] | None:
    if raw_data_out is None:
        return None
    if isinstance(raw_data_out, str):
        text = trim_text(raw_data_out, 180)
        return {"summary": text} if text else None
    if isinstance(raw_data_out, dict):
        summary: dict[str, Any] = {}
        for mode in ("batch", "stream", "streaming", "cdc", "realtime", "real_time"):
            val = raw_data_out.get(mode)
            if val is not None:
                norm_mode = "stream" if mode in ("streaming", "realtime", "real_time") else mode
                if isinstance(val, dict):
                    compact = {
                        k: v
                        for k, v in val.items()
                        if k in ("volume", "interval", "frequency", "format", "latency", "protocol")
                        and v is not None
                    }
                    summary[norm_mode] = compact or trim_text(json.dumps(val), 140)
                else:
                    summary[norm_mode] = trim_text(val, 140)
        if not summary:
            compact = {
                k: trim_text(v, 100)
                for k, v in raw_data_out.items()
                if k in ("mode", "volume", "interval", "frequency", "format", "latency")
                and v is not None
            }
            if compact:
                return compact
        return summary or None
    if isinstance(raw_data_out, list):
        summary = {}
        other: list[Any] = []
        for item in raw_data_out:
            if isinstance(item, dict):
                mode = str(item.get("mode") or item.get("type") or "").lower()
                compact = {
                    k: v
                    for k, v in item.items()
                    if k in ("volume", "interval", "frequency", "format", "latency", "protocol")
                    and v is not None
                }
                if mode in ("batch", "stream", "streaming", "cdc"):
                    norm_mode = "stream" if mode == "streaming" else mode
                    summary[norm_mode] = compact or trim_text(item.get("description"), 120)
                elif compact:
                    other.append(compact)
            elif isinstance(item, str) and item.strip():
                other.append(item.strip())
        if other:
            summary["details"] = other
        return summary or None
    return None


def _extract_sources(
    raw_sources: Any,
    connectors: list[dict[str, Any]],
) -> dict[str, Any]:
    flat_items: list[dict[str, Any]] = []

    def push_item(item: Any, default_category: str = "General") -> None:
        if isinstance(item, str) and item.strip():
            flat_items.append({"name": item.strip(), "category": default_category, "core": False})
            return
        if not isinstance(item, dict):
            return
        # Nested group format: {"category": "ERP", "tiles": [...]}
        nested_children = item.get("tiles") or item.get("items") or item.get("sources")
        if isinstance(nested_children, list) and not item.get("data_out"):
            cat = str(
                item.get("category") or item.get("group") or item.get("name") or default_category
            ).strip()
            for child in nested_children:
                push_item(child, default_category=cat)
            return

        name = str(
            item.get("name") or item.get("label") or item.get("title") or item.get("id") or ""
        ).strip()
        if not name:
            return
        category = str(
            item.get("category") or item.get("group") or item.get("type") or default_category
        ).strip()
        entry: dict[str, Any] = {
            "name": name,
            "category": category,
            "core": bool(item.get("core", False)),
        }
        if item.get("id"):
            entry["id"] = str(item["id"])
        if item.get("format"):
            entry["format"] = item["format"]
        data_out = _summarize_data_out(item.get("data_out"))
        if data_out:
            entry["data_out"] = data_out
        matched_conns = _match_connectors_for_source(item, connectors)
        if matched_conns:
            entry["connectors"] = matched_conns
        flat_items.append(entry)

    if isinstance(raw_sources, dict):
        for cat, val in raw_sources.items():
            if isinstance(val, list):
                for child in val:
                    push_item(child, default_category=str(cat))
            elif isinstance(val, dict):
                push_item(val, default_category=str(cat))
    elif isinstance(raw_sources, list):
        for item in raw_sources:
            push_item(item)

    grouped: dict[str, list[dict[str, Any]]] = {}
    core_tiles: list[str] = []
    all_connectors: dict[str, dict[str, Any]] = {}

    for item in flat_items:
        cat = item["category"]
        grouped.setdefault(cat, []).append(item)
        if item["core"]:
            core_tiles.append(item["name"])
        for conn in item.get("connectors", []):
            all_connectors[conn["id"]] = conn

    groups_out: list[dict[str, Any]] = []
    for cat, tiles in grouped.items():
        tiles_sorted = sorted(tiles, key=lambda t: (not t["core"], t["name"].lower()))
        groups_out.append(
            {
                "category": cat,
                "core_count": sum(1 for t in tiles_sorted if t["core"]),
                "tiles": tiles_sorted,
            }
        )

    return {
        "total_count": len(flat_items),
        "core_count": len(core_tiles),
        "core_tiles": core_tiles,
        "groups": groups_out,
        "matched_connectors": sorted(all_connectors.values(), key=lambda c: c["name"].lower()),
    }


def _extract_cloud_integrations(raw: Any, cloud: str) -> dict[str, Any]:
    available_clouds: list[str] = []
    items: list[dict[str, Any]] = []

    def add_item(entry: Any, group: str | None = None) -> None:
        if isinstance(entry, str) and entry.strip():
            items.append({"name": entry.strip(), **({"category": group} if group else {})})
            return
        if not isinstance(entry, dict):
            return
        nested = entry.get("tiles") or entry.get("items") or entry.get("integrations")
        if isinstance(nested, list):
            nested_group = str(entry.get("category") or entry.get("name") or group or "")
            for child in nested:
                add_item(child, nested_group or None)
            return
        compact = {
            k: v
            for k, v in {
                "name": entry.get("name") or entry.get("service") or entry.get("label"),
                "category": entry.get("category") or entry.get("role") or entry.get("type") or group,
                "description": trim_text(entry.get("description") or entry.get("summary"), 180),
            }.items()
            if v is not None
        }
        if compact:
            items.append(compact)

    if isinstance(raw, dict):
        cloud_keys = [k for k in VALID_CLOUDS if k in raw]
        if cloud_keys:
            available_clouds = cloud_keys
            selected = raw.get(cloud)
            if isinstance(selected, list):
                for entry in selected:
                    add_item(entry)
            elif isinstance(selected, dict):
                for role, svc in selected.items():
                    if isinstance(svc, dict):
                        items.append(
                            {
                                "category": str(role),
                                "name": str(svc.get("name") or svc.get("service") or role),
                                "description": trim_text(svc.get("description"), 180),
                            }
                        )
                    elif isinstance(svc, list):
                        items.append({"category": str(role), "services": as_str_list(svc)})
                    elif svc is not None:
                        items.append({"category": str(role), "name": str(svc)})
        else:
            # Dict keyed by integration role -> {aws: ..., azure: ..., gcp: ...}
            seen_clouds: set[str] = set()
            for role, val in raw.items():
                if isinstance(val, dict) and any(c in val for c in VALID_CLOUDS):
                    for c in VALID_CLOUDS:
                        if c in val:
                            seen_clouds.add(c)
                    if cloud in val:
                        items.append({"category": str(role), "service": val[cloud]})
                else:
                    items.append({"category": str(role), "service": val})
            available_clouds = [c for c in VALID_CLOUDS if c in seen_clouds]
    elif isinstance(raw, list):
        seen_clouds = set()
        for entry in raw:
            if isinstance(entry, str) and entry.strip():
                add_item(entry)
                continue
            if not isinstance(entry, dict):
                continue
            entry_cloud = str(entry.get("cloud") or "").lower()
            entry_clouds = [c.lower() for c in as_str_list(entry.get("clouds"))]
            if any(c in entry for c in VALID_CLOUDS):
                for c in VALID_CLOUDS:
                    if c in entry:
                        seen_clouds.add(c)
                if cloud in entry:
                    items.append(
                        {
                            k: v
                            for k, v in {
                                "category": entry.get("category") or entry.get("role") or entry.get("name"),
                                "service": entry.get(cloud),
                                "description": trim_text(entry.get("description"), 180),
                            }.items()
                            if v is not None
                        }
                    )
            elif entry_cloud:
                seen_clouds.add(entry_cloud)
                if entry_cloud == cloud:
                    items.append(
                        {
                            k: v
                            for k, v in {
                                "name": entry.get("name") or entry.get("service") or entry.get("label"),
                                "category": entry.get("category") or entry.get("role"),
                                "description": trim_text(entry.get("description"), 180),
                            }.items()
                            if v is not None
                        }
                    )
            elif entry_clouds:
                seen_clouds.update(entry_clouds)
                if cloud in entry_clouds:
                    items.append(
                        {
                            k: v
                            for k, v in {
                                "name": entry.get("name") or entry.get("service") or entry.get("label"),
                                "category": entry.get("category") or entry.get("role"),
                                "description": trim_text(entry.get("description"), 180),
                            }.items()
                            if v is not None
                        }
                    )
            else:
                add_item(entry)
        available_clouds = [c for c in VALID_CLOUDS if c in seen_clouds]

    return {
        "cloud": cloud,
        "available_clouds": available_clouds or [cloud],
        "items": items,
    }


def _extract_pipelines(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add_entry(item: Any, group: str | None = None) -> None:
        if isinstance(item, str) and item.strip():
            rec: dict[str, Any] = {"name": item.strip()}
            if group:
                rec["category"] = group
            out.append(rec)
            return
        if not isinstance(item, dict):
            return
        nested = item.get("tiles") or item.get("items") or item.get("pipelines")
        if isinstance(nested, list):
            nested_group = str(item.get("category") or item.get("name") or group or "")
            for child in nested:
                add_entry(child, nested_group or None)
            return
        name = item.get("name") or item.get("title") or item.get("label") or item.get("id")
        rec = {}
        if name:
            rec["name"] = str(name)
        cat = item.get("category") or item.get("type") or item.get("mode") or group
        if cat:
            rec["category"] = str(cat)
        desc = trim_text(item.get("description") or item.get("summary"), 220)
        if desc:
            rec["description"] = desc
        for list_key in ("components", "technologies", "products", "tools"):
            vals = as_str_list(item.get(list_key))
            if vals:
                rec["components"] = vals
                break
        if "components" not in rec and isinstance(item.get("uses"), list):
            components: list[str] = []
            for use in item["uses"]:
                if isinstance(use, list) and use and isinstance(use[0], str):
                    components.append(use[0])
                elif isinstance(use, dict):
                    components.extend(as_str_list(use.get("name") or use.get("component")))
            if components:
                rec["components"] = list(dict.fromkeys(components))
        if item.get("schedule") or item.get("cadence") or item.get("latency"):
            rec["cadence"] = item.get("schedule") or item.get("cadence") or item.get("latency")
        if rec:
            out.append(rec)

    if isinstance(raw, list):
        for item in raw:
            add_entry(item)
    elif isinstance(raw, dict):
        for key, val in raw.items():
            if isinstance(val, list):
                for child in val:
                    add_entry(child, group=str(key))
            elif isinstance(val, dict):
                add_entry(val, group=str(key))
            elif isinstance(val, str):
                add_entry(val, group=str(key))
    return out


def _extract_medallion(raw: Any) -> dict[str, Any]:
    layers: dict[str, Any] = {"Bronze": None, "Silver": None, "Gold": None}
    canonical_map = {"bronze": "Bronze", "silver": "Silver", "gold": "Gold"}

    def compact_layer(val: Any) -> Any:
        if val is None:
            return None
        if isinstance(val, str):
            return {"description": trim_text(val, 240)}
        if isinstance(val, list):
            items: list[Any] = []
            for entry in val:
                if isinstance(entry, str) and entry.strip():
                    items.append(entry.strip())
                elif isinstance(entry, dict):
                    compact = {
                        k: v
                        for k, v in {
                            "name": entry.get("name") or entry.get("table") or entry.get("title"),
                            "description": trim_text(entry.get("description"), 180),
                            "format": entry.get("format"),
                        }.items()
                        if v is not None
                    }
                    if compact:
                        items.append(compact)
            return {"items": items}
        if isinstance(val, dict):
            summary: dict[str, Any] = {}
            desc = trim_text(val.get("description") or val.get("summary") or val.get("purpose"), 240)
            if desc:
                summary["description"] = desc
            for key in ("tables", "entities", "datasets", "assets", "items", "models"):
                vals = as_str_list(val.get(key))
                if vals:
                    summary[key] = vals
            for key in ("transformations", "patterns", "quality_checks", "governance"):
                vals = as_str_list(val.get(key))
                if vals:
                    summary[key] = vals
            return summary or {k: trim_text(v, 140) for k, v in list(val.items())[:6]}
        return None

    if isinstance(raw, dict):
        for key, val in raw.items():
            canon = canonical_map.get(str(key).strip().lower(), str(key).strip())
            layers[canon] = compact_layer(val)
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            layer_name = str(entry.get("layer") or entry.get("stage") or entry.get("name") or "")
            canon = canonical_map.get(layer_name.strip().lower(), layer_name.strip())
            if canon:
                layers[canon] = compact_layer(entry)

    return {k: v for k, v in layers.items() if v is not None}


def _extract_consumers(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add_item(item: Any, group: str | None = None) -> None:
        if isinstance(item, str) and item.strip():
            rec: dict[str, Any] = {"name": item.strip()}
            if group:
                rec["category"] = group
            out.append(rec)
            return
        if not isinstance(item, dict):
            return
        nested = item.get("tiles") or item.get("items") or item.get("consumers")
        if isinstance(nested, list) and not item.get("description"):
            cat = str(item.get("category") or item.get("name") or group or "Consumers")
            for child in nested:
                add_item(child, group=cat)
            return
        name = item.get("name") or item.get("label") or item.get("title") or item.get("id")
        if not name:
            return
        rec = {"name": str(name)}
        cat = item.get("category") or item.get("type") or group
        if cat:
            rec["category"] = str(cat)
        if item.get("core"):
            rec["core"] = True
        desc = trim_text(item.get("description"), 200)
        if desc:
            rec["description"] = desc
        tools = (
            as_str_list(item.get("products"))
            or as_str_list(item.get("tools"))
            or as_str_list(item.get("components"))
        )
        if tools:
            rec["components"] = tools
        out.append(rec)

    if isinstance(raw, list):
        for item in raw:
            add_item(item)
    elif isinstance(raw, dict):
        for key, val in raw.items():
            if isinstance(val, list):
                for child in val:
                    add_item(child, group=str(key))
            elif isinstance(val, dict):
                add_item(val, group=str(key))
            elif isinstance(val, str):
                add_item(val, group=str(key))
    return out


def _extract_agent_usecases(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add_uc(item: Any, fallback_name: str | None = None) -> None:
        if isinstance(item, str) and item.strip():
            out.append({"name": item.strip()})
            return
        if not isinstance(item, dict):
            return
        nested = item.get("tiles") or item.get("items") or item.get("usecases")
        if isinstance(nested, list):
            for child in nested:
                add_uc(child)
            return
        name = (
            item.get("name")
            or item.get("title")
            or item.get("label")
            or fallback_name
            or item.get("id")
        )
        if not name:
            return
        rec: dict[str, Any] = {"name": str(name)}
        problem = trim_text(
            item.get("problem")
            or item.get("business_problem")
            or item.get("challenge")
            or item.get("pain_point")
            or item.get("description")
            or item.get("summary"),
            240,
        )
        if problem:
            rec["problem"] = problem
        components: list[str] = []
        for key in ("components", "databricks_components", "bricks", "tools", "stack", "architecture"):
            components.extend(as_str_list(item.get(key)))
        if components:
            rec["components"] = list(dict.fromkeys(components))
        kpis: list[str] = []
        for key in ("kpis", "metrics", "outcomes", "impact", "business_value"):
            kpis.extend(as_str_list(item.get(key)))
        if kpis:
            rec["kpis"] = list(dict.fromkeys(kpis))
        questions: list[str] = []
        for key in ("sample_questions", "questions", "example_questions", "prompts", "queries"):
            questions.extend(as_str_list(item.get(key)))
        if questions:
            rec["sample_questions"] = list(dict.fromkeys(questions))
        out.append(rec)

    if isinstance(raw, list):
        for item in raw:
            add_uc(item)
    elif isinstance(raw, dict):
        for key, val in raw.items():
            if isinstance(val, dict):
                add_uc(val, fallback_name=str(key))
            elif isinstance(val, list):
                for child in val:
                    add_uc(child)
    return out


def _match_accelerators(
    industry_id: str,
    industry_name: str,
    raw_accelerators: Any,
    yaml_accelerators: Any = None,
    usecase_terms: list[str] | None = None,
) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    norm_ind_id = normalize_text(industry_id)
    norm_ind_name = normalize_text(industry_name)
    normalized_usecases = {normalize_text(term) for term in (usecase_terms or []) if term}

    def add_acc(item: Any) -> None:
        if isinstance(item, str) and item.strip():
            key = item.strip().lower()
            if key not in seen_keys:
                seen_keys.add(key)
                matched.append({"name": item.strip()})
            return
        if not isinstance(item, dict):
            return
        name = str(
            item.get("name")
            or item.get("title")
            or item.get("label")
            or item.get("n")
            or item.get("id")
            or ""
        ).strip()
        if not name:
            return
        key = (str(item.get("url") or "") + "|" + name).lower()
        if key in seen_keys:
            return
        seen_keys.add(key)
        rec: dict[str, Any] = {"name": name}
        if item.get("url") or item.get("repo_url") or item.get("link") or item.get("u"):
            rec["url"] = (
                item.get("url") or item.get("repo_url") or item.get("link") or item.get("u")
            )
        desc = trim_text(
            item.get("description") or item.get("summary") or item.get("note"), 200
        )
        if desc:
            rec["description"] = desc
        tags = as_str_list(item.get("tags") or item.get("categories") or item.get("use_cases"))
        if tags:
            rec["tags"] = tags
        matched.append(rec)

    # First, any accelerators directly embedded in the industry YAML
    if isinstance(yaml_accelerators, list):
        for acc in yaml_accelerators:
            add_acc(acc)

    def item_matches_industry(item: dict[str, Any]) -> bool:
        ind_refs: list[str] = []
        for field in ("industries", "industry", "industry_ids", "verticals", "boards"):
            ind_refs.extend(as_str_list(item.get(field)))
        for ref in ind_refs:
            norm_ref = normalize_text(ref)
            if norm_ref in (norm_ind_id, norm_ind_name):
                return True
        return False

    if isinstance(raw_accelerators, dict):
        # Direct industry-keyed mapping?
        if industry_id in raw_accelerators:
            val = raw_accelerators[industry_id]
            if isinstance(val, list):
                for acc in val:
                    add_acc(acc)
            elif isinstance(val, dict):
                add_acc(val)
        else:
            wrapped = None
            for key in ("accelerators", "items", "solutions"):
                if isinstance(raw_accelerators.get(key), list):
                    wrapped = raw_accelerators[key]
                    break
            if wrapped is not None:
                for acc in wrapped:
                    if isinstance(acc, dict) and item_matches_industry(acc):
                        add_acc(acc)
            else:
                for key, val in raw_accelerators.items():
                    if normalize_text(str(key)) == norm_ind_id:
                        if isinstance(val, list):
                            for acc in val:
                                add_acc(acc)
                        elif isinstance(val, dict):
                            add_acc(val)
                    elif isinstance(val, dict) and item_matches_industry(val):
                        copy_val = dict(val)
                        copy_val.setdefault("id", key)
                        add_acc(copy_val)
                    elif isinstance(val, dict) and normalize_text(str(key)) in normalized_usecases:
                        copy_val = dict(val)
                        copy_val.setdefault("name", val.get("n") or key)
                        add_acc(copy_val)
    elif isinstance(raw_accelerators, list):
        for acc in raw_accelerators:
            if isinstance(acc, dict) and item_matches_industry(acc):
                add_acc(acc)

    return matched


def _collect_blueprint_text_corpus(summary_parts: dict[str, Any]) -> str:
    """Collect normalized lowercase text of all components referenced in a blueprint."""
    chunks: list[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, str):
            chunks.append(obj)
        elif isinstance(obj, list):
            for x in obj:
                walk(x)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("url", "viewer_url", "description"):
                    continue
                walk(v)

    walk(summary_parts)
    return " " + normalize_text(" ".join(chunks)) + " "


def _extract_stages(raw_stages: Any, cloud: str, blueprint_corpus: str) -> dict[str, Any]:
    """Normalize resources/stages.json and match architecture-relevant maturity flags."""
    records: list[dict[str, Any]] = []

    def add_record(feature: str, stage: str, notes: str | None = None) -> None:
        feat = feature.strip()
        stg = stage.strip()
        if not feat or not stg:
            return
        rec: dict[str, Any] = {"feature": feat, "stage": stg}
        if notes:
            rec["notes"] = trim_text(notes, 180)
        records.append(rec)

    known_stage_buckets = {"ga", "public preview", "private preview", "beta", "preview", "deprecated"}

    if isinstance(raw_stages, dict):
        products = raw_stages.get("products")
        if isinstance(products, dict):
            raw_stages = products

    if isinstance(raw_stages, dict):
        if any(str(k).lower() in known_stage_buckets for k in raw_stages) and all(
            isinstance(v, list) for v in raw_stages.values()
        ):
            # Dict keyed by stage -> [feature, ...]
            for stage_name, feats in raw_stages.items():
                for feat in feats:
                    if isinstance(feat, str):
                        add_record(feat, str(stage_name))
                    elif isinstance(feat, dict):
                        add_record(
                            str(feat.get("name") or feat.get("feature") or ""),
                            str(stage_name),
                            feat.get("notes"),
                        )
        else:
            wrapped = None
            for key in ("features", "stages", "items", "products"):
                if isinstance(raw_stages.get(key), list):
                    wrapped = raw_stages[key]
                    break
            if wrapped is not None:
                raw_stages = wrapped
            else:
                for feat_key, val in raw_stages.items():
                    if isinstance(val, str):
                        add_record(str(feat_key), val)
                    elif isinstance(val, dict):
                        stage_val = (
                            val.get(cloud)
                            or val.get("stage")
                            or val.get("status")
                            or val.get("maturity")
                        )
                        if isinstance(stage_val, dict):
                            stage_val = stage_val.get("stage") or stage_val.get("status")
                        if stage_val:
                            add_record(
                                str(val.get("name") or feat_key),
                                str(stage_val),
                                val.get("notes"),
                            )

    if isinstance(raw_stages, list):
        for item in raw_stages:
            if not isinstance(item, dict):
                continue
            feat = str(
                item.get("feature")
                or item.get("name")
                or item.get("component")
                or item.get("product")
                or item.get("id")
                or ""
            )
            clouds_map = item.get("clouds")
            stage_val = None
            if isinstance(clouds_map, dict) and cloud in clouds_map:
                stage_val = clouds_map[cloud]
            if stage_val is None:
                stage_val = (
                    item.get(cloud)
                    or item.get("stage")
                    or item.get("status")
                    or item.get("maturity")
                )
            if feat and stage_val:
                add_record(feat, str(stage_val), item.get("notes"))

    matched: list[dict[str, Any]] = []
    for rec in records:
        norm_feat = normalize_text(rec["feature"])
        if norm_feat and f" {norm_feat} " in blueprint_corpus:
            matched.append(rec)

    # If exact phrase match found nothing, allow multi-token match for longer feature names
    if not matched and records:
        for rec in records:
            feat_tokens = tokenize(rec["feature"])
            if len(feat_tokens) >= 2 and all(f" {t} " in blueprint_corpus for t in feat_tokens):
                matched.append(rec)

    non_ga_matched = [r for r in matched if r["stage"].lower() != "ga"]
    all_non_ga = [r for r in records if r["stage"].lower() != "ga"]

    counts: dict[str, int] = {}
    for rec in matched or records:
        counts[rec["stage"]] = counts.get(rec["stage"], 0) + 1

    return {
        "matched_features": matched[:30],
        "non_ga_flags": (non_ga_matched or all_non_ga)[:20],
        "stage_counts": counts,
    }


def _extract_region_availability(
    raw_regions: Any,
    cloud: str,
    region: str,
    blueprint_corpus: str,
) -> dict[str, Any]:
    """Extract compact cloud/region availability from resources/regions.json."""
    norm_req = normalize_text(region)
    req_lower = region.strip().lower()

    # Collect region entries for the requested cloud: {region_code: {"label": ..., "features": {feat: status}}}
    cloud_regions: dict[str, dict[str, Any]] = {}

    def record_region_feature(r_code: str, r_label: str, feat: str, status: Any) -> None:
        entry = cloud_regions.setdefault(
            r_code,
            {"code": r_code, "label": r_label or r_code, "features": {}},
        )
        entry["features"][feat] = status

    def ingest_region_obj(r_code: str, obj: Any) -> None:
        if isinstance(obj, dict):
            label = str(obj.get("name") or obj.get("label") or obj.get("display_name") or r_code)
            feats = obj.get("features") or obj.get("services") or obj.get("capabilities")
            if isinstance(feats, dict):
                for feat_k, feat_v in feats.items():
                    record_region_feature(r_code, label, str(feat_k), feat_v)
            elif isinstance(feats, list):
                for feat_k in feats:
                    if isinstance(feat_k, str):
                        record_region_feature(r_code, label, feat_k, True)
                    elif isinstance(feat_k, dict):
                        fname = str(feat_k.get("name") or feat_k.get("feature") or "")
                        if fname:
                            record_region_feature(
                                r_code,
                                label,
                                fname,
                                feat_k.get("status", feat_k.get("available", True)),
                            )
            else:
                # Dict directly mapping feature -> bool/status
                meta_keys = {"code", "id", "region", "name", "label", "display_name", "cloud", "geo"}
                entry = cloud_regions.setdefault(
                    r_code,
                    {"code": r_code, "label": label, "features": {}},
                )
                for k, v in obj.items():
                    if k not in meta_keys:
                        entry["features"][str(k)] = v
        elif isinstance(obj, list):
            for feat_k in obj:
                record_region_feature(r_code, r_code, str(feat_k), True)

    handled_current_schema = False
    if isinstance(raw_regions, dict):
        clouds = raw_regions.get("clouds")
        if isinstance(clouds, dict) and isinstance(clouds.get(cloud), dict):
            cloud_data = clouds[cloud]
            region_labels: dict[str, str] = {}
            if isinstance(cloud_data.get("regions"), list):
                for item in cloud_data["regions"]:
                    if not isinstance(item, dict):
                        continue
                    code = str(item.get("code") or item.get("region") or item.get("id") or "")
                    if code:
                        region_labels[code] = str(
                            item.get("loc")
                            or item.get("name")
                            or item.get("label")
                            or code
                        )
                        cloud_regions.setdefault(
                            code,
                            {"code": code, "label": region_labels[code], "features": {}},
                        )
            features = cloud_data.get("features")
            if isinstance(features, dict):
                for feature, statuses in features.items():
                    if not isinstance(statuses, dict):
                        continue
                    for code, status in statuses.items():
                        record_region_feature(
                            str(code),
                            region_labels.get(str(code), str(code)),
                            str(feature),
                            status,
                        )
            handled_current_schema = True

    if isinstance(raw_regions, dict) and not handled_current_schema:
        if cloud in raw_regions:
            cloud_data = raw_regions[cloud]
            if isinstance(cloud_data, dict):
                for r_code, r_obj in cloud_data.items():
                    ingest_region_obj(str(r_code), r_obj)
            elif isinstance(cloud_data, list):
                for item in cloud_data:
                    if isinstance(item, dict):
                        r_code = str(
                            item.get("region") or item.get("code") or item.get("id") or item.get("name") or ""
                        )
                        if r_code:
                            ingest_region_obj(r_code, item)
                    elif isinstance(item, str):
                        cloud_regions.setdefault(
                            item, {"code": item, "label": item, "features": {}}
                        )
        elif isinstance(raw_regions.get("regions"), list):
            for item in raw_regions["regions"]:
                if not isinstance(item, dict):
                    continue
                item_cloud = str(item.get("cloud") or "").lower()
                if item_cloud and item_cloud != cloud:
                    continue
                r_code = str(
                    item.get("region") or item.get("code") or item.get("id") or item.get("name") or ""
                )
                if r_code:
                    ingest_region_obj(r_code, item)
        else:
            # Feature-keyed: {feature_name: {aws: [...], azure: [...], ...}}
            feature_shaped = False
            for feat_name, val in raw_regions.items():
                if isinstance(val, dict) and any(c in val for c in VALID_CLOUDS):
                    feature_shaped = True
                    c_val = val.get(cloud)
                    if isinstance(c_val, list):
                        for r_code in c_val:
                            record_region_feature(str(r_code), str(r_code), str(feat_name), True)
                    elif isinstance(c_val, dict):
                        for r_code, status in c_val.items():
                            record_region_feature(str(r_code), str(r_code), str(feat_name), status)
            if not feature_shaped:
                # Flat dict keyed by region code
                for r_code, r_obj in raw_regions.items():
                    if isinstance(r_obj, dict):
                        item_cloud = str(r_obj.get("cloud") or "").lower()
                        if item_cloud and item_cloud != cloud:
                            continue
                    ingest_region_obj(str(r_code), r_obj)
    elif isinstance(raw_regions, list):
        for item in raw_regions:
            if not isinstance(item, dict):
                continue
            item_cloud = str(item.get("cloud") or "").lower()
            if item_cloud and item_cloud != cloud:
                continue
            r_code = str(
                item.get("region") or item.get("code") or item.get("id") or item.get("name") or ""
            )
            if r_code:
                ingest_region_obj(r_code, item)

    # Match requested region
    matched_entry: dict[str, Any] | None = None
    for code, entry in cloud_regions.items():
        if (
            code.lower() == req_lower
            or normalize_text(code) == norm_req
            or normalize_text(entry["label"]) == norm_req
        ):
            matched_entry = entry
            break

    if matched_entry is None:
        # Try substring match if unambiguous
        substr_hits = [
            entry
            for code, entry in cloud_regions.items()
            if norm_req and (norm_req in normalize_text(code) or norm_req in normalize_text(entry["label"]))
        ]
        if len(substr_hits) == 1:
            matched_entry = substr_hits[0]

    if matched_entry is None:
        scored_suggestions: list[tuple[float, str]] = []
        for code, entry in cloud_regions.items():
            ratio = max(
                difflib.SequenceMatcher(None, norm_req, normalize_text(code)).ratio(),
                difflib.SequenceMatcher(None, norm_req, normalize_text(entry["label"])).ratio(),
            )
            scored_suggestions.append((ratio, code))
        scored_suggestions.sort(key=lambda pair: (-pair[0], pair[1]))
        return {
            "requested": True,
            "cloud": cloud,
            "region": region,
            "matched": False,
            "available_region_count": len(cloud_regions),
            "suggested_regions": [code for _, code in scored_suggestions[:5]],
        }

    # Summarize feature statuses compactly (avoid dumping giant raw maps)
    available: list[str] = []
    preview_or_limited: dict[str, str] = {}
    unavailable: list[str] = []
    relevant_statuses: dict[str, Any] = {}

    for feat, status in sorted(matched_entry["features"].items(), key=lambda kv: kv[0].lower()):
        norm_feat = normalize_text(feat)
        is_relevant = bool(norm_feat and f" {norm_feat} " in blueprint_corpus)
        if status is True or str(status).lower() in ("ga", "available", "yes", "supported", "true"):
            available.append(feat)
            if is_relevant:
                relevant_statuses[feat] = status if isinstance(status, str) else "available"
        elif status is False or str(status).lower() in ("no", "unavailable", "false", "not available", "none"):
            unavailable.append(feat)
            if is_relevant:
                relevant_statuses[feat] = "unavailable"
        else:
            preview_or_limited[feat] = str(status)
            if is_relevant:
                relevant_statuses[feat] = str(status)

    return {
        "requested": True,
        "cloud": cloud,
        "region": region,
        "matched": True,
        "matched_region": matched_entry["code"],
        "region_label": matched_entry["label"],
        "relevant_features": relevant_statuses,
        "available_count": len(available),
        "unavailable_count": len(unavailable),
        "preview_or_limited": preview_or_limited,
        "unavailable_features": unavailable[:20],
        "sample_available_features": available[:20],
    }


def _extract_citations(
    raw_citation_index: Any,
    raw_platform_docs: Any,
    cloud: str,
    blueprint_corpus: str,
) -> dict[str, Any]:
    citations: list[dict[str, Any]] = []
    if isinstance(raw_citation_index, dict):
        for key, val in raw_citation_index.items():
            if isinstance(val, dict):
                entry: dict[str, Any] = {"id": str(key)}
                if val.get("title") or val.get("name") or val.get("label"):
                    entry["title"] = str(val.get("title") or val.get("name") or val.get("label"))
                if val.get("url") or val.get("link"):
                    entry["url"] = val.get("url") or val.get("link")
                if val.get("source") or val.get("publisher"):
                    entry["source"] = val.get("source") or val.get("publisher")
                citations.append(entry)
            elif isinstance(val, str):
                if val.startswith(("http://", "https://")):
                    citations.append({"id": str(key), "url": val})
                else:
                    citations.append({"id": str(key), "title": val})
    elif isinstance(raw_citation_index, list):
        for idx, val in enumerate(raw_citation_index, start=1):
            if isinstance(val, dict):
                entry = {"id": str(val.get("id") or idx)}
                if val.get("title") or val.get("name") or val.get("label"):
                    entry["title"] = str(val.get("title") or val.get("name") or val.get("label"))
                if val.get("url") or val.get("link"):
                    entry["url"] = val.get("url") or val.get("link")
                if val.get("source"):
                    entry["source"] = val["source"]
                citations.append(entry)
            elif isinstance(val, str):
                citations.append({"id": str(idx), "title": val})

    docs_all: list[dict[str, str]] = []

    def add_doc(topic: str, url: Any) -> None:
        if not isinstance(url, str) or not url.strip():
            return
        docs_all.append({"topic": topic.strip(), "url": url.strip()})

    if isinstance(raw_platform_docs, dict):
        if cloud in raw_platform_docs and isinstance(raw_platform_docs[cloud], (dict, list)):
            c_docs = raw_platform_docs[cloud]
            if isinstance(c_docs, dict):
                for topic, url in c_docs.items():
                    if isinstance(url, dict):
                        add_doc(str(url.get("title") or topic), url.get("url"))
                    else:
                        add_doc(str(topic), url)
            elif isinstance(c_docs, list):
                for item in c_docs:
                    if isinstance(item, dict):
                        add_doc(
                            str(item.get("title") or item.get("topic") or item.get("name") or ""),
                            item.get("url"),
                        )
        else:
            wrapped = raw_platform_docs.get("docs") or raw_platform_docs.get("items")
            if isinstance(wrapped, list):
                raw_platform_docs = wrapped
            else:
                for topic, val in raw_platform_docs.items():
                    if isinstance(val, str):
                        add_doc(str(topic), val)
                    elif isinstance(val, dict):
                        urls_map = val.get("urls") if isinstance(val.get("urls"), dict) else val
                        chosen_url = urls_map.get(cloud) or val.get("url")
                        add_doc(str(val.get("title") or topic), chosen_url)

    if isinstance(raw_platform_docs, list):
        for item in raw_platform_docs:
            if not isinstance(item, dict):
                continue
            item_cloud = str(item.get("cloud") or "").lower()
            if item_cloud and item_cloud != cloud:
                continue
            topic = str(item.get("title") or item.get("topic") or item.get("name") or item.get("id") or "")
            urls_map = item.get("urls") if isinstance(item.get("urls"), dict) else item
            chosen_url = urls_map.get(cloud) or item.get("url")
            add_doc(topic, chosen_url)

    for doc in _normalize_doc_links(raw_platform_docs, cloud, source="platform_docs"):
        add_doc(doc["component"], doc["url"])

    # Prioritize docs relevant to blueprint components, deduplicated
    relevant_docs: list[dict[str, str]] = []
    other_docs: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for doc in docs_all:
        if doc["url"] in seen_urls:
            continue
        seen_urls.add(doc["url"])
        norm_topic = normalize_text(doc["topic"])
        if norm_topic and (
            f" {norm_topic} " in blueprint_corpus
            or any(f" {t} " in blueprint_corpus for t in tokenize(doc["topic"]) if len(t) >= 4)
        ):
            relevant_docs.append(doc)
        else:
            other_docs.append(doc)

    selected_docs = relevant_docs[:15] if relevant_docs else other_docs[:15]

    return {
        "citation_index": citations,
        "platform_docs": selected_docs,
    }


OFFICIAL_DOC_HOSTS = frozenset(
    {
        "docs.databricks.com",
        "docs.gcp.databricks.com",
        "docs.azuredatabricks.net",
        "api-docs.databricks.com",
    }
)
AZURE_MS_DOC_HOSTS = frozenset({"learn.microsoft.com", "docs.microsoft.com"})
_CLOUD_TEMPLATE_RE = re.compile(
    r"(?:\{\{\s*cloud\s*\}\}|\$\{\s*cloud\s*\}|\{\s*cloud\s*\}|<\s*cloud\s*>)",
    re.IGNORECASE,
)
_DOCS_BASE_TEMPLATE_RE = re.compile(
    r"(?:\{\{\s*(?:docs?_base|cloud_base)\s*\}\}|\$\{\s*(?:docs?_base|cloud_base)\s*\}|\{\s*(?:docs?_base|cloud_base)\s*\})",
    re.IGNORECASE,
)
_DOCS_HOST_TEMPLATE_RE = re.compile(
    r"(?:\{\{\s*(?:docs?_host|cloud_host)\s*\}\}|\$\{\s*(?:docs?_host|cloud_host)\s*\}|\{\s*(?:docs?_host|cloud_host)\s*\})",
    re.IGNORECASE,
)
_LINK_REF_KEYS = frozenset(
    {
        "link",
        "links",
        "doc",
        "docs",
        "doc_key",
        "doc_keys",
        "link_key",
        "link_keys",
        "ref",
        "refs",
        "component_id",
        "product_id",
        "connector",
        "connector_id",
        "connectors",
        "lakeflow_connector",
    }
)


def _strip_azure_html_suffix(rel_path: str) -> str:
    cleaned = rel_path.lstrip("/")
    if cleaned.lower() == "index.html":
        return ""
    if cleaned.lower().endswith("/index.html"):
        return cleaned[: -len("index.html")]
    if cleaned.lower().endswith(".html"):
        return cleaned[:-5]
    return cleaned


def _build_cloud_doc_url(
    raw_path: str,
    cloud: str,
    query: str = "",
    fragment: str = "",
) -> str:
    rel = raw_path.lstrip("/")
    if rel.lower() == "en":
        rel = ""
    elif rel.lower().startswith("en/"):
        rel = rel[3:]

    if cloud == "azure":
        base = "https://learn.microsoft.com/en-us/azure/databricks/"
        tail = _strip_azure_html_suffix(rel)
    elif cloud == "gcp":
        base = "https://docs.gcp.databricks.com/en/"
        tail = rel
    else:
        base = "https://docs.databricks.com/aws/en/"
        tail = rel

    url = base + tail
    if query:
        url += f"?{query}"
    if fragment:
        url += f"#{fragment}"
    return url


def _detect_doc_url_cloud(parsed: Any) -> tuple[bool, str | None]:
    """Return (is_official_databricks_doc, detected_cloud_or_None)."""
    host = (parsed.netloc or "").lower()
    path_lower = (parsed.path or "/").lower()

    if host == "docs.gcp.databricks.com":
        return True, "gcp"
    if host == "docs.azuredatabricks.net":
        return True, "azure"
    if host == "api-docs.databricks.com":
        return True, None
    if host in AZURE_MS_DOC_HOSTS:
        if "/azure/databricks" in path_lower:
            return True, "azure"
        return False, None
    if host == "docs.databricks.com":
        if path_lower == "/aws" or path_lower.startswith("/aws/"):
            return True, "aws"
        if path_lower == "/gcp" or path_lower.startswith("/gcp/"):
            return True, "gcp"
        if path_lower == "/azure" or path_lower.startswith("/azure/"):
            return True, "azure"
        return True, None
    return False, None


def _resolve_cloud_doc_url(
    raw_url: Any,
    cloud: str,
    *,
    explicit_cloud: str | None = None,
) -> str | None:
    """Resolve and validate an official cloud-appropriate Databricks doc URL."""
    if not isinstance(raw_url, str):
        return None
    url = raw_url.strip()
    if not url:
        return None

    if explicit_cloud is not None and explicit_cloud != cloud:
        return None

    from_template = False
    if _DOCS_BASE_TEMPLATE_RE.search(url):
        base_map = {
            "aws": "https://docs.databricks.com/aws/en",
            "azure": "https://learn.microsoft.com/en-us/azure/databricks",
            "gcp": "https://docs.gcp.databricks.com/en",
        }
        url = _DOCS_BASE_TEMPLATE_RE.sub(base_map[cloud], url)
        from_template = True

    if _DOCS_HOST_TEMPLATE_RE.search(url):
        host_map = {
            "aws": "docs.databricks.com",
            "azure": "learn.microsoft.com/en-us/azure/databricks",
            "gcp": "docs.gcp.databricks.com",
        }
        url = _DOCS_HOST_TEMPLATE_RE.sub(host_map[cloud], url)
        from_template = True

    if _CLOUD_TEMPLATE_RE.search(url):
        url = _CLOUD_TEMPLATE_RE.sub(cloud, url)
        from_template = True

    if not url.startswith(("http://", "https://")):
        return _build_cloud_doc_url(url, cloud)

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    host_lower = parsed.netloc.lower()
    path_lower = (parsed.path or "/").lower()

    if from_template and cloud == "azure":
        if host_lower == "docs.databricks.com" and (
            path_lower == "/azure" or path_lower.startswith("/azure/")
        ):
            rest = parsed.path[6:]  # strip leading "/azure"
            return _build_cloud_doc_url(rest, "azure", parsed.query, parsed.fragment)
        if host_lower in AZURE_MS_DOC_HOSTS and "/azure/databricks" in path_lower:
            idx = path_lower.index("/azure/databricks") + len("/azure/databricks")
            rest = parsed.path[idx:]
            return _build_cloud_doc_url(rest, "azure", parsed.query, parsed.fragment)

    is_official, detected_cloud = _detect_doc_url_cloud(parsed)
    if not is_official:
        return None

    if detected_cloud == cloud:
        return url
    if detected_cloud is not None and detected_cloud != cloud:
        return None

    # Cloud-neutral official Databricks doc URL
    if host_lower == "api-docs.databricks.com":
        return url
    if host_lower == "docs.databricks.com":
        return _build_cloud_doc_url(parsed.path, cloud, parsed.query, parsed.fragment)
    return url


def _canonical_url_key(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}?{parsed.query}"


def _derive_component_from_url(url: str) -> str:
    parsed = urlparse(url)
    segments = [seg for seg in parsed.path.split("/") if seg]
    while segments and segments[-1].lower() in ("index.html", "en", "aws", "azure", "gcp"):
        segments.pop()
    if not segments:
        return ""
    leaf = segments[-1]
    if leaf.lower().endswith(".html"):
        leaf = leaf[:-5]
    return re.sub(r"[-_]+", " ", leaf).strip()


def _normalize_doc_links(
    raw: Any,
    cloud: str,
    *,
    source: str,
) -> list[dict[str, Any]]:
    """Defensively normalize links.json or platform_docs.json into cloud-resolved records."""
    records: list[dict[str, Any]] = []
    if raw is None:
        return records

    url_value_keys = (
        "url",
        "href",
        "link",
        "doc_url",
        "docs_url",
        "docs",
        "doc",
        "path",
        "p",
    )
    fallback_keys = ("default", "all", *url_value_keys)
    shared_bucket_keys = {"common", "shared", "default", "all"}
    meta_wrapper_keys = {"version", "updated", "updated_at", "schema", "description", "metadata"}

    def emit(
        component: str,
        raw_url: Any,
        terms: list[str],
        *,
        explicit_cloud: str | None = None,
    ) -> None:
        resolved = _resolve_cloud_doc_url(raw_url, cloud, explicit_cloud=explicit_cloud)
        if not resolved:
            return
        label = component.strip() or _derive_component_from_url(resolved)
        if not label:
            return
        norm_terms: list[str] = []
        seen_t: set[str] = set()
        for t in (label, *terms):
            nt = normalize_text(str(t))
            if nt and nt not in seen_t:
                seen_t.add(nt)
                norm_terms.append(nt)
        if not norm_terms:
            return
        records.append(
            {
                "component": label,
                "url": resolved,
                "cloud": cloud,
                "source": source,
                "_terms": norm_terms,
            }
        )

    def extract_urls_from_value(
        component: str,
        val: Any,
        terms: list[str],
        *,
        explicit_cloud: str | None = None,
    ) -> None:
        if isinstance(val, str):
            emit(component, val, terms, explicit_cloud=explicit_cloud)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    emit(component, item, terms, explicit_cloud=explicit_cloud)
                elif isinstance(item, dict):
                    item_cloud_raw = str(item.get("cloud") or "").strip().lower()
                    item_cloud = item_cloud_raw if item_cloud_raw in VALID_CLOUDS else explicit_cloud
                    if item_cloud_raw and item_cloud_raw not in VALID_CLOUDS:
                        continue
                    item_comp = str(
                        item.get("component")
                        or item.get("name")
                        or item.get("title")
                        or item.get("label")
                        or item.get("n")
                        or item.get("t")
                        or component
                    ).strip()
                    extra_terms = [*terms]
                    for field in ("key", "id", "aliases", "keywords", "components", "tiles"):
                        extra_terms.extend(as_str_list(item.get(field)))
                    _extract_from_leaf_dict(
                        item_comp,
                        item,
                        extra_terms,
                        explicit_cloud=item_cloud,
                    )
        elif isinstance(val, dict):
            _extract_from_leaf_dict(component, val, terms, explicit_cloud=explicit_cloud)

    def _is_leaf_entry_dict(obj: dict[str, Any]) -> bool:
        for k, v in obj.items():
            kl = str(k).lower()
            if kl in VALID_CLOUDS and isinstance(v, (str, list, dict)):
                if isinstance(v, str):
                    return True
                if isinstance(v, list):
                    return True
                if isinstance(v, dict) and any(
                    str(sk).lower() in url_value_keys for sk in v
                ):
                    return True
            if kl in url_value_keys and isinstance(v, (str, list)):
                return True
            if kl in ("urls", "links") and isinstance(v, dict) and any(
                str(sk).lower() in (*VALID_CLOUDS, *fallback_keys) for sk in v
            ):
                return True
        return False

    def _extract_from_leaf_dict(
        default_key: str,
        obj: dict[str, Any],
        extra_terms: list[str],
        *,
        explicit_cloud: str | None = None,
    ) -> None:
        item_cloud_raw = str(obj.get("cloud") or "").strip().lower()
        if item_cloud_raw:
            if item_cloud_raw != cloud:
                return
            effective_cloud: str | None = cloud
        else:
            effective_cloud = explicit_cloud

        item_clouds = [c.lower() for c in as_str_list(obj.get("clouds"))]
        if item_clouds and cloud not in item_clouds:
            return

        display_name = str(
            obj.get("component")
            or obj.get("name")
            or obj.get("title")
            or obj.get("label")
            or obj.get("topic")
            or obj.get("n")
            or obj.get("t")
            or default_key
            or obj.get("key")
            or obj.get("id")
            or ""
        ).strip()
        terms = [default_key, display_name, *extra_terms]
        for field in ("key", "id", "topic", "aliases", "keywords", "keys", "components", "tiles", "matches"):
            terms.extend(as_str_list(obj.get(field)))

        urls_map = obj.get("urls") if isinstance(obj.get("urls"), dict) else None
        if urls_map is None and isinstance(obj.get("links"), dict):
            urls_map = obj["links"]
        target_map = urls_map if urls_map is not None else obj

        lower_key_map = {str(k).lower(): v for k, v in target_map.items()}
        present_clouds = [c for c in VALID_CLOUDS if c in lower_key_map]

        if present_clouds:
            if cloud in lower_key_map:
                extract_urls_from_value(
                    display_name,
                    lower_key_map[cloud],
                    terms,
                    explicit_cloud=cloud,
                )
            else:
                # Only fall back to an explicit default/generic URL, never another cloud's key
                for fb_key in fallback_keys:
                    if fb_key in lower_key_map:
                        extract_urls_from_value(
                            display_name,
                            lower_key_map[fb_key],
                            terms,
                            explicit_cloud=effective_cloud,
                        )
                        break
            return

        for uk in url_value_keys:
            if uk in lower_key_map and lower_key_map[uk] is not None:
                extract_urls_from_value(
                    display_name,
                    lower_key_map[uk],
                    terms,
                    explicit_cloud=effective_cloud,
                )
                return

    def walk_mapping(
        mapping: dict[str, Any],
        *,
        explicit_cloud: str | None = None,
        depth: int = 0,
    ) -> None:
        if depth > 4:
            return
        for key, val in mapping.items():
            key_str = str(key).strip()
            if not key_str or val is None:
                continue
            if isinstance(val, str):
                emit(key_str, val, [key_str], explicit_cloud=explicit_cloud)
            elif isinstance(val, list):
                extract_urls_from_value(key_str, val, [key_str], explicit_cloud=explicit_cloud)
            elif isinstance(val, dict):
                if _is_leaf_entry_dict(val):
                    _extract_from_leaf_dict(key_str, val, [key_str], explicit_cloud=explicit_cloud)
                else:
                    walk_mapping(val, explicit_cloud=explicit_cloud, depth=depth + 1)

    def walk_list(items: list[Any], *, explicit_cloud: str | None = None) -> None:
        for item in items:
            if isinstance(item, str):
                emit("", item, [], explicit_cloud=explicit_cloud)
            elif isinstance(item, dict):
                key_hint = str(
                    item.get("component")
                    or item.get("name")
                    or item.get("title")
                    or item.get("topic")
                    or item.get("n")
                    or item.get("t")
                    or item.get("key")
                    or item.get("id")
                    or ""
                ).strip()
                _extract_from_leaf_dict(key_hint, item, [], explicit_cloud=explicit_cloud)

    if isinstance(raw, dict):
        lower_keys = {str(k).lower(): k for k in raw}
        cloud_container_keys = [
            lower_keys[c]
            for c in VALID_CLOUDS
            if c in lower_keys and isinstance(raw[lower_keys[c]], (dict, list))
        ]
        other_keys = [
            k
            for k in raw
            if str(k).lower() not in VALID_CLOUDS
            and str(k).lower() not in shared_bucket_keys
            and str(k).lower() not in meta_wrapper_keys
        ]
        if cloud_container_keys and not other_keys:
            # Top-level cloud-keyed map: {"aws": {...}, "azure": {...}, "gcp": {...}}
            if cloud in lower_keys:
                selected_bucket = raw[lower_keys[cloud]]
                if isinstance(selected_bucket, dict):
                    walk_mapping(selected_bucket, explicit_cloud=cloud)
                elif isinstance(selected_bucket, list):
                    walk_list(selected_bucket, explicit_cloud=cloud)
            for shared_k in shared_bucket_keys:
                if shared_k in lower_keys:
                    shared_val = raw[lower_keys[shared_k]]
                    if isinstance(shared_val, dict):
                        walk_mapping(shared_val, explicit_cloud=None)
                    elif isinstance(shared_val, list):
                        walk_list(shared_val, explicit_cloud=None)
            return records

        # Unwrap {"links": ...} / {"docs": ...} / {"items": ...} when it's a container wrapper
        non_meta = [k for k in raw if str(k).lower() not in meta_wrapper_keys]
        if len(non_meta) == 1 and str(non_meta[0]).lower() in (
            "links",
            "docs",
            "items",
            "entries",
            "components",
            "platform_docs",
        ):
            inner = raw[non_meta[0]]
            if isinstance(inner, (dict, list)):
                return _normalize_doc_links(inner, cloud, source=source)

        walk_mapping(raw)
    elif isinstance(raw, list):
        walk_list(raw)

    return records


def _collect_board_match_targets(
    arch_yaml: dict[str, Any],
    *,
    sources: dict[str, Any],
    cloud_integrations: dict[str, Any],
    pipelines: list[dict[str, Any]],
    medallion: dict[str, Any],
    consumers: list[dict[str, Any]],
    agent_usecases: list[dict[str, Any]],
    citations: dict[str, Any],
    blueprint_corpus: str,
) -> tuple[set[str], str, set[str]]:
    """Collect normalized exact keys, phrase corpus, and token set for a board."""
    exact_keys: set[str] = set()
    extra_chunks: list[str] = []

    def add_term(val: Any) -> None:
        if isinstance(val, str):
            norm = normalize_text(val)
            if norm:
                exact_keys.add(norm)
                extra_chunks.append(val)

    # 1. Sources & matched connectors
    for grp in sources.get("groups", []):
        add_term(grp.get("category"))
        for tile in grp.get("tiles", []):
            add_term(tile.get("name"))
            add_term(tile.get("id"))
            add_term(tile.get("category"))
            for conn in tile.get("connectors", []):
                add_term(conn.get("id"))
                add_term(conn.get("name"))
    for conn in sources.get("matched_connectors", []):
        add_term(conn.get("id"))
        add_term(conn.get("name"))

    # 2. Cloud integrations (selected cloud only)
    for item in cloud_integrations.get("items", []):
        add_term(item.get("name"))
        add_term(item.get("category"))
        svc = item.get("service")
        if isinstance(svc, str):
            add_term(svc)
        for s in as_str_list(item.get("services")):
            add_term(s)

    # 3. Pipelines
    for pipe in pipelines:
        add_term(pipe.get("name"))
        add_term(pipe.get("category"))
        for comp in pipe.get("components", []):
            add_term(comp)

    # 4. Medallion transformations/patterns/governance
    for layer_val in medallion.values():
        if isinstance(layer_val, dict):
            for field in ("transformations", "patterns", "quality_checks", "governance"):
                for val in as_str_list(layer_val.get(field)):
                    add_term(val)

    # 5. Consumers
    for cons in consumers:
        add_term(cons.get("name"))
        add_term(cons.get("category"))
        for comp in cons.get("components", []):
            add_term(comp)

    # 6. Agent use cases
    for uc in agent_usecases:
        add_term(uc.get("name"))
        for comp in uc.get("components", []):
            add_term(comp)

    # 7. Citation index keys/titles
    for cit in citations.get("citation_index", []):
        add_term(cit.get("id"))
        add_term(cit.get("title"))

    # 8. Explicit link/doc/connector keys embedded anywhere in raw YAML (excluding other clouds)
    def walk_yaml_refs(obj: Any, *, in_cloud_integrations: bool = False) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if in_cloud_integrations and kl in VALID_CLOUDS and kl != cloud_integrations.get("cloud"):
                    continue
                if kl in _LINK_REF_KEYS:
                    if isinstance(v, str):
                        add_term(v)
                    elif isinstance(v, list):
                        for item in as_str_list(v):
                            add_term(item)
                    elif isinstance(v, dict):
                        for sub_k in v:
                            add_term(str(sub_k))
                walk_yaml_refs(
                    v,
                    in_cloud_integrations=(in_cloud_integrations or kl == "cloud_integrations"),
                )
        elif isinstance(obj, list):
            for elem in obj:
                walk_yaml_refs(elem, in_cloud_integrations=in_cloud_integrations)

    walk_yaml_refs(arch_yaml)

    combined_corpus = blueprint_corpus
    if extra_chunks:
        combined_corpus = f"{blueprint_corpus}{normalize_text(' '.join(extra_chunks))} "
    corpus_tokens = set(tokenize(combined_corpus))
    return exact_keys, combined_corpus, corpus_tokens


def _extract_implementation_docs(
    raw_links: Any,
    raw_platform_docs: Any,
    *,
    cloud: str,
    exact_keys: set[str],
    corpus: str,
    corpus_tokens: set[str],
    max_items: int = MAX_IMPLEMENTATION_DOCS,
) -> list[dict[str, str]]:
    """Resolve compact, deduplicated, cloud-specific implementation docs for matched board items."""
    candidates: list[dict[str, Any]] = []
    candidates.extend(_normalize_doc_links(raw_links, cloud, source="links"))
    candidates.extend(_normalize_doc_links(raw_platform_docs, cloud, source="platform_docs"))

    scored: list[tuple[int, int, str, str, dict[str, Any]]] = []
    for rec in candidates:
        terms = rec["_terms"]
        tier = 0
        for term in terms:
            if term in exact_keys:
                tier = max(tier, 3)
                break
        if tier < 3:
            for term in terms:
                if len(term) >= 3 and f" {term} " in corpus:
                    tier = max(tier, 2)
                    break
        if tier < 2:
            for term in terms:
                t_tokens = tokenize(term)
                if len(t_tokens) >= 2 and all(tok in corpus_tokens for tok in t_tokens):
                    tier = max(tier, 1)
                    break

        if tier > 0:
            src_prio = 0 if rec["source"] == "links" else 1
            scored.append((tier, src_prio, rec["component"].lower(), rec["url"], rec))

    scored.sort(key=lambda row: (-row[0], row[1], row[2], row[3]))

    out: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for _tier, _prio, _comp_low, _url, rec in scored:
        url_key = _canonical_url_key(rec["url"])
        if url_key in seen_urls:
            continue
        seen_urls.add(url_key)
        out.append(
            {
                "component": rec["component"],
                "url": rec["url"],
                "cloud": rec["cloud"],
                "source": rec["source"],
            }
        )
        if len(out) >= max_items:
            break
    return out


def build_viewer_url(base_url: str, industry_id: str, cloud: str) -> str:
    clean_base = base_url.rstrip("/")
    return (
        f"{clean_base}/index.html?"
        f"industry={quote(industry_id, safe='_')}&cloud={quote(cloud, safe='')}"
    )


def summarize_industry(
    industry_id: str,
    arch_yaml: Any,
    *,
    cloud: str,
    region: str | None,
    base_url: str,
    connectors_raw: Any,
    accelerators_raw: Any,
    stages_raw: Any,
    platform_docs_raw: Any,
    regions_raw: Any,
    links_raw: Any = None,
) -> dict[str, Any]:
    if not isinstance(arch_yaml, dict):
        raise RefArchLookupError(
            code="parse_error",
            message=f"Expected mapping at root of architectures/{industry_id}.yaml",
            exit_code=EXIT_PARSE_ERROR,
        )

    name = str(arch_yaml.get("name") or industry_id.replace("_", " ").title()).strip()
    description = trim_text(arch_yaml.get("description"), 360) or ""

    connectors = _normalize_connectors(connectors_raw)
    sources = _extract_sources(arch_yaml.get("sources"), connectors)
    cloud_integrations = _extract_cloud_integrations(arch_yaml.get("cloud_integrations"), cloud)
    pipelines = _extract_pipelines(arch_yaml.get("pipelines"))
    medallion = _extract_medallion(arch_yaml.get("medallion"))
    consumers = _extract_consumers(arch_yaml.get("consumers"))
    agent_usecases = _extract_agent_usecases(arch_yaml.get("agent_usecases"))
    accelerators = _match_accelerators(
        industry_id,
        name,
        accelerators_raw,
        yaml_accelerators=arch_yaml.get("accelerators"),
        usecase_terms=[uc["name"] for uc in agent_usecases if uc.get("name")],
    )

    blueprint_corpus = _collect_blueprint_text_corpus(
        {
            "sources": sources,
            "cloud_integrations": cloud_integrations,
            "pipelines": pipelines,
            "medallion": medallion,
            "consumers": consumers,
            "agent_usecases": agent_usecases,
        }
    )

    stages_summary = _extract_stages(stages_raw, cloud, blueprint_corpus)
    if region is not None:
        region_summary = _extract_region_availability(regions_raw, cloud, region, blueprint_corpus)
    else:
        region_summary = {
            "requested": False,
            "note": "Pass --region <region> to inspect cloud/region availability from resources/regions.json.",
        }

    citations = _extract_citations(
        arch_yaml.get("citation_index"),
        platform_docs_raw,
        cloud,
        blueprint_corpus,
    )

    exact_keys, match_corpus, match_tokens = _collect_board_match_targets(
        arch_yaml,
        sources=sources,
        cloud_integrations=cloud_integrations,
        pipelines=pipelines,
        medallion=medallion,
        consumers=consumers,
        agent_usecases=agent_usecases,
        citations=citations,
        blueprint_corpus=blueprint_corpus,
    )
    implementation_docs = _extract_implementation_docs(
        links_raw,
        platform_docs_raw,
        cloud=cloud,
        exact_keys=exact_keys,
        corpus=match_corpus,
        corpus_tokens=match_tokens,
    )

    return {
        "industry": {
            "id": industry_id,
            "name": name,
            "description": description,
        },
        "viewer_url": build_viewer_url(base_url, industry_id, cloud),
        "sources": sources,
        "cloud_integrations": cloud_integrations,
        "pipelines": pipelines,
        "medallion": medallion,
        "consumers": consumers,
        "agent_usecases": agent_usecases,
        "accelerators": accelerators,
        "maturity_and_region": {
            "cloud": cloud,
            "stages": stages_summary,
            "region": region_summary,
        },
        "citations": citations,
        "implementation_docs": implementation_docs,
    }


# ---------------------------------------------------------------------------
# Markdown formatting
# ---------------------------------------------------------------------------


def format_list_markdown(payload: dict[str, Any]) -> str:
    lines = [
        f"# Databricks Reference Architecture Industries ({payload['total']} total, {payload['built_count']} built)",
        "",
        "| ID | Label | Built |",
        "| --- | --- | --- |",
    ]
    for ind in payload["industries"]:
        built_str = "yes" if ind["built"] else "no"
        lines.append(f"| `{ind['id']}` | {ind['label']} | {built_str} |")
    return "\n".join(lines)


def format_search_markdown(payload: dict[str, Any]) -> str:
    lines = [
        f"# Industry Search Results: `{payload['query']}`",
        "",
    ]
    matches = payload["matches"]
    if not matches:
        lines.append("No matching industries found.")
        return "\n".join(lines)
    lines.extend(
        [
            "| Rank | ID | Label | Score | Built | Matched On |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for idx, m in enumerate(matches, start=1):
        matched_on = ", ".join(m.get("matched_on", []))
        lines.append(
            f"| {idx} | `{m['id']}` | {m['label']} | {m['score']} | "
            f"{'yes' if m['built'] else 'no'} | {matched_on} |"
        )
    return "\n".join(lines)


def format_industry_markdown(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    for idx, board in enumerate(payload["industries"]):
        if idx > 0:
            lines.extend(["", "---", ""])
        ind = board["industry"]
        lines.append(f"# {ind['name']} (`{ind['id']}`)")
        if ind.get("description"):
            lines.append(f"\n{ind['description']}")
        lines.append(f"\n- **Cloud:** `{payload['cloud']}`")
        if payload.get("region"):
            lines.append(f"- **Region:** `{payload['region']}`")
        lines.append(f"- **Interactive Viewer:** {board['viewer_url']}")

        # Sources
        src = board["sources"]
        lines.append(
            f"\n## Sources ({src['total_count']} total, {src['core_count']} core)"
        )
        if src["core_tiles"]:
            lines.append(f"- **Core tiles:** {', '.join(src['core_tiles'])}")
        for grp in src["groups"]:
            lines.append(f"\n### {grp['category']}")
            for tile in grp["tiles"]:
                core_tag = " **[CORE]**" if tile.get("core") else ""
                parts = [f"- {tile['name']}{core_tag}"]
                if tile.get("data_out"):
                    parts.append(f"data_out={json.dumps(tile['data_out'], sort_keys=True)}")
                if tile.get("connectors"):
                    conn_names = ", ".join(c["name"] for c in tile["connectors"])
                    parts.append(f"connectors=[{conn_names}]")
                lines.append(" — ".join(parts))

        # Cloud Integrations
        ci = board["cloud_integrations"]
        if ci.get("items"):
            lines.append(f"\n## Cloud Integrations (`{ci['cloud']}`)")
            for item in ci["items"]:
                label = item.get("category") or item.get("name") or "Integration"
                detail = item.get("service") or item.get("name") or item.get("services") or ""
                if detail == label:
                    detail = item.get("description") or ""
                lines.append(f"- **{label}:** {detail}" if detail else f"- {label}")

        # Pipelines
        if board["pipelines"]:
            lines.append("\n## Pipelines")
            for pipe in board["pipelines"]:
                name = pipe.get("name") or pipe.get("category") or "Pipeline"
                desc = pipe.get("description") or ""
                comps = ", ".join(pipe.get("components", []))
                line = f"- **{name}**"
                if comps:
                    line += f" ({comps})"
                if desc:
                    line += f": {desc}"
                lines.append(line)

        # Medallion
        if board["medallion"]:
            lines.append("\n## Medallion Architecture")
            for layer_name, layer_val in board["medallion"].items():
                lines.append(f"- **{layer_name}:** {json.dumps(layer_val, sort_keys=True)}")

        # Consumers
        if board["consumers"]:
            lines.append("\n## Consumers")
            for cons in board["consumers"]:
                cat = f" [{cons['category']}]" if cons.get("category") else ""
                desc = f": {cons['description']}" if cons.get("description") else ""
                lines.append(f"- **{cons['name']}**{cat}{desc}")

        # Agent Use Cases
        if board["agent_usecases"]:
            lines.append("\n## Agent Use Cases")
            for uc in board["agent_usecases"]:
                lines.append(f"\n### {uc['name']}")
                if uc.get("problem"):
                    lines.append(f"- **Problem:** {uc['problem']}")
                if uc.get("components"):
                    lines.append(f"- **Components:** {', '.join(uc['components'])}")
                if uc.get("kpis"):
                    lines.append(f"- **KPIs:** {', '.join(uc['kpis'])}")
                if uc.get("sample_questions"):
                    lines.append(
                        f"- **Sample Questions:** {'; '.join(uc['sample_questions'])}"
                    )

        # Accelerators
        if board["accelerators"]:
            lines.append("\n## Solution Accelerators")
            for acc in board["accelerators"]:
                url_part = f" ({acc['url']})" if acc.get("url") else ""
                desc_part = f" — {acc['description']}" if acc.get("description") else ""
                lines.append(f"- **{acc['name']}**{url_part}{desc_part}")

        # Maturity & Region
        mr = board["maturity_and_region"]
        lines.append("\n## Maturity & Region")
        non_ga = mr["stages"].get("non_ga_flags", [])
        if non_ga:
            flags_str = ", ".join(f"{f['feature']} ({f['stage']})" for f in non_ga)
            lines.append(f"- **Non-GA flags:** {flags_str}")
        else:
            lines.append("- **Non-GA flags:** none matched")
        reg = mr["region"]
        if reg.get("requested"):
            if reg.get("matched"):
                lines.append(
                    f"- **Region `{reg['matched_region']}` ({reg['region_label']}):** "
                    f"{reg['available_count']} available, {reg['unavailable_count']} unavailable"
                )
                if reg.get("preview_or_limited"):
                    lines.append(
                        f"- **Region preview/limited:** {json.dumps(reg['preview_or_limited'], sort_keys=True)}"
                    )
            else:
                sugg = ", ".join(reg.get("suggested_regions", []))
                lines.append(
                    f"- **Region `{reg['region']}` not matched on `{payload['cloud']}`.** "
                    f"Closest: {sugg or 'none'}"
                )
        else:
            lines.append(f"- **Region:** {reg.get('note')}")

        # Citations & Implementation Docs
        cits = board["citations"]
        impl_docs = board.get("implementation_docs", [])
        if cits.get("citation_index") or cits.get("platform_docs") or impl_docs:
            lines.append("\n## Citations & Platform Docs")
            for c in cits.get("citation_index", []):
                title = c.get("title") or c.get("url") or c["id"]
                url = f" — {c['url']}" if c.get("url") and c.get("title") else ""
                lines.append(f"- [{c['id']}] {title}{url}")
            for d in cits.get("platform_docs", []):
                lines.append(f"- **{d['topic']}:** {d['url']}")
            if impl_docs:
                lines.append(f"\n### Implementation docs (`{payload['cloud']}`)")
                for doc in impl_docs:
                    lines.append(
                        f"- **{doc['component']}** (`{doc['source']}`): {doc['url']}"
                    )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Command execution & CLI parser
# ---------------------------------------------------------------------------


class StructuredArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises RefArchLookupError instead of printing raw usage text."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise RefArchLookupError(
            code="invalid_argument",
            message=message,
            exit_code=EXIT_INVALID_ARG,
            hint="Run with --help to view supported flags.",
        )


def build_parser() -> argparse.ArgumentParser:
    parser = StructuredArgumentParser(
        prog="ref_arch_lookup.py",
        description=(
            "Strictly read-only CLI lookup for Databricks Reference Architecture "
            "Explorer JSON/YAML assets."
        ),
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--list",
        action="store_true",
        help="List all industries from architectures/manifest.json.",
    )
    mode_group.add_argument(
        "--search",
        metavar="QUERY",
        help="Rank closest matching industries from manifest.json (and resources/aliases.json if present).",
    )
    mode_group.add_argument(
        "--industry",
        action="append",
        metavar="ID",
        help=(
            "Inspect 1 or up to 2 adjacent industries (comma-separated or repeated flag, "
            "matching ^[a-z0-9_]+$)."
        ),
    )

    parser.add_argument(
        "--top",
        type=int,
        default=DEFAULT_TOP,
        help=f"Maximum number of matches for --search (default: {DEFAULT_TOP}).",
    )
    parser.add_argument(
        "--cloud",
        default=DEFAULT_CLOUD,
        help=f"Target cloud provider: aws, azure, or gcp (default: {DEFAULT_CLOUD}).",
    )
    parser.add_argument(
        "--region",
        default=None,
        help="Optional cloud region (loads resources/regions.json ONLY when provided).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        default=DEFAULT_FORMAT,
        help=f"Output format: json or markdown (default: {DEFAULT_FORMAT}).",
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"Base URL for Reference Architecture assets (default: {DEFAULT_BASE_URL}).",
    )
    parser.add_argument(
        "--local-dir",
        default=None,
        help="Read assets from a local directory instead of HTTP (for offline/fixture testing).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"HTTP request timeout in seconds (default: {DEFAULT_TIMEOUT:g}).",
    )
    return parser


def run_cli(argv: list[str] | None = None) -> tuple[int, str]:
    parser = build_parser()
    args = parser.parse_args(argv)

    cloud = str(args.cloud).strip().lower()
    if cloud not in VALID_CLOUDS:
        raise RefArchLookupError(
            code="invalid_argument",
            message=f"Unsupported --cloud {args.cloud!r}. Expected one of: {', '.join(VALID_CLOUDS)}.",
            exit_code=EXIT_INVALID_ARG,
        )

    output_format = str(args.output_format).strip().lower()
    if output_format not in VALID_FORMATS:
        raise RefArchLookupError(
            code="invalid_argument",
            message=(
                f"Unsupported --format {args.output_format!r}. "
                f"Expected one of: {', '.join(VALID_FORMATS)}."
            ),
            exit_code=EXIT_INVALID_ARG,
        )

    if args.top <= 0:
        raise RefArchLookupError(
            code="invalid_argument",
            message=f"--top must be a positive integer (got {args.top}).",
            exit_code=EXIT_INVALID_ARG,
        )

    if args.timeout <= 0:
        raise RefArchLookupError(
            code="invalid_argument",
            message=f"--timeout must be greater than 0 (got {args.timeout}).",
            exit_code=EXIT_INVALID_ARG,
        )

    reader = AssetReader(
        base_url=args.base_url,
        local_dir=args.local_dir,
        timeout=args.timeout,
    )

    if args.list:
        manifest_raw = reader.read_json("architectures/manifest.json", required=True)
        items = normalize_manifest(manifest_raw)
        clean_items = [
            {"id": item["id"], "label": item["label"], "built": bool(item["built"])}
            for item in items
        ]
        payload: dict[str, Any] = {
            "ok": True,
            "mode": "list",
            "source_origin": reader.origin,
            "total": len(clean_items),
            "built_count": sum(1 for x in clean_items if x["built"]),
            "industries": clean_items,
        }
        rendered = (
            format_list_markdown(payload)
            if output_format == "markdown"
            else json.dumps(payload, indent=2, ensure_ascii=False)
        )
        return EXIT_OK, rendered

    if args.search is not None:
        query = str(args.search).strip()
        if not query:
            raise RefArchLookupError(
                code="invalid_argument",
                message="--search query must be a non-empty string.",
                exit_code=EXIT_INVALID_ARG,
            )
        manifest_raw = reader.read_json("architectures/manifest.json", required=True)
        items = normalize_manifest(manifest_raw)
        known_ids = {item["id"] for item in items}
        industry_corpora = enrich_manifest_search_text(reader, items)
        aliases_raw = reader.read_json("resources/aliases.json", required=False)
        aliases_map = normalize_aliases(aliases_raw, known_ids, industry_corpora)
        matches = search_industries(query, items, aliases_map, top=args.top)
        payload = {
            "ok": True,
            "mode": "search",
            "source_origin": reader.origin,
            "query": query,
            "top": args.top,
            "aliases_loaded": aliases_raw is not None,
            "best_match": matches[0] if matches else None,
            "matches": matches,
        }
        rendered = (
            format_search_markdown(payload)
            if output_format == "markdown"
            else json.dumps(payload, indent=2, ensure_ascii=False)
        )
        return EXIT_OK, rendered

    # --industry mode
    industry_ids = parse_industry_args(args.industry or [])

    # Fetch each requested industry YAML first (so unknown IDs fail cleanly with suggestions)
    arch_yamls: dict[str, Any] = {}
    for ind_id in industry_ids:
        try:
            arch_yamls[ind_id] = reader.read_yaml(f"architectures/{ind_id}.yaml", required=True)
        except RefArchLookupError as exc:
            if exc.code == "not_found":
                suggestions: list[dict[str, Any]] = []
                try:
                    manifest_raw = reader.read_json("architectures/manifest.json", required=False)
                    if manifest_raw is not None:
                        items = normalize_manifest(manifest_raw)
                        known_ids = {item["id"] for item in items}
                        aliases_raw = reader.read_json("resources/aliases.json", required=False)
                        aliases_map = normalize_aliases(aliases_raw, known_ids)
                        suggestions = search_industries(
                            ind_id.replace("_", " "), items, aliases_map, top=5
                        )
                except RefArchLookupError:
                    suggestions = []
                raise RefArchLookupError(
                    code="unknown_industry",
                    message=f"Unknown industry ID: {ind_id!r}.",
                    exit_code=EXIT_NOT_FOUND,
                    hint="Use --list or --search <query> to find a valid industry ID.",
                    details={
                        "industry_id": ind_id,
                        "suggestions": [
                            {"id": s["id"], "label": s["label"], "score": s["score"]}
                            for s in suggestions
                        ],
                    },
                ) from exc
            raise

    # Shared resource files (optional so partial fixtures still work cleanly)
    connectors_raw = reader.read_json("resources/connectors.json", required=False)
    accelerators_raw = reader.read_json("resources/accelerators.json", required=False)
    stages_raw = reader.read_json("resources/stages.json", required=False)
    platform_docs_raw = reader.read_json("resources/platform_docs.json", required=False)
    links_raw = reader.read_json("resources/links.json", required=False)
    # IMPORTANT: Load resources/regions.json ONLY when --region is explicitly provided.
    regions_raw = (
        reader.read_json("resources/regions.json", required=False)
        if args.region is not None
        else None
    )

    summaries = [
        summarize_industry(
            ind_id,
            arch_yamls[ind_id],
            cloud=cloud,
            region=args.region,
            base_url=args.base_url,
            connectors_raw=connectors_raw,
            accelerators_raw=accelerators_raw,
            stages_raw=stages_raw,
            platform_docs_raw=platform_docs_raw,
            regions_raw=regions_raw,
            links_raw=links_raw,
        )
        for ind_id in industry_ids
    ]

    payload = {
        "ok": True,
        "mode": "industry",
        "source_origin": reader.origin,
        "cloud": cloud,
        "region": args.region,
        "industries": summaries,
    }
    rendered = (
        format_industry_markdown(payload)
        if output_format == "markdown"
        else json.dumps(payload, indent=2, ensure_ascii=False)
    )
    return EXIT_OK, rendered


def main(argv: list[str] | None = None) -> int:
    try:
        exit_code, output = run_cli(argv)
        if output:
            print(output)
        return exit_code
    except RefArchLookupError as exc:
        print(json.dumps(exc.to_payload(), indent=2, ensure_ascii=False))
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
