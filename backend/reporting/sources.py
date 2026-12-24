"""R3-5: what a metric can measure, and how it is computed.

A metric runs its source's own list viewset: the same scope, the same filters and the same
search as the list. Its count is therefore the list's count with those filters. A snapshot runs the
same viewset with the scope swapped for the metric's domain and the domains under it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import django_filters
from django.db import models
from django.db.models import Avg, Sum
from django.http import QueryDict
from django.test import RequestFactory
from django.utils.module_loading import import_string
from rest_framework.request import Request

from global_settings.models import FeatureFlags
from iam import rbac
from iam.models import Folder


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    viewset: str
    #: The source's module (FR-PLT-04); a metric on a module that is off has no value.
    flag: str | None = None


SOURCES: dict[str, Source] = {
    s.key: s
    for s in (
        Source("applied-controls", "Applied controls", "core.control_views.AppliedControlViewSet"),
        Source("risk-scenarios", "Risk scenarios", "core.risk_views.RiskScenarioViewSet", "risk"),
        Source("findings", "Findings", "governance.views.FindingViewSet", "risk"),
        Source("incidents", "Incidents", "governance.views.IncidentViewSet", "incidents"),
        Source(
            "vulnerabilities",
            "Vulnerabilities",
            "core.vulnerability_views.VulnerabilityViewSet",
            "vulnerabilities",
        ),
        Source("assets", "Assets", "core.asset_views.AssetViewSet", "assets"),
        Source("evidences", "Evidence", "core.evidence_views.EvidenceViewSet", "evidence"),
        Source(
            "compliance-assessments",
            "Audits",
            "core.compliance_views.ComplianceAssessmentViewSet",
            "compliance",
        ),
        Source(
            "requirement-assessments",
            "Requirement results",
            "core.compliance_views.RequirementAssessmentViewSet",
            "compliance",
        ),
        Source("vendors", "Vendors", "vendors.views.VendorViewSet", "third_party"),
    )
}

MAX_FILTERS = 10
MAX_VALUES = 20
NUMERIC = (models.IntegerField, models.FloatField, models.DecimalField)


def module_on(source: Source) -> bool:
    return source.flag is None or bool(FeatureFlags.load().merged().get(source.flag, False))


def view_for(source: Source, user: Any, filters: dict[str, Any], scope_ids: Any = None) -> Any:
    """The source's list view, as `user` would call it with `filters` as its query string."""
    params = QueryDict(mutable=True)
    for name, value in filters.items():
        params.setlist(name, [str(v) for v in value] if isinstance(value, list) else [str(value)])
    raw = RequestFactory().get("/", data=params)
    raw.user = user
    request = Request(raw, authenticators=())
    request.user = user
    view = import_string(source.viewset)()
    view.request, view.args, view.kwargs, view.format_kwarg = request, (), {}, None
    view.action = "list"
    view.scope_ids = scope_ids
    return view


def queryset(source: Source, user: Any, filters: dict[str, Any], scope_ids: Any = None) -> Any:
    view = view_for(source, user, filters, scope_ids)
    return view.filter_queryset(view.get_queryset())


def model_of(source: Source) -> type[models.Model]:
    return import_string(source.viewset).model  # type: ignore[no-any-return]


def numeric_fields(source: Source) -> list[dict[str, str]]:
    out = []
    for f in model_of(source)._meta.concrete_fields:
        if isinstance(f, NUMERIC) and not f.primary_key and not f.choices and not f.is_relation:
            out.append({"id": f.name, "label": str(f.verbose_name).capitalize()})
    return out


def filter_specs(source: Source, user: Any) -> list[dict[str, Any]]:
    """The list's filters a metric can use: name, label, kind and, for choices, the choices."""
    view = view_for(source, user, {})
    backend = django_filters.rest_framework.DjangoFilterBackend()
    filterset = backend.get_filterset_class(view, view.get_queryset())
    specs: list[dict[str, Any]] = []
    for name, flt in (filterset.base_filters if filterset else {}).items():
        spec: dict[str, Any] = {"id": name, "label": str(flt.label or name.replace("_", " ").capitalize())}
        if isinstance(flt, django_filters.BooleanFilter):
            spec["kind"] = "boolean"
        elif isinstance(flt, django_filters.ModelChoiceFilter | django_filters.ModelMultipleChoiceFilter):
            spec["kind"] = "related"
            spec["model"] = flt.queryset.model._meta.model_name if flt.queryset is not None else ""
        elif isinstance(flt, django_filters.ChoiceFilter | django_filters.MultipleChoiceFilter):
            spec["kind"] = "choice"
            choices = flt.extra.get("choices") or []
            spec["choices"] = [{"value": str(v), "label": str(lbl)} for v, lbl in choices if v != ""]
        else:
            spec["kind"] = "text"
        specs.append(spec)
    if getattr(view, "search_fields", None):
        specs.append({"id": "search", "label": "Search", "kind": "text"})
    return specs


def compute(
    source: Source, aggregate: str, field: str, filters: dict[str, Any], user: Any, scope_ids: Any = None
) -> float | None:
    if not module_on(source):
        return None
    qs = queryset(source, user, filters, scope_ids)
    if aggregate == "count":
        return float(qs.count())
    model = model_of(source)
    func = Sum if aggregate == "sum" else Avg
    value = model._default_manager.filter(pk__in=qs.values("pk")).aggregate(v=func(field))["v"]
    return None if value is None else round(float(value), 4)


def domain_ids(source: Source, folder: Folder) -> Any:
    """Every object of the source in `folder` and the domains under it, whoever reads it."""
    model = model_of(source)
    folders = [folder.pk, *folder.get_descendants().values_list("pk", flat=True)]
    path = rbac.iam_folder_path(model)
    return model._default_manager.filter(**{f"{path}__in": folders}).values("pk")
