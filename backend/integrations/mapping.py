"""From an API's JSON to the module's fields (release 2, request 4): paths, transforms, checks."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

TRANSFORMS = ("none", "trim", "lowercase", "uppercase", "number", "date", "boolean", "default")
MAX_RECORDS = 1000
_INDEX = re.compile(r"^(.*)\[(\d+)\]$")
_MISSING = object()


def get_path(data: Any, path: str) -> Any:
    """`cve.score`, `items[0].host.fqdn`, or `` for the value itself. Missing: the _MISSING marker."""
    if not path:
        return data
    value = data
    for part in path.split("."):
        index = None
        hit = _INDEX.match(part)
        if hit:
            part, index = hit.group(1), int(hit.group(2))
        if part:
            if not isinstance(value, dict) or part not in value:
                return _MISSING
            value = value[part]
        if index is not None:
            if not isinstance(value, list) or index >= len(value):
                return _MISSING
            value = value[index]
    return value


def found(value: Any) -> bool:
    return value is not _MISSING


def records(data: Any, path: str) -> tuple[list[dict[str, Any]] | None, str]:
    """The list of records at `path`, or None with the reason (a schema mismatch)."""
    value = get_path(data, path)
    if not found(value):
        return None, f"Nothing at the records path “{path}” in the answer."
    if isinstance(value, dict):
        # A single object, or a wrapper with one obvious list in it.
        lists = [k for k, v in value.items() if isinstance(v, list)]
        if not path and len(lists) == 1:
            return records(value, lists[0])[
                0
            ], f"Using the list under “{lists[0]}”; set it as the records path."
        return [value], ""
    if not isinstance(value, list):
        return None, f"The records path “{path or '(answer)'}” holds a {type(value).__name__}, not a list."
    rows = [r for r in value if isinstance(r, dict)]
    if len(rows) != len(value):
        return None, "The records are not all JSON objects."
    return rows, ""


def keys_of(record: dict[str, Any], prefix: str = "", depth: int = 0) -> list[str]:
    """Every dotted path to a value in a record (for the mapper's suggestions)."""
    out: list[str] = []
    for key, value in record.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict) and depth < 4:
            out.extend(keys_of(value, f"{path}.", depth + 1))
        else:
            out.append(path)
    return out[:300]


def transform(value: Any, how: str, default: str = "") -> Any:
    if how == "default":
        return value if found(value) and value not in (None, "") else default
    if not found(value) or value is None:
        return default if default != "" else None
    if how == "trim" and isinstance(value, str):
        return value.strip()
    if how == "lowercase" and isinstance(value, str):
        return value.strip().lower()
    if how == "uppercase" and isinstance(value, str):
        return value.strip().upper()
    if how == "number":
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int | float):
            return value
        try:
            text = str(value).strip()
            return float(text) if any(c in text for c in ".eE") else int(text)
        except ValueError:
            return None
    if how == "date":
        return parse_date(value)
    if how == "boolean":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}
    return value


def parse_date(value: Any) -> str | None:
    """ISO dates and timestamps, epoch seconds or milliseconds → YYYY-MM-DD."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        seconds = value / 1000 if value > 10_000_000_000 else value
        return dt.datetime.fromtimestamp(seconds, tz=dt.UTC).date().isoformat()
    text = str(value).strip()
    if not text:
        return None
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d.%m.%Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def apply(record: dict[str, Any], mapping: list[dict[str, Any]]) -> dict[str, Any]:
    """One record as an API payload for the module: built-in fields, and `custom_fields`."""
    out: dict[str, Any] = {}
    custom: dict[str, Any] = {}
    for rule in mapping:
        target = str(rule.get("target", ""))
        if not target:
            continue
        source = str(rule.get("source", ""))
        raw = get_path(record, source) if source else _MISSING
        value = transform(raw, str(rule.get("transform") or "none"), str(rule.get("default") or ""))
        if value is _MISSING:
            continue
        if value is None or value == "":
            continue
        if target.startswith("custom_fields."):
            custom[target.split(".", 1)[1]] = value
        else:
            out[target] = value
    if custom:
        out["custom_fields"] = custom
    return out


def check(sample: dict[str, Any] | None, mapping: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each rule: whether its source exists in the first record, and the value it would give."""
    result = []
    for rule in mapping:
        source = str(rule.get("source", ""))
        raw = get_path(sample, source) if sample is not None and source else _MISSING
        value = transform(raw, str(rule.get("transform") or "none"), str(rule.get("default") or ""))
        result.append(
            {
                "source": source,
                "target": rule.get("target", ""),
                "found": found(raw),
                "sample": None if value is _MISSING else value,
            }
        )
    return result
