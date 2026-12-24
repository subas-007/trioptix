"""Analytics overview (Spec §12, FR-RPT-01, LG-21). Every count is over the caller's viewable ids,
narrowed to a folder's subtree when one is given."""

from __future__ import annotations

import datetime
from collections import Counter, defaultdict
from typing import Any

from django.db.models import Count, Q, QuerySet

from core import clock, compliance, controls, risk
from core.models import (
    AppliedControl,
    ComplianceAssessment,
    Evidence,
    RequirementAssessment,
    RequirementAssignment,
    RiskAssessment,
    RiskScenario,
)
from iam import rbac
from iam.models import Folder

LIST_SIZE = 10
TOP_AUDITS = 5
EXPIRING_DAYS = 30


def subtree_ids(folder: Folder) -> set[Any]:
    return {folder.pk, *folder.get_descendants().values_list("pk", flat=True)}


def scoped(user: Any, model: type[Any], folders: set[Any] | None) -> QuerySet[Any]:
    qs = model.objects.filter(pk__in=rbac.viewable_ids(user, model))
    if folders is not None:
        qs = qs.filter(**{f"{rbac.iam_folder_path(model)}__in": folders})
    return qs


def _counts(qs: QuerySet[Any], field: str) -> dict[str, int]:
    return {
        str(k): n for k, n in qs.order_by().values_list(field).annotate(n=Count("pk")).values_list(field, "n")
    }


def _ref(obj: Any) -> dict[str, Any]:
    return {"id": str(obj.pk), "ref_id": getattr(obj, "ref_id", ""), "name": obj.name}


def audits_block(user: Any, folders: set[Any] | None) -> dict[str, Any]:
    qs = scoped(user, ComplianceAssessment, folders)
    live = qs.exclude(status=ComplianceAssessment.Status.DEPRECATED).annotate(
        **compliance.metric_annotations()
    )
    progresses = [compliance.summary(a)["progress"] for a in live]
    top = []
    for audit in live.order_by("-updated_at")[:TOP_AUDITS]:
        figures = compliance.summary(audit)
        top.append(
            {
                **_ref(audit),
                "status": audit.status,
                "progress": figures["progress"],
                "compliance_percentage": figures["compliance_percentage"],
            }
        )
    return {
        "count": qs.count(),
        "by_status": _counts(qs, "status"),
        "avg_progress": round(sum(progresses) / len(progresses)) if progresses else None,
        "top": top,
    }


def requirements_block(user: Any, folders: set[Any] | None) -> dict[str, Any]:
    """Results over A (assessable ∧ selected) of the viewable audits that are not deprecated."""
    audits = scoped(user, ComplianceAssessment, folders).exclude(
        status=ComplianceAssessment.Status.DEPRECATED
    )
    in_a = RequirementAssessment.objects.filter(
        compliance_assessment__in=audits, requirement__assessable=True, selected=True
    )
    by_result = {value: 0 for value, _ in RequirementAssessment.Result.choices}
    by_result.update(_counts(in_a, "result"))
    return {"by_result": by_result}


def _control_item(control: AppliedControl) -> dict[str, Any]:
    return {
        **_ref(control),
        "status": control.status,
        "eta": control.eta.isoformat() if control.eta else None,
    }


def controls_block(user: Any, folders: set[Any] | None, today: datetime.date) -> dict[str, Any]:
    qs = scoped(user, AppliedControl, folders)
    overdue = qs.filter(controls.overdue_q(today)).order_by("eta", "ref_id")
    upcoming = qs.filter(controls.upcoming_q(today)).order_by("eta", "ref_id")
    return {
        "by_status": _counts(qs, "status"),
        "overdue": {"count": overdue.count(), "items": [_control_item(c) for c in overdue[:LIST_SIZE]]},
        "upcoming": {"count": upcoming.count(), "items": [_control_item(c) for c in upcoming[:LIST_SIZE]]},
    }


def risks_block(user: Any, folders: set[Any] | None) -> dict[str, Any]:
    scenarios = scoped(user, RiskScenario, folders).select_related("risk_assessment__risk_matrix")
    per_matrix: dict[Any, dict[str, Any]] = {}
    cell_counts: dict[Any, Counter[tuple[int, int]]] = defaultdict(Counter)
    high: list[RiskScenario] = []
    for s in scenarios:
        matrix = s.risk_assessment.risk_matrix
        definition = matrix.json_definition
        entry = per_matrix.setdefault(
            matrix.pk,
            {
                "risk_matrix": {"id": str(matrix.pk), "str": str(matrix)},
                "definition": definition,
                "levels": [
                    {**(risk.risk_item(definition, item["id"]) or {}), "count": 0}
                    for item in definition.get("risk") or []
                ],
                "unrated": 0,
            },
        )
        if s.current_level == risk.NOT_RATED:
            entry["unrated"] += 1
        else:
            for level in entry["levels"]:
                if level["id"] == s.current_level:
                    level["count"] += 1
            cell_counts[matrix.pk][(s.current_proba, s.current_impact)] += 1
        threshold = risk.high_threshold(definition, s.risk_assessment.risk_tolerance)
        if threshold is not None and s.current_level != risk.NOT_RATED and s.current_level >= threshold:
            high.append(s)
    for pk, entry in per_matrix.items():
        entry["cells"] = [
            {"probability": p, "impact": i, "count": n} for (p, i), n in sorted(cell_counts[pk].items())
        ]
    high.sort(key=lambda s: (-s.current_level, s.ref_id))
    by_treatment = {value: 0 for value, _ in RiskScenario.Treatment.choices}
    by_treatment.update(_counts(scenarios, "treatment"))
    return {
        "count": scenarios.count(),
        "by_current_level": list(per_matrix.values()),
        "high": {
            "count": len(high),
            "items": [
                {
                    **_ref(s),
                    "risk_assessment": {"id": str(s.risk_assessment_id), "str": str(s.risk_assessment)},
                    "current_level": risk.risk_item(
                        s.risk_assessment.risk_matrix.json_definition, s.current_level
                    ),
                }
                for s in high[:LIST_SIZE]
            ],
        },
        "by_treatment": by_treatment,
    }


def high_q(user: Any) -> Q:
    """The LG-21 set as a filter, for the "high risks" drill-down list."""
    q = Q(pk__in=[])
    for pk, tolerance, definition in RiskAssessment.objects.filter(
        pk__in=rbac.viewable_ids(user, RiskAssessment)
    ).values_list("pk", "risk_tolerance", "risk_matrix__json_definition"):
        threshold = risk.high_threshold(definition, tolerance)
        if threshold is not None:
            q |= Q(risk_assessment_id=pk, current_level__gte=threshold)
    return q


def evidences_block(user: Any, folders: set[Any] | None, today: datetime.date) -> dict[str, int]:
    qs = scoped(user, Evidence, folders)
    horizon = today + datetime.timedelta(days=EXPIRING_DAYS)
    return {
        "expired": qs.filter(expiry_date__lt=today).count(),
        "expiring_30d": qs.filter(expiry_date__gte=today, expiry_date__lte=horizon).count(),
    }


def assignments_block(user: Any, folders: set[Any] | None) -> dict[str, Any]:
    """The caller's own open assignments (started, not closed), by status."""
    qs = scoped(user, RequirementAssignment, folders).filter(
        RequirementAssignment.assigned_to(user),
        status__in=set(rbac.ASSIGNMENT_VISIBLE_STATUSES) - {RequirementAssignment.Status.CLOSED},
    )
    return {"mine": {"count": qs.count(), "by_status": _counts(qs, "status")}}


def overview(user: Any, folder: Folder | None = None) -> dict[str, Any]:
    folders = subtree_ids(folder) if folder is not None else None
    today = clock.today()
    return {
        "today": today.isoformat(),
        "folder": {"id": str(folder.pk), "str": str(folder)} if folder is not None else None,
        "audits": audits_block(user, folders),
        "requirements": requirements_block(user, folders),
        "controls": controls_block(user, folders, today),
        "risks": risks_block(user, folders),
        "evidences": evidences_block(user, folders, today),
        "assignments": assignments_block(user, folders),
    }
