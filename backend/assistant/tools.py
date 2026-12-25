"""R3-7: the assistant's tools. Read-only, and each one runs the list's own viewset as the person
asking: their scope, their module switches and the list's own search. There is no tool that
writes, so the model can't change anything whatever it is told.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from reporting import sources

MAX_ROWS = 20
MAX_RECORD_CHARS = 8000

KINDS = sorted(sources.SOURCES)
_KIND_HELP = ", ".join(f"{k} ({sources.SOURCES[k].label.lower()})" for k in KINDS)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_records",
        "description": (
            "Search one kind of record the person may see, by words in its name, reference or "
            f"description. Kinds: {_KIND_HELP}. An empty query lists the most recent ones. Returns "
            f"the total that match and up to {MAX_ROWS} of them, each with its id, reference, name "
            "and the link to its page."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": KINDS},
                "query": {"type": "string", "description": "Words to search for; empty for all."},
            },
            "required": ["kind", "query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_record",
        "description": (
            "Read one record the person may see, by its kind and id (from search_records): every "
            "field the record's page shows. Long records are cut short and say so."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": KINDS},
                "id": {"type": "string", "description": "The record's id."},
            },
            "required": ["kind", "id"],
            "additionalProperties": False,
        },
    },
]


class ToolError(Exception):
    """A tool call the assistant made wrongly; its message goes back to the model."""


def link(kind: str, pk: Any) -> str:
    return f"/{kind}/{pk}"


def _source(kind: Any) -> sources.Source:
    source = sources.SOURCES.get(str(kind))
    if source is None:
        raise ToolError(f"Unknown kind {kind!r}. Use one of: {', '.join(KINDS)}.")
    if not sources.module_on(source):
        raise ToolError(f"The {source.label.lower()} module is switched off.")
    return source


def _row(kind: str, obj: Any) -> dict[str, Any]:
    return {
        "id": str(obj.pk),
        "ref_id": getattr(obj, "ref_id", "") or "",
        "name": str(obj),
        "link": link(kind, obj.pk),
    }


def search_records(user: Any, kind: Any, query: Any) -> dict[str, Any]:
    source = _source(kind)
    words = str(query or "").strip()[:200]
    qs = sources.queryset(source, user, {"search": words} if words else {})
    if not words:
        qs = qs.order_by("-updated_at") if hasattr(qs.model, "updated_at") else qs
    total = qs.count()
    return {"total": total, "records": [_row(source.key, o) for o in qs[:MAX_ROWS]]}


def get_record(user: Any, kind: Any, pk: Any) -> dict[str, Any]:
    source = _source(kind)
    try:
        key = uuid.UUID(str(pk))
    except ValueError as exc:
        raise ToolError("That is not a record id; take the id from search_records.") from exc
    view = sources.view_for(source, user, {})
    obj = view.get_queryset().filter(pk=key).first()
    if obj is None:  # missing, or out of the person's scope: the same answer either way
        raise ToolError("No such record that this person may see.")
    view.action = "retrieve"
    data = json.loads(json.dumps(view.get_serializer(obj).data, default=str))
    text = json.dumps(data, ensure_ascii=False)
    record: dict[str, Any] = {**_row(source.key, obj), "fields": data}
    if len(text) > MAX_RECORD_CHARS:
        record["fields"] = text[:MAX_RECORD_CHARS]
        record["cut_short"] = True
    return record


def run(user: Any, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "search_records":
        return search_records(user, args.get("kind"), args.get("query"))
    if name == "get_record":
        return get_record(user, args.get("kind"), args.get("id"))
    raise ToolError(f"There is no tool {name!r}. The tools are read-only: search_records, get_record.")
