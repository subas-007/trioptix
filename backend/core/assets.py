"""Asset rules (Spec §6.7; LG-18 hierarchy, LG-19 DR objectives, FR-AST-03/05 objectives)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from django.db.models.functions import Lower

from core.models import Asset

OBJECTIVES = ("confidentiality", "integrity", "availability", "proof", "authenticity", "privacy", "safety")
DRO_KEYS = ("rpo", "rto", "mtd")  # ordered: rpo ≤ rto ≤ mtd
MAX_OBJECTIVE = 4
# FR-AST-05: how a stored 0-4 value is shown. Display only; storage never changes.
DISPLAY_SCALES: dict[str, list[Any]] = {
    "0-3": [0, 1, 2, 3, 3],
    "1-4": [1, 2, 3, 4, 4],
    "0-4": [0, 1, 2, 3, 4],
    "1-5": [1, 2, 3, 4, 5],
    "FIPS-199": ["low", "low", "moderate", "high", "high"],
}

NAME_TAKEN = "An asset with this name already exists in this domain."
PRIMARY_NO_PARENTS = "A primary asset cannot have parent assets."
SELF_PARENT = "An asset cannot be its own parent."
SUPPORTING_NO_OBJECTIVES = (
    "Only primary assets have security objectives; supporting assets inherit them from their primary parents."
)
OBJECTIVES_SHAPE = (
    'Give {"objectives": {"<name>": {"value": 0-4, "is_enabled": true|false}}} with names from: '
    + ", ".join(OBJECTIVES)
    + "."
)
DRO_SHAPE = 'Give {"objectives": {"rpo"|"rto"|"mtd": {"value": seconds}}}, with whole seconds of 0 or more.'
DRO_ORDER = "Recovery objectives must satisfy RPO ≤ RTO ≤ MTD."


def cycle_message(names: Iterable[str]) -> str:
    return f"This would create a cycle: {', '.join(sorted(names))} already depends on this asset."


def name_taken(folder_id: Any, name: str, exclude_pk: Any = None) -> bool:
    qs = Asset.objects.annotate(lname=Lower("name")).filter(folder_id=folder_id, lname=name.lower())
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


# --- hierarchy (LG-18) ---------------------------------------------------------------------------


class Graph:
    """Every parent edge, read once. Assets number in the thousands at most in R1."""

    def __init__(self) -> None:
        self.parents: dict[Any, set[Any]] = defaultdict(set)
        for child, parent in Asset.parent_assets.through.objects.values_list("from_asset_id", "to_asset_id"):
            self.parents[child].add(parent)

    def ancestors(self, start: Iterable[Any]) -> set[Any]:
        seen: set[Any] = set()
        stack = list(start)
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            stack.extend(self.parents.get(node, ()))
        return seen


def parent_errors(asset_pk: Any, asset_type: str, parents: list[Asset]) -> list[str]:
    """PARENTS_OK: none on primaries, no self-link, no cycle through the existing graph."""
    if not parents:
        return []
    if asset_type == Asset.Type.PRIMARY:
        return [PRIMARY_NO_PARENTS]
    if asset_pk is None:
        return []  # a new asset has no children yet, so it cannot close a cycle
    if any(p.pk == asset_pk for p in parents):
        return [SELF_PARENT]
    graph = Graph()
    graph.parents.pop(asset_pk, None)  # the links being replaced
    looping = [p for p in parents if asset_pk in graph.ancestors([p.pk])]
    return [cycle_message(p.name for p in looping)] if looping else []


# --- objectives (FR-AST-03, LG-19) ---------------------------------------------------------------


def clean_security_objectives(value: Any) -> dict[str, Any] | None:
    """The stored shape, or None when the value is not acceptable."""
    if value in (None, {}):
        return {}
    if not isinstance(value, dict) or set(value) - {"objectives"}:
        return None
    objectives = value.get("objectives") or {}
    if not isinstance(objectives, dict) or set(objectives) - set(OBJECTIVES):
        return None
    out: dict[str, Any] = {}
    for name in OBJECTIVES:
        if name not in objectives:
            continue
        item = objectives[name]
        if not isinstance(item, dict) or set(item) - {"value", "is_enabled"}:
            return None
        level = item.get("value", 0)
        enabled = item.get("is_enabled", True)
        if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= MAX_OBJECTIVE:
            return None
        if not isinstance(enabled, bool):
            return None
        out[name] = {"value": level, "is_enabled": enabled}
    return {"objectives": out} if out else {}


def clean_dr_objectives(value: Any) -> tuple[dict[str, Any] | None, str | None]:
    """(stored shape, None) or (None, error)."""
    if value in (None, {}):
        return {}, None
    if not isinstance(value, dict) or set(value) - {"objectives"}:
        return None, DRO_SHAPE
    objectives = value.get("objectives") or {}
    if not isinstance(objectives, dict) or set(objectives) - set(DRO_KEYS):
        return None, DRO_SHAPE
    seconds: dict[str, int] = {}
    for key in DRO_KEYS:
        item = objectives.get(key)
        if item is None:
            continue
        raw = item.get("value") if isinstance(item, dict) and not set(item) - {"value"} else "bad"
        if raw is None:
            continue
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
            return None, DRO_SHAPE
        seconds[key] = raw
    if not dro_ok(seconds.get("rpo"), seconds.get("rto"), seconds.get("mtd")):
        return None, DRO_ORDER
    return ({"objectives": {k: {"value": v} for k, v in seconds.items()}} if seconds else {}), None


def dro_ok(rpo: int | None, rto: int | None, mtd: int | None) -> bool:
    """LG-19: every pair that is set is in order."""
    pairs = ((rpo, rto), (rto, mtd), (rpo, mtd))
    return all(a <= b for a, b in pairs if a is not None and b is not None)


def enabled_objectives(value: dict[str, Any]) -> dict[str, int]:
    objectives = (value or {}).get("objectives") or {}
    return {
        name: item["value"]
        for name, item in objectives.items()
        if isinstance(item, dict) and item.get("is_enabled", True)
    }


class Effective:
    """FR-AST-03: a primary asset's own enabled objectives; a supporting asset's are the maximum, per
    objective, over its primary ancestors. Built once per request for a whole list."""

    def __init__(self) -> None:
        self.graph = Graph()
        self.primary = {
            pk: enabled_objectives(obj)
            for pk, obj in Asset.objects.filter(type=Asset.Type.PRIMARY).values_list(
                "pk", "security_objectives"
            )
        }

    def of(self, asset: Asset) -> dict[str, int]:
        if asset.type == Asset.Type.PRIMARY:
            return enabled_objectives(asset.security_objectives)
        best: dict[str, int] = {}
        for pk in self.graph.ancestors(self.graph.parents.get(asset.pk, ())):
            for name, level in self.primary.get(pk, {}).items():
                best[name] = max(best.get(name, 0), level)
        return {name: best[name] for name in OBJECTIVES if name in best}
