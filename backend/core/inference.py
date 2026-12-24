"""Inferring an audit's results from another audit (R2-5).

A target audit takes results from a source audit through the mapping sets between their two
frameworks: rules from the source's framework to the target's, and rules the other way round,
read in reverse. An audit of the same framework maps each requirement to itself.

Each rule says how the source requirement relates to the target requirement:

- **equal** or **superset**: meeting the source requirement fully covers the target one;
- **subset** or **intersect**: it covers part of it;
- **not_related**: the rule is ignored.

Read in reverse, a subset becomes a superset and a superset becomes a subset.

Results are combined per target requirement. Only source requirements that are in scope and
assessed count:

- When rules give full cover, the target is:
  - not applicable, if every covering source is not applicable;
  - compliant, if every other covering source is compliant;
  - non-compliant, if every other covering source is non-compliant;
  - partially compliant otherwise.
- With partial cover only, the target is partially compliant once some covering source is
  compliant or partially compliant. Otherwise no result is inferred.

A result is written only when the target requirement is not assessed, or its result was itself
inferred. A result set by hand is never overwritten. A written result records its source audit
(`inferred_from`), and the mark goes away when somebody sets the result by hand.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from django.db import transaction

from core import questions as qa
from core import reviews
from core.models import ComplianceAssessment, RequirementAssessment
from library.models import RequirementMappingSet, RequirementNode

R = RequirementAssessment.Result
FULL = {"equal", "superset"}
PARTIAL = {"subset", "intersect"}
INVERSE = {"subset": "superset", "superset": "subset"}
NO_MAPPING = "No mapping set links these two frameworks, so nothing can be inferred."
NA_NOTE = "Inferred as not applicable from {source}."


def mapping_sets(source_framework_id: Any, target_framework_id: Any) -> list[RequirementMappingSet]:
    return list(
        RequirementMappingSet.objects.filter(is_published=True)
        .filter(
            source_framework_id__in=[source_framework_id, target_framework_id],
            target_framework_id__in=[source_framework_id, target_framework_id],
        )
        .exclude(source_framework_id=source_framework_id, target_framework_id=source_framework_id)
        .exclude(source_framework_id=target_framework_id, target_framework_id=target_framework_id)
        .order_by("name")
    )


def _rules(source: ComplianceAssessment, target: ComplianceAssessment) -> tuple[list[Any], list[str]]:
    """(source requirement urn, target requirement urn, relationship) triples, and the sets used."""
    if source.framework_id == target.framework_id:
        urns = RequirementNode.objects.filter(framework_id=target.framework_id, assessable=True)
        return [(u, u, "equal") for u in urns.values_list("urn", flat=True)], []
    sets = mapping_sets(source.framework_id, target.framework_id)
    triples = []
    for ms in sets:
        forward = ms.source_framework_id == source.framework_id
        for rule in ms.mapping_rules or []:
            rel = rule["relationship"]
            if forward:
                triples.append((rule["source_requirement_urn"], rule["target_requirement_urn"], rel))
            else:
                triples.append(
                    (rule["target_requirement_urn"], rule["source_requirement_urn"], INVERSE.get(rel, rel))
                )
    return triples, [ms.name for ms in sets]


def combine(full: list[str], partial: list[str]) -> str | None:
    if full:
        applicable = [r for r in full if r != R.NOT_APPLICABLE]
        if not applicable:
            return str(R.NOT_APPLICABLE)
        if all(r == R.COMPLIANT for r in applicable):
            return str(R.COMPLIANT)
        if all(r == R.NON_COMPLIANT for r in applicable):
            return str(R.NON_COMPLIANT)
        return str(R.PARTIALLY_COMPLIANT)
    if any(r in (R.COMPLIANT, R.PARTIALLY_COMPLIANT) for r in partial):
        return str(R.PARTIALLY_COMPLIANT)
    return None


def plan(source: ComplianceAssessment, target: ComplianceAssessment, source_visible: Any) -> dict[str, Any]:
    """What inference would write. `source_visible` is the source assessments the caller may view."""
    triples, set_names = _rules(source, target)
    if not triples and source.framework_id != target.framework_id:
        return {"mapping_sets": [], "changes": [], "kept_manual": 0, "errors": [NO_MAPPING]}
    results = {
        str(urn): result
        for urn, result in source_visible.filter(
            compliance_assessment=source, archived=False, selected=True, requirement__assessable=True
        )
        .exclude(result=R.NOT_ASSESSED)
        .values_list("requirement__urn", "result")
    }
    full: dict[str, list[str]] = defaultdict(list)
    partial: dict[str, list[str]] = defaultdict(list)
    for src, tgt, rel in triples:
        if src in results:
            if rel in FULL:
                full[tgt].append(results[src])
            elif rel in PARTIAL:
                partial[tgt].append(results[src])

    changes = []
    kept_manual = 0
    targets = (
        RequirementAssessment.objects.filter(
            compliance_assessment=target, archived=False, requirement__assessable=True
        )
        .select_related("requirement")
        .order_by("requirement__order_id")
    )
    for ra in targets:
        urn = str(ra.requirement.urn)
        inferred = combine(full.get(urn, []), partial.get(urn, []))
        if inferred is None:
            continue
        questions = (ra.requirement.questions or []) + (ra.local_questions or [])
        manual = ra.inferred_from_id is None and ra.result != R.NOT_ASSESSED
        if manual or qa.computes_result(questions):
            kept_manual += 1
            continue
        if ra.result == inferred and ra.inferred_from_id == source.pk:
            continue
        changes.append(
            {
                "requirement_assessment": str(ra.pk),
                "ref_id": ra.requirement.ref_id,
                "name": ra.requirement.name,
                "from": ra.result,
                "to": inferred,
                "_ra": ra,
            }
        )
    return {"mapping_sets": set_names, "changes": changes, "kept_manual": kept_manual, "errors": []}


@transaction.atomic
def apply(source: ComplianceAssessment, target: ComplianceAssessment, outcome: dict[str, Any]) -> None:
    for change in outcome["changes"]:
        ra: RequirementAssessment = change["_ra"]
        ra.result = change["to"]
        ra.inferred_from = source
        fields = ["result", "inferred_from", "updated_at"]
        if ra.result == R.NOT_APPLICABLE and not (ra.observation or "").strip():
            ra.observation = NA_NOTE.format(source=source)
            fields.append("observation")
        ra.save(update_fields=fields)
    if outcome["changes"]:
        reviews.deprecate(target)


def public(outcome: dict[str, Any]) -> dict[str, Any]:
    return {
        **outcome,
        "changes": [{k: v for k, v in c.items() if not k.startswith("_")} for c in outcome["changes"]],
    }
