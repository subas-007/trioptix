"""R3-5: custom metrics (`/api/metrics/`) and the read-only feeds for Power BI (`/api/feeds/`)."""

from __future__ import annotations

import datetime
import json
from collections.abc import Iterator
from typing import Any, ClassVar

from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    extend_schema_field,
    extend_schema_serializer,
)
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import BaseModelViewSet, ScopedRelatedField, csv_cell, csv_rows
from core.services import create_with_ref
from iam import rbac
from iam.authentication import PersonalAccessTokenAuthentication
from iam.models import Folder
from reporting import sources
from reporting.models import Metric, MetricSnapshot

HISTORY_DAYS = 90


def history_visible(user: Any, metric: Metric) -> bool:
    """The history covers the metric's whole domain: shown to those who see the source there."""
    source = sources.SOURCES.get(metric.source)
    if source is None:
        return False
    model = sources.model_of(source)
    return rbac.is_access_allowed(user, f"view_{model._meta.model_name}", metric.folder_id)


def live_value(metric: Metric, user: Any) -> float | None:
    """Over the metric's domain and the domains under it, as far as `user` can see."""
    source = sources.SOURCES.get(metric.source)
    if source is None:
        return None
    scope = sources.domain_ids(source, metric.folder).filter(
        pk__in=rbac.viewable_ids(user, sources.model_of(source))
    )
    return sources.compute(source, metric.aggregate, metric.field, metric.filters or {}, user, scope)


def state_of(metric: Metric, value: float | None) -> str:
    if value is None:
        return "off"
    if metric.target is None:
        return "no_target"
    better = value >= metric.target if metric.direction == Metric.Direction.HIGHER else value <= metric.target
    return "on_target" if better else "off_target"


class MetricPointSerializer(serializers.Serializer[Any]):
    date = serializers.DateField()
    value = serializers.FloatField(allow_null=True)


@extend_schema_serializer(component_name="Metric")
class MetricSerializer(serializers.ModelSerializer):
    folder = ScopedRelatedField(queryset=Folder.objects.all())
    created_by = ScopedRelatedField(read_only=True)
    source = serializers.ChoiceField(choices=[(s.key, s.label) for s in sources.SOURCES.values()])  # type: ignore[assignment]
    value = serializers.SerializerMethodField(method_name="value_of")
    state = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()

    class Meta:
        model = Metric
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "source",
            "aggregate",
            "field",
            "filters",
            "target",
            "direction",
            "unit",
            "on_dashboard",
            "value",
            "state",
            "history",
            "created_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("ref_id", "created_by", "created_at", "updated_at")

    def _value(self, metric: Metric) -> float | None:
        cache: dict[Any, float | None] = self.__dict__.setdefault("_values", {})
        if metric.pk not in cache:
            cache[metric.pk] = live_value(metric, self.context["request"].user)
        return cache[metric.pk]

    def value_of(self, metric: Metric) -> float | None:
        return self._value(metric)

    def get_state(self, metric: Metric) -> str:
        return state_of(metric, self._value(metric))

    @extend_schema_field(MetricPointSerializer(many=True, allow_null=True))
    def get_history(self, metric: Metric) -> list[dict[str, Any]] | None:
        if not history_visible(self.context["request"].user, metric):
            return None
        since = timezone.localdate() - datetime.timedelta(days=HISTORY_DAYS)
        rows = metric.snapshots.filter(date__gte=since).order_by("date")
        return [{"date": r.date.isoformat(), "value": r.value} for r in rows]

    def validate_filters(self, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict) or len(value) > sources.MAX_FILTERS:
            raise ValidationError(f"Give at most {sources.MAX_FILTERS} filters, as an object.")
        out: dict[str, Any] = {}
        for name, v in value.items():
            values = v if isinstance(v, list) else [v]
            if not values or len(values) > sources.MAX_VALUES:
                raise ValidationError(f"“{name}”: give one to {sources.MAX_VALUES} values.")
            if any(not isinstance(x, str | int | float | bool) or len(str(x)) > 200 for x in values):
                raise ValidationError(f"“{name}”: values are short texts or numbers.")
            texts = [str(x).lower() if isinstance(x, bool) else str(x) for x in values]
            out[str(name)] = texts if isinstance(v, list) else texts[0]
        return out

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        def current(name: str, default: Any = None) -> Any:
            return attrs.get(name, getattr(self.instance, name, default))

        source = sources.SOURCES[current("source")]
        request = self.context["request"]
        allowed = {f["id"] for f in sources.filter_specs(source, request.user)}
        unknown = sorted(set((current("filters") or {}).keys()) - allowed)
        if unknown:
            raise ValidationError({"filters": [f"Not a filter of this list: {', '.join(unknown)}."]})
        aggregate = current("aggregate", Metric.Aggregate.COUNT)
        if aggregate == Metric.Aggregate.COUNT:
            attrs["field"] = ""
        elif current("field") not in {f["id"] for f in sources.numeric_fields(source)}:
            raise ValidationError({"field": ["Choose a number field of this list to sum or average."]})
        if "filters" in attrs or "source" in attrs:
            try:
                sources.compute(
                    source, aggregate, current("field") or "", current("filters") or {}, request.user
                )
            except (ValueError, TypeError) as exc:
                raise ValidationError({"filters": [f"These filters don't apply: {exc}"]}) from exc
        return attrs


class MetricViewSet(BaseModelViewSet):
    model = Metric
    serializer_class = MetricSerializer
    filterset_fields: ClassVar = ["folder", "source", "on_dashboard"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["name", "ref_id", "source", "created_at"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", "created_by")

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        return validated_data["folder"]  # type: ignore[no-any-return]

    def save_new(self, serializer: Any) -> None:
        data = dict(serializer.validated_data)
        data["created_by"] = self.request.user
        serializer.instance = create_with_ref(Metric, data)

    @extend_schema(responses={200: OpenApiTypes.OBJECT}, summary="What a metric can measure, and its filters")
    @action(detail=False, methods=["get"])
    def sources(self, request: Request) -> Response:
        out = []
        for source in sources.SOURCES.values():
            if not sources.module_on(source):
                continue
            out.append(
                {
                    "key": source.key,
                    "label": source.label,
                    "fields": sources.numeric_fields(source),
                    "filters": sources.filter_specs(source, request.user),
                }
            )
        return Response(out)


# --- Power BI feeds ----------------------------------------------------------------------

#: dataset → the list it reads (`reporting.sources`), or the metric history.
DATASETS: dict[str, tuple[str, str]] = {
    "audits": ("compliance-assessments", "Audits"),
    "requirement-results": ("requirement-assessments", "Requirement results"),
    "applied-controls": ("applied-controls", "Applied controls"),
    "risk-scenarios": ("risk-scenarios", "Risk scenarios"),
    "vendors": ("vendors", "Vendors"),
    "metric-history": ("", "Metric history"),
}


def flat(value: Any) -> Any:
    """One cell: numbers and booleans as they are, refs as their label, lists joined."""
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, dict | list):
        return csv_cell(value)
    return str(value)


def _rows(dataset: str, user: Any) -> tuple[list[str], Iterator[dict[str, Any]]]:
    if dataset == "metric-history":
        header = ["metric_id", "metric", "source", "domain", "date", "value", "target", "direction", "unit"]
        metrics = Metric.objects.filter(pk__in=rbac.viewable_ids(user, Metric)).select_related("folder")
        visible = [m for m in metrics if history_visible(user, m)]

        def history() -> Iterator[dict[str, Any]]:
            snaps = MetricSnapshot.objects.filter(metric__in=visible).select_related("metric__folder")
            for s in snaps.order_by("metric__name", "date").iterator(chunk_size=500):
                m = s.metric
                yield {
                    "metric_id": str(m.pk),
                    "metric": m.name,
                    "source": m.source,
                    "domain": m.folder.name,
                    "date": s.date.isoformat(),
                    "value": s.value,
                    "target": m.target,
                    "direction": m.direction,
                    "unit": m.unit,
                }

        return header, history()
    source = sources.SOURCES[DATASETS[dataset][0]]
    if not sources.module_on(source):
        raise PermissionDenied("This module is disabled.")
    view = sources.view_for(source, user, {})
    qs = view.get_queryset()
    serializer_class = view.get_serializer_class()
    context = view.get_serializer_context()
    fields = serializer_class(context=context).fields
    header = [name for name, f in fields.items() if not f.write_only and name != "permissions"]

    def rows() -> Iterator[dict[str, Any]]:
        for obj in qs.iterator(chunk_size=500):
            data = serializer_class(obj, context=context).data
            yield {name: flat(data.get(name)) for name in header}

    return header, rows()


def _json(rows: Iterator[dict[str, Any]]) -> Iterator[str]:
    yield "["
    for i, row in enumerate(rows):
        yield ("," if i else "") + json.dumps(row, default=str)
    yield "]"


class FeedBase(APIView):
    """Personal access tokens only: a feed is for a reporting tool, not a browser session."""

    authentication_classes = [PersonalAccessTokenAuthentication]
    permission_classes = [IsAuthenticated]


class FeedListView(FeedBase):
    @extend_schema(
        operation_id="feeds_list",
        responses={200: OpenApiTypes.OBJECT},
        summary="The datasets, with their JSON and CSV addresses",
    )
    def get(self, request: Request) -> Response:
        base = request.build_absolute_uri("/api/feeds/")
        out = []
        for key, (src, label) in DATASETS.items():
            source = sources.SOURCES.get(src)
            if source is not None and not sources.module_on(source):
                continue
            out.append({"key": key, "label": label, "json": f"{base}{key}/", "csv": f"{base}{key}/csv/"})
        return Response(out)


class FeedView(FeedBase):
    @extend_schema(
        operation_id="feeds_dataset",
        responses={
            (200, "application/json"): OpenApiResponse(
                OpenApiTypes.OBJECT, description="An array of flat rows"
            )
        },
        summary="A dataset as flat JSON rows, scoped like its list",
    )
    def get(self, request: Request, dataset: str, fmt: str = "json") -> StreamingHttpResponse:
        if dataset not in DATASETS:
            raise NotFound("No such dataset.")
        header, rows = _rows(dataset, request.user)
        if fmt == "csv":
            response = StreamingHttpResponse(csv_rows(header, rows), content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="{dataset}.csv"'
            return response
        return StreamingHttpResponse(_json(rows), content_type="application/json")


class FeedCsvView(FeedView):
    @extend_schema(
        operation_id="feeds_dataset_csv",
        responses={(200, "text/csv"): OpenApiResponse(OpenApiTypes.STR, description="CSV with a header row")},
        summary="A dataset as CSV, scoped like its list",
    )
    def get(self, request: Request, dataset: str, fmt: str = "csv") -> StreamingHttpResponse:
        return super().get(request, dataset, "csv")
