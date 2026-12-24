"""R3-6 library builder: a draft library edited in the app, published as a stored library.

A draft holds the library document itself, the same structure as an uploaded YAML file. Publishing
dumps it to YAML and stores it through `services.store`, the path an upload takes. A published
draft is therefore exactly the same library uploaded as YAML, with the same checks. The version is
the next one for its URN, and a loaded library is then updated with R2-5's update, keeping every
audit result.
"""

from __future__ import annotations

import copy
import re
from typing import Any

import yaml

from library import services
from library.models import StoredLibrary

SLUG = re.compile(r"[^a-z0-9]+")


def slug(text: str) -> str:
    return SLUG.sub("-", text.lower()).strip("-")[:60] or "library"


def blank(name: str, provider: str = "") -> dict[str, Any]:
    """A new library: one framework with no requirements yet."""
    key = slug(name)
    return {
        "urn": f"urn:custom:risk:library:{key}",
        "locale": "en",
        "ref_id": key,
        "name": name,
        "description": "",
        "copyright": "",
        "version": 1,
        "provider": provider,
        "packager": "",
        "objects": {
            "framework": {
                "urn": f"urn:custom:risk:framework:{key}",
                "ref_id": key,
                "name": name,
                "requirement_nodes": [],
            }
        },
    }


OBJECT_URN = re.compile(r"^urn:[a-z0-9-]+:risk:([a-z_]+):(.+)$")


def as_new(content: dict[str, Any], name: str, provider: str) -> dict[str, Any]:
    """A copy made into a library of its own: every URN it defines moves under the new key, and
    every reference to one follows, so the copy loads beside the original without a clash."""
    fresh = blank(name, provider or str(content.get("provider") or ""))
    key = fresh["ref_id"]
    renamed: dict[str, str] = {
        str(content.get("urn")): fresh["urn"],
    }
    framework = (content.get("objects") or {}).get("framework")
    if isinstance(framework, dict) and isinstance(framework.get("urn"), str):
        renamed[framework["urn"]] = fresh["objects"]["framework"]["urn"]

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            urn = value.get("urn")
            if isinstance(urn, str) and urn not in renamed and (match := OBJECT_URN.match(urn)):
                renamed[urn] = f"urn:custom:risk:{match[1]}:{key}:{match[2]}"
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    def rewrite(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: rewrite(v) for k, v in value.items()}
        if isinstance(value, list):
            return [rewrite(v) for v in value]
        if isinstance(value, str):
            return renamed.get(value, value)
        return value

    collect(content.get("objects"))
    doc = rewrite(copy.deepcopy(content))
    doc.update({k: fresh[k] for k in ("ref_id", "name", "version", "provider")})
    return doc


def from_stored(stored: StoredLibrary) -> dict[str, Any]:
    """A copy of a stored library, to edit as its next version (or as a new library)."""
    doc, _ = services.parse(stored.content.encode("utf-8"))
    return doc


def next_version(urn: str) -> int:
    latest = (
        StoredLibrary.objects.filter(urn=urn).order_by("-version").values_list("version", flat=True).first()
    )
    return (latest or 0) + 1


def prepared(content: dict[str, Any]) -> dict[str, Any]:
    """The document as it will be published: the next version, nodes' depth from the tree."""
    doc = copy.deepcopy(content)
    if isinstance(doc.get("urn"), str):
        doc["version"] = next_version(doc["urn"])
    framework = (doc.get("objects") or {}).get("framework")
    if isinstance(framework, dict) and isinstance(framework.get("requirement_nodes"), list):
        depth: dict[str, int] = {}
        for node in framework["requirement_nodes"]:
            if not isinstance(node, dict):
                continue
            parent = node.get("parent_urn")
            node["depth"] = depth.get(parent, 0) + 1 if parent else 1
            if isinstance(node.get("urn"), str):
                depth[node["urn"]] = node["depth"]
    return doc


def errors_of(content: dict[str, Any]) -> list[str]:
    """What stops the draft from being published, in the upload's own words."""
    if not isinstance(content, dict):
        return ["The draft must be one library object."]
    return services.validate(prepared(content))


def to_yaml(content: dict[str, Any]) -> bytes:
    return yaml.safe_dump(prepared(content), allow_unicode=True, sort_keys=False, width=100).encode("utf-8")


def publish(content: dict[str, Any]) -> StoredLibrary:
    errors = errors_of(content)
    if errors:
        raise services.LibraryError(errors)
    return services.store(to_yaml(content))
