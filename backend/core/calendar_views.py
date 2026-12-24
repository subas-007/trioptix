"""The calendar (R2-6): ETAs, due dates and expiry dates of what the caller may view, in a range.

Each source is a model and its date fields. Modules switched off in the feature flags are left out,
and each object goes through the same view check as its list.
"""

from __future__ import annotations

import datetime
from typing import Any

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import clock
from core.models import AppliedControl, Campaign, ComplianceAssessment, Evidence, RiskAssessment
from global_settings.models import FeatureFlags
from governance.models import Finding, RiskAcceptance
from iam import rbac

MAX_DAYS = 400

# (url model, model, flag or None, date fields, statuses that count as finished)
SOURCES: tuple[tuple[str, Any, str | None, tuple[str, ...], tuple[str, ...]], ...] = (
    ("applied-controls", AppliedControl, None, ("eta", "expiry_date"), ("active", "deprecated")),
    (
        "compliance-assessments",
        ComplianceAssessment,
        "compliance",
        ("eta", "due_date"),
        ("done", "deprecated"),
    ),
    ("campaigns", Campaign, "compliance", ("eta", "due_date"), ("done", "deprecated")),
    ("risk-assessments", RiskAssessment, "risk", ("eta", "due_date"), ("done", "deprecated")),
    ("findings", Finding, "risk", ("eta", "due_date"), ("mitigated", "resolved", "dismissed")),
    ("risk-acceptances", RiskAcceptance, "risk", ("expiry_date",), ("revoked", "rejected")),
    ("evidences", Evidence, "evidence", ("expiry_date",), ()),
)

CalendarEvent = inline_serializer(
    "CalendarEvent",
    {
        "model": serializers.CharField(help_text="The object's list, e.g. applied-controls"),
        "id": serializers.UUIDField(),
        "name": serializers.CharField(),
        "field": serializers.CharField(help_text="eta, due_date or expiry_date"),
        "date": serializers.DateField(),
        "status": serializers.CharField(),
        "overdue": serializers.BooleanField(help_text="An ETA or due date passed while still open"),
    },
    many=True,
)


def _date(request: Request, name: str) -> datetime.date:
    raw = request.query_params.get(name, "")
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError({name: ["Give a date as YYYY-MM-DD."]}) from exc


class CalendarView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        parameters=[
            OpenApiParameter("start", str, required=True, description="First day, YYYY-MM-DD"),
            OpenApiParameter(
                "end", str, required=True, description="Last day, YYYY-MM-DD (at most 400 days on)"
            ),
        ],
        responses={200: CalendarEvent},
        summary="ETAs, due dates and expiry dates in a range, of what you may view",
    )
    def get(self, request: Request) -> Response:
        start, end = _date(request, "start"), _date(request, "end")
        if end < start or (end - start).days > MAX_DAYS:
            raise ValidationError({"end": [f"The range must run forwards and span at most {MAX_DAYS} days."]})
        flags = FeatureFlags.load().merged()
        today = clock.today()
        events: list[dict[str, Any]] = []
        for url, model, flag, fields, finished in SOURCES:
            if flag and not flags.get(flag, False):
                continue
            in_range = Q()
            for f in fields:
                in_range |= Q(**{f"{f}__gte": start, f"{f}__lte": end})
            qs = model.objects.filter(in_range, pk__in=rbac.viewable_ids(request.user, model))
            for obj in qs:
                status = str(getattr(obj, "status", getattr(obj, "state", "")) or "")
                for f in fields:
                    day = getattr(obj, f)
                    if day is None or not start <= day <= end:
                        continue
                    events.append(
                        {
                            "model": url,
                            "id": str(obj.pk),
                            "name": obj.name,
                            "field": f,
                            "date": day.isoformat(),
                            "status": status,
                            "overdue": f != "expiry_date" and day < today and status not in finished,
                        }
                    )
        events.sort(key=lambda e: (e["date"], e["model"], e["name"]))
        return Response(events)
