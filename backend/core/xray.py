"""X-ray quality checks (R2-7): records that look finished but are missing something.

Each check is a query over what the caller may view, optionally under one folder. Modules switched
off in the feature flags are skipped. A finding names the object and the list it lives in, so the
web app links straight to it.

- requirements_without_evidence: in scope, answered compliant or partially compliant, with no
  evidence, neither on the requirement nor on one of its applied controls;
- controls_without_owner: no owner and no owner team (deprecated controls left out);
- controls_without_eta: not yet active (undefined, to do, in progress, on hold) and no ETA;
- scenarios_without_treatment: treatment still open, or "mitigate" with no planned control.

Deprecated audits and risk assessments are left out: nobody works on them.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Exists, OuterRef, Q, QuerySet

from core.analytics import scoped
from core.models import (
    AppliedControl,
    ComplianceAssessment,
    RequirementAssessment,
    RiskAssessment,
    RiskScenario,
)
from global_settings.models import FeatureFlags

ITEMS = 100

CONTROL_OPEN = (
    AppliedControl.Status.UNDEFINED,
    AppliedControl.Status.TO_DO,
    AppliedControl.Status.IN_PROGRESS,
    AppliedControl.Status.ON_HOLD,
)


def _requirements(user: Any, folders: set[Any] | None) -> QuerySet[Any]:
    via_controls = AppliedControl.objects.filter(
        requirement_assessments=OuterRef("pk"), evidences__isnull=False
    )
    return (
        scoped(user, RequirementAssessment, folders)
        .filter(
            requirement__assessable=True,
            selected=True,
            archived=False,
            result__in=(
                RequirementAssessment.Result.COMPLIANT,
                RequirementAssessment.Result.PARTIALLY_COMPLIANT,
            ),
            evidences__isnull=True,
        )
        .exclude(compliance_assessment__status=ComplianceAssessment.Status.DEPRECATED)
        .exclude(Exists(via_controls))
        .select_related("requirement", "compliance_assessment")
        .order_by("compliance_assessment__name", "requirement__order_id")
    )


def _no_owner(user: Any, folders: set[Any] | None) -> QuerySet[Any]:
    return (
        scoped(user, AppliedControl, folders)
        .exclude(status=AppliedControl.Status.DEPRECATED)
        .filter(owner__isnull=True, owner_teams__isnull=True)
        .order_by("ref_id", "name")
    )


def _no_eta(user: Any, folders: set[Any] | None) -> QuerySet[Any]:
    return (
        scoped(user, AppliedControl, folders)
        .filter(status__in=CONTROL_OPEN, eta__isnull=True)
        .order_by("ref_id", "name")
    )


def _no_treatment(user: Any, folders: set[Any] | None) -> QuerySet[Any]:
    return (
        scoped(user, RiskScenario, folders)
        .exclude(risk_assessment__status=RiskAssessment.Status.DEPRECATED)
        .filter(
            Q(treatment=RiskScenario.Treatment.OPEN)
            | Q(treatment=RiskScenario.Treatment.MITIGATE, applied_controls__isnull=True)
        )
        .select_related("risk_assessment")
        .order_by("risk_assessment__name", "ref_id", "name")
    )


def _requirement_item(ra: RequirementAssessment) -> dict[str, Any]:
    node = ra.requirement
    return {
        "model": "requirement-assessments",
        "id": str(ra.pk),
        "ref_id": node.ref_id,
        "name": node.name or node.description[:120],
        "context": ra.compliance_assessment.name,
    }


def _control_item(c: AppliedControl) -> dict[str, Any]:
    return {"model": "applied-controls", "id": str(c.pk), "ref_id": c.ref_id, "name": c.name, "context": ""}


def _scenario_item(s: RiskScenario) -> dict[str, Any]:
    return {
        "model": "risk-scenarios",
        "id": str(s.pk),
        "ref_id": s.ref_id,
        "name": s.name,
        "context": s.risk_assessment.name,
    }


# (key, module flag or None, query, item)
CHECKS: tuple[tuple[str, str | None, Any, Any], ...] = (
    ("requirements_without_evidence", "compliance", _requirements, _requirement_item),
    ("controls_without_owner", None, _no_owner, _control_item),
    ("controls_without_eta", None, _no_eta, _control_item),
    ("scenarios_without_treatment", "risk", _no_treatment, _scenario_item),
)


def run(user: Any, folders: set[Any] | None = None) -> list[dict[str, Any]]:
    flags = FeatureFlags.load().merged()
    out = []
    for key, flag, query, item in CHECKS:
        if flag and not flags.get(flag, False):
            continue
        qs = query(user, folders).distinct()
        out.append({"key": key, "count": qs.count(), "items": [item(o) for o in qs[:ITEMS]]})
    return out
