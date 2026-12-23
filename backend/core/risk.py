"""Risk rules (Spec §7.8, §12; LG-20 level computation and warning, LG-21 high risk)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from django.db import transaction

from core.models import RiskAssessment, RiskScenario

NOT_RATED = RiskScenario.NOT_RATED
STAGES = ("inherent", "current", "residual")
RESIDUAL_ABOVE_CURRENT = "residual_above_current"

MATRIX_IMMUTABLE = "The risk matrix of a risk assessment cannot be changed."
MATRIX_DISABLED = "This risk matrix is disabled."
ASSESSMENT_IMMUTABLE = "A scenario cannot be moved to another risk assessment."
NAME_VERSION_TAKEN = "A risk assessment with this name and version already exists on this perimeter."
SCENARIO_NAME_TAKEN = "A scenario with this name already exists in this risk assessment."
LOCKED = "Risk assessment is locked."


def out_of_range(axis: str, size: int) -> str:
    return f"Choose a {axis} between 0 and {size - 1}, or -1 for not rated."


def tolerance_out_of_range(size: int) -> str:
    return f"Choose a risk level between 0 and {size - 1}, or leave it empty."


def sizes(definition: dict[str, Any]) -> tuple[int, int, int]:
    return (
        len(definition.get("probability") or []),
        len(definition.get("impact") or []),
        len(definition.get("risk") or []),
    )


def level(definition: dict[str, Any], p: int, i: int) -> int:
    """LG-20: −1 when either side is not rated, else grid[p][i]."""
    if p < 0 or i < 0:
        return NOT_RATED
    return int(definition["grid"][p][i])


def apply_levels(scenario: RiskScenario, definition: dict[str, Any]) -> None:
    for stage in STAGES:
        p, i = getattr(scenario, f"{stage}_proba"), getattr(scenario, f"{stage}_impact")
        setattr(scenario, f"{stage}_level", level(definition, p, i))


def recompute(scenarios: Iterable[RiskScenario]) -> int:
    """The bulk path (LG-20): recompute and write levels without one save() per scenario."""
    batch = list(scenarios)
    definitions: dict[Any, dict[str, Any]] = {}
    for scenario in batch:
        ra_id = scenario.risk_assessment_id
        if ra_id not in definitions:
            definitions[ra_id] = (
                RiskAssessment.objects.select_related("risk_matrix").get(pk=ra_id).risk_matrix.json_definition
            )
        apply_levels(scenario, definitions[ra_id])
    RiskScenario.objects.bulk_update(batch, [f"{s}_level" for s in STAGES])
    return len(batch)


def range_errors(definition: dict[str, Any], values: dict[str, int]) -> dict[str, list[str]]:
    """VALID(p, i): −1 ≤ p ≤ |probability|−1 and −1 ≤ i ≤ |impact|−1, per field given."""
    n_proba, n_impact, _ = sizes(definition)
    errors: dict[str, list[str]] = {}
    for field, value in values.items():
        axis, size = ("probability", n_proba) if field.endswith("_proba") else ("impact", n_impact)
        if not NOT_RATED <= value <= size - 1:
            errors[field] = [out_of_range(axis, size)]
    return errors


def warnings(scenario: RiskScenario) -> list[str]:
    """WARN_RESIDUAL: residual above current, both rated. Never blocks the save."""
    current, residual = scenario.current_level, scenario.residual_level
    if current != NOT_RATED and residual != NOT_RATED and residual > current:
        return [RESIDUAL_ABOVE_CURRENT]
    return []


def risk_item(definition: dict[str, Any], level_id: int) -> dict[str, Any] | None:
    if level_id == NOT_RATED:
        return None
    levels = definition.get("risk") or []
    for item in levels:
        if item.get("id") == level_id:
            # levels_count lets a client place the level on its own colour scale (low … critical).
            return {
                **{k: item.get(k) for k in ("id", "abbreviation", "name", "hexcolor")},
                "levels_count": len(levels),
            }
    return None


def high_threshold(definition: dict[str, Any], tolerance: int | None) -> int | None:
    """LG-21 T(s): tolerance + 1 when set, else the index of the level named "High", else None."""
    if tolerance is not None:
        return tolerance + 1
    for index, item in enumerate(definition.get("risk") or []):
        if str(item.get("name", "")).strip().lower() == "high":
            return index
    return None


# --- matrix endpoint (FR-RSK-05) ------------------------------------------------------------------


def matrix_cells(definition: dict[str, Any], scenarios: Iterable[RiskScenario]) -> dict[str, Any]:
    n_proba, n_impact, _ = sizes(definition)
    cells: dict[tuple[int, int], dict[str, Any]] = {
        (p, i): {
            "probability": p,
            "impact": i,
            "level": level(definition, p, i),
            "current": [],
            "residual": [],
        }
        for p in range(n_proba)
        for i in range(n_impact)
    }
    unrated: dict[str, list[str]] = {"current": [], "residual": []}
    for scenario in scenarios:
        for stage in ("current", "residual"):
            key = (getattr(scenario, f"{stage}_proba"), getattr(scenario, f"{stage}_impact"))
            if key in cells:
                cells[key][stage].append(str(scenario.pk))
            else:
                unrated[stage].append(str(scenario.pk))
    return {"cells": list(cells.values()), "unrated": unrated}


# --- CSV (FR-RSK-05) ------------------------------------------------------------------------------

SCENARIO_CSV_HEADER = (
    "ref_id",
    "name",
    "description",
    "assets",
    "threats",
    "vulnerabilities",
    "existing_applied_controls",
    "applied_controls",
    "inherent_probability",
    "inherent_impact",
    "inherent_level",
    "current_probability",
    "current_impact",
    "current_level",
    "residual_probability",
    "residual_impact",
    "residual_level",
    "treatment",
    "strength_of_knowledge",
    "qualifications",
    "owner",
    "target_treatment_date",
    "justification",
    "updated_at",
)


def _scale_name(definition: dict[str, Any], axis: str, value: int) -> str:
    if value == NOT_RATED:
        return ""
    items = definition.get(axis) or []
    return str(items[value].get("name", value)) if 0 <= value < len(items) else str(value)


def _names(objects: Iterable[Any]) -> str:
    return "; ".join(sorted(str(o) for o in objects))


def scenario_csv_rows(
    definition: dict[str, Any], scenarios: Iterable[RiskScenario]
) -> Iterator[dict[str, Any]]:
    for s in scenarios:
        row: dict[str, Any] = {
            "ref_id": s.ref_id,
            "name": s.name,
            "description": s.description,
            "assets": _names(s.assets.all()),
            "threats": _names(s.threats.all()),
            "vulnerabilities": _names(s.vulnerabilities.all()),
            "existing_applied_controls": _names(s.existing_applied_controls.all()),
            "applied_controls": _names(s.applied_controls.all()),
            "treatment": s.get_treatment_display(),
            "strength_of_knowledge": s.get_strength_of_knowledge_display(),
            "qualifications": "; ".join(s.qualifications or []),
            "owner": _names(s.owner.all()),
            "target_treatment_date": s.target_treatment_date.isoformat() if s.target_treatment_date else "",
            "justification": s.justification,
            "updated_at": s.updated_at.isoformat(),
        }
        for stage in STAGES:
            row[f"{stage}_probability"] = _scale_name(definition, "probability", getattr(s, f"{stage}_proba"))
            row[f"{stage}_impact"] = _scale_name(definition, "impact", getattr(s, f"{stage}_impact"))
            item = risk_item(definition, getattr(s, f"{stage}_level"))
            row[f"{stage}_level"] = item["name"] if item else ""
        yield row


@transaction.atomic
def sync_folder(assessment: RiskAssessment) -> None:
    """Scenarios live in their assessment's domain (Spec §6.7)."""
    assessment.risk_scenarios.exclude(folder_id=assessment.folder_id).update(folder_id=assessment.folder_id)
