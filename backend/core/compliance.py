"""Audit services (Spec §6.5, §7.5): creation with requirement assessments, IGs, baseline."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.db.models import Count, F, Q, Sum

from core.models import ComplianceAssessment, RequirementAssessment
from core.services import next_ref_id
from library.models import Framework

# FR-CMP-04: what a baseline copies per requirement: these fields, then these links.
BASELINE_FIELDS = ("result", "status", "score", "is_scored", "observation")
BASELINE_LINKS = ("applied_controls", "evidences")


def framework_groups(framework: Framework) -> list[str]:
    return [str(g["ref_id"]) for g in framework.implementation_groups_definition or [] if "ref_id" in g]


def default_groups(framework: Framework) -> list[str] | None:
    """FR-CMP-03: the groups marked default_selected; null (= all) when the framework has none."""
    chosen = [
        str(g["ref_id"])
        for g in framework.implementation_groups_definition or []
        if g.get("default_selected")
    ]
    return chosen or None


def is_selected(node_groups: Iterable[str] | None, selection: Iterable[str] | None) -> bool:
    """§7.5: no groups on the node, no selection, or the two sets intersect."""
    groups = set(node_groups or ())
    return not groups or selection is None or bool(groups & set(selection))


@transaction.atomic
def create_audit(data: dict[str, Any], baseline: ComplianceAssessment | None = None) -> ComplianceAssessment:
    """FR-CMP-01/02/04: the audit and one requirement assessment per node, in one transaction."""
    many = {k: data.pop(k) for k in ("authors", "reviewers", "filtering_labels") if k in data}
    framework: Framework = data["framework"]
    data.pop("folder", None)
    folder = data["perimeter"].folder
    if "selected_implementation_groups" not in data:
        data["selected_implementation_groups"] = default_groups(framework)
    audit = ComplianceAssessment(
        **data,
        folder=folder,
        min_score=framework.min_score,
        max_score=framework.max_score,
        scores_definition=framework.scores_definition,
    )
    if not audit.ref_id:
        audit.ref_id = next_ref_id(ComplianceAssessment, folder, ComplianceAssessment.REF_ID_PREFIX)
    audit.save()
    for name, values in many.items():
        getattr(audit, name).set(values)

    selection = audit.selected_implementation_groups
    copied = (
        {ra.requirement_id: ra for ra in RequirementAssessment.objects.filter(compliance_assessment=baseline)}
        if baseline is not None
        else {}
    )
    rows = []
    for node in framework.requirement_nodes.filter(is_published=True).order_by("order_id"):
        ra = RequirementAssessment(
            compliance_assessment=audit,
            requirement=node,
            folder=folder,
            selected=is_selected(node.implementation_groups, selection),
        )
        source = copied.get(node.pk)
        if source is not None:
            for field in BASELINE_FIELDS:
                setattr(ra, field, getattr(source, field))
        rows.append(ra)
    RequirementAssessment.objects.bulk_create(rows)
    if copied:
        copy_links({ra.requirement_id: ra for ra in rows}, copied)
    return audit


def copy_links(targets: dict[Any, RequirementAssessment], sources: dict[Any, RequirementAssessment]) -> None:
    """FR-CMP-04: the baseline's linked controls (and evidences) per requirement, in bulk."""
    source_ids = [ra.pk for ra in sources.values()]
    for name in BASELINE_LINKS:
        field: Any = RequirementAssessment._meta.get_field(name)
        through = field.remote_field.through
        own = field.m2m_column_name()  # the requirement assessment column
        rel = field.m2m_reverse_name()  # the linked object column
        by_source: dict[Any, list[Any]] = {}
        for ra_id, linked_id in through.objects.filter(**{f"{own}__in": source_ids}).values_list(own, rel):
            by_source.setdefault(ra_id, []).append(linked_id)
        rows = [
            through(**{own: targets[req].pk, rel: linked_id})
            for req, source in sources.items()
            if req in targets
            for linked_id in by_source.get(source.pk, [])
        ]
        through.objects.bulk_create(rows, ignore_conflicts=True)


def apply_groups(audit: ComplianceAssessment) -> None:
    """FR-CMP-03: recompute `selected` for every requirement; nothing is ever deleted."""
    selection = audit.selected_implementation_groups
    changed = []
    for ra in audit.requirement_assessments.filter(archived=False).select_related("requirement"):
        wanted = is_selected(ra.requirement.implementation_groups, selection)
        if ra.selected != wanted:
            ra.selected = wanted
            changed.append(ra)
    RequirementAssessment.objects.bulk_update(changed, ["selected"])


# --- metrics (§7.1–7.4, LG-09; ADR-0007 half-up rounding) -------------------------------------


def round_half_up(value: float | Decimal, places: int = 0) -> Decimal:
    exp = Decimal(1).scaleb(-places)
    return Decimal(str(value)).quantize(exp, rounding=ROUND_HALF_UP)


def metric_annotations() -> dict[str, Any]:
    """Counts over A(audit) = assessable ∧ selected, as queryset annotations (list and detail)."""
    in_a = Q(requirement_assessments__requirement__assessable=True, requirement_assessments__selected=True)
    result = "requirement_assessments__result"
    scored = in_a & Q(requirement_assessments__is_scored=True, requirement_assessments__score__isnull=False)
    scored &= ~Q(**{result: RequirementAssessment.Result.NOT_APPLICABLE})
    weight = F("requirement_assessments__requirement__weight")
    return {
        "requirements_count": Count(
            "requirement_assessments", filter=Q(requirement_assessments__requirement__assessable=True)
        ),
        "selected_count": Count("requirement_assessments", filter=in_a),
        "assessed_count": Count(
            "requirement_assessments",
            filter=in_a & ~Q(**{result: RequirementAssessment.Result.NOT_ASSESSED}),
        ),
        "compliant_count": Count(
            "requirement_assessments", filter=in_a & Q(**{result: RequirementAssessment.Result.COMPLIANT})
        ),
        "not_applicable_count": Count(
            "requirement_assessments",
            filter=in_a & Q(**{result: RequirementAssessment.Result.NOT_APPLICABLE}),
        ),
        "weighted_score": Sum(F("requirement_assessments__score") * weight, filter=scored),
        "score_weight": Sum(weight, filter=scored),
    }


def progress(selected: int, assessed: int) -> int:
    return 0 if selected == 0 else int(round_half_up(100 * Decimal(assessed) / selected))


def compliance_percentage(selected: int, compliant: int, not_applicable: int) -> int | None:
    base = selected - not_applicable
    return None if base == 0 else int(round_half_up(100 * Decimal(compliant) / base))


def average_score(weighted: int | None, weight: int | None) -> float | None:
    if not weight:
        return None
    return float(round_half_up(Decimal(weighted or 0) / weight, 1))


def summary(audit: Any) -> dict[str, Any]:
    """The headline figures from an audit carrying metric_annotations()."""
    return {
        "progress": progress(audit.selected_count, audit.assessed_count),
        "compliance_percentage": compliance_percentage(
            audit.selected_count, audit.compliant_count, audit.not_applicable_count
        ),
        "score": average_score(audit.weighted_score, audit.score_weight),
    }


def audit_progress(audit: ComplianceAssessment) -> int:
    in_a = audit.requirement_assessments.filter(requirement__assessable=True, selected=True)
    return progress(in_a.count(), in_a.exclude(result=RequirementAssessment.Result.NOT_ASSESSED).count())


def metrics(audit: ComplianceAssessment) -> dict[str, Any]:
    """FR-CMP-06: GET /compliance-assessments/{id}/metrics/."""
    in_a = audit.requirement_assessments.filter(requirement__assessable=True, selected=True)
    by_result = dict(in_a.values_list("result").annotate(n=Count("id")).values_list("result", "n"))
    by_status = dict(in_a.values_list("status").annotate(n=Count("id")).values_list("status", "n"))
    scored = in_a.filter(is_scored=True, score__isnull=False).exclude(
        result=RequirementAssessment.Result.NOT_APPLICABLE
    )
    sums = scored.aggregate(
        weighted=Sum(F("score") * F("requirement__weight")), weight=Sum("requirement__weight")
    )
    selected = sum(by_result.values())
    results = {r: by_result.get(r, 0) for r in RequirementAssessment.Result.values}
    return {
        "assessable_count": selected,
        "progress": progress(selected, selected - results[RequirementAssessment.Result.NOT_ASSESSED]),
        "results": results,
        "compliance_percentage": compliance_percentage(
            selected, results["compliant"], results["not_applicable"]
        ),
        "score": average_score(sums["weighted"], sums["weight"]),
        "statuses": {s: by_status.get(s, 0) for s in RequirementAssessment.Status.values},
    }


# --- audit export (FR-CMP-11) -----------------------------------------------------------------

AUDIT_CSV_HEADER = (
    "ref_id",
    "name",
    "section",
    "selected",
    "result",
    "status",
    "score",
    "observation",
    "applied_controls",
    "evidences",
    "review_state",
    "review_observation",
    "updated_at",
)


def audit_csv_rows(
    audit: ComplianceAssessment, visible: Iterable[RequirementAssessment]
) -> list[dict[str, Any]]:
    """One row per assessable requirement the caller may view, in framework order (UAT-CMP-10).

    `section` names the top-level section the requirement sits in, so the file can be grouped.
    """
    from core.questions import describe
    from library.models import RequirementNode

    nodes = {n.urn: n for n in RequirementNode.objects.filter(framework_id=audit.framework_id)}

    def section_of(node: Any) -> str:
        top = node
        for _ in range(50):
            parent = nodes.get(top.parent_urn)
            if parent is None:
                break
            top = parent
        return "" if top is node else " ".join(filter(None, [top.ref_id, top.name]))

    rows = []
    for ra in visible:
        node = ra.requirement
        if not node.assessable:
            continue
        rows.append(
            {
                "ref_id": node.ref_id,
                "name": node.name,
                "section": section_of(node),
                "selected": ra.selected,
                "result": ra.result,
                "status": ra.status,
                "score": ra.score if ra.is_scored else None,
                "observation": ra.observation,
                "applied_controls": [c.name for c in ra.applied_controls.all()],
                # R2-7: the report's gaps list each control with its status, owners and ETA.
                "control_details": [
                    {
                        "ref_id": c.ref_id,
                        "name": c.name,
                        "status": c.status,
                        "eta": c.eta.isoformat() if c.eta else "",
                        "owners": ", ".join(
                            [str(u) for u in c.owner.all()] + [t.name for t in c.owner_teams.all()]
                        ),
                    }
                    for c in ra.applied_controls.all()
                ],
                "evidences": [e.name for e in ra.evidences.all()],
                "review_state": ra.review_state,
                "review_observation": ra.review_observation,
                "updated_at": ra.updated_at.isoformat(),
                # R2-4: XLSX and PDF only (the CSV keeps its R1 columns).
                "answers": describe((node.questions or []) + (ra.local_questions or []), ra.answers),
            }
        )
    return rows
