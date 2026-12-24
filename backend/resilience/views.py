"""R3-3 business impact analysis API: analyses, the assets in them, and the XLSX report."""

from __future__ import annotations

import io
from typing import Any, ClassVar

from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    extend_schema_field,
    extend_schema_serializer,
)
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from core import risk
from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from core.models import Asset, Perimeter
from core.services import create_with_ref
from iam.models import Folder, User
from library.models import RiskMatrix
from resilience import bia
from resilience.models import AssetAssessment, BusinessImpactAnalysis

# --- analyses -----------------------------------------------------------------------------------


@extend_schema_serializer(component_name="BusinessImpactAnalysis")
class BusinessImpactAnalysisSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    perimeter = ScopedRelatedField(model=Perimeter)
    risk_matrix = ScopedRelatedField(model=RiskMatrix)
    authors = ScopedRelatedField(model=User, many=True, required=False)
    reviewers = ScopedRelatedField(model=User, many=True, required=False)
    assets_count = serializers.IntegerField(read_only=True, default=0)
    impact_scale = serializers.SerializerMethodField()

    class Meta:
        model = BusinessImpactAnalysis
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "perimeter",
            "risk_matrix",
            "status",
            "due_date",
            "authors",
            "reviewers",
            "time_points",
            "tolerance",
            "observation",
            "assets_count",
            "impact_scale",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    @extend_schema_field(
        serializers.ListField(
            child=serializers.DictField(), help_text="The matrix's impact scale: id, name, hexcolor"
        )
    )
    def get_impact_scale(self, obj: BusinessImpactAnalysis) -> list[dict[str, Any]]:
        return [
            {"id": i, "name": str(item.get("name", i)), "hexcolor": item.get("hexcolor")}
            for i, item in enumerate(obj.risk_matrix.json_definition.get("impact") or [])
        ]

    def validate_time_points(self, value: Any) -> list[int]:
        try:
            return bia.check_points(value)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: BusinessImpactAnalysis | None = self.instance
        if instance is not None:
            if "risk_matrix" in attrs and attrs["risk_matrix"].pk != instance.risk_matrix_id:
                raise ValidationError({"risk_matrix": [bia.MATRIX_IMMUTABLE]})
            if "perimeter" in attrs and attrs["perimeter"].pk != instance.perimeter_id:
                raise ValidationError({"perimeter": [bia.PERIMETER_IMMUTABLE]})
            attrs.pop("risk_matrix", None)
            attrs.pop("perimeter", None)
        matrix: RiskMatrix = attrs.get("risk_matrix") or instance.risk_matrix  # type: ignore[union-attr]
        if instance is None:
            if not matrix.is_enabled:
                raise ValidationError({"risk_matrix": [risk.MATRIX_DISABLED]})
            attrs["folder"] = attrs["perimeter"].folder
        size = bia.impact_size(matrix.json_definition)
        tolerance = attrs.get("tolerance")
        if tolerance is not None and not 0 <= tolerance < size:
            raise ValidationError(
                {"tolerance": [f"Choose an impact between 0 and {size - 1}, or leave it empty."]}
            )
        if instance is not None and "time_points" in attrs:
            kept = {str(p) for p in attrs["time_points"]}
            dropped = sorted(
                {int(k) for a in instance.asset_assessments.all() for k in a.impacts if k not in kept}
            )
            if dropped:
                raise ValidationError(
                    {
                        "time_points": [
                            bia.POINTS_IN_USE.format(points=", ".join(bia.label(p) for p in dropped))
                        ]
                    }
                )
        perimeter: Perimeter = attrs.get("perimeter") or instance.perimeter  # type: ignore[union-attr]
        name = attrs.get("name", getattr(instance, "name", ""))
        clash = BusinessImpactAnalysis.objects.filter(perimeter=perimeter, name__iexact=name)
        if instance is not None:
            clash = clash.exclude(pk=instance.pk)
        if clash.exists():
            raise ValidationError({"name": ["An analysis with this name already exists on this perimeter."]})
        return attrs


class BusinessImpactAnalysisViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = BusinessImpactAnalysis
    serializer_class = BusinessImpactAnalysisSerializer
    filterset_fields: ClassVar = ["folder", "perimeter", "status"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["name", "ref_id", "status", "due_date", "created_at", "assets_count"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "perimeter", "risk_matrix")
            .prefetch_related("authors", "reviewers")
            .annotate(assets_count=Count("asset_assessments", distinct=True))
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["perimeter"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        analysis = create_with_ref(BusinessImpactAnalysis, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=analysis.pk)

    @extend_schema(
        responses={
            (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): OpenApiResponse(
                OpenApiTypes.BINARY,
                description="Sheets: the impact of each asset over time, then the objectives and gaps",
            )
        },
        summary="Export the analysis as XLSX",
    )
    @action(detail=True, methods=["get"], url_path="export/xlsx")
    def export_xlsx(self, request: Request, pk: str | None = None) -> HttpResponse:
        analysis = self.get_object()
        rows = AssetAssessment.objects.filter(bia=analysis).select_related("asset").order_by("asset__name")
        body = to_xlsx(analysis, list(rows))
        response = HttpResponse(
            body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        name = slugify(analysis.name)[:60] or "analysis"
        response["Content-Disposition"] = (
            f'attachment; filename="bia-{name}-{timezone.localdate().isoformat()}.xlsx"'
        )
        return response


def _duration(state: str) -> str:
    return {
        "not_reached": "Beyond the last point",
        "not_rated": "Not rated",
        "no_tolerance": "No tolerance set",
    }.get(state, "")


def to_xlsx(analysis: BusinessImpactAnalysis, rows: list[AssetAssessment]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    scale = [
        str(item.get("name", i))
        for i, item in enumerate(analysis.risk_matrix.json_definition.get("impact") or [])
    ]
    points = sorted(analysis.time_points)
    book = Workbook()
    sheet = book.active
    sheet.title = "Impact over time"
    sheet.append(["Asset", *[bia.label(p) for p in points], "Maximum tolerable downtime"])
    for row in rows:
        seconds, state = bia.tolerable_downtime(row.impacts, points, analysis.tolerance)
        cells = [scale[row.impacts[str(p)]] if str(p) in row.impacts else "" for p in points]
        sheet.append([row.asset.name, *cells, _first_point(seconds, state, points)])
    gaps = book.create_sheet("Objectives and gaps")
    gaps.append(["Asset", "Objective", "Objective (hours)", "Maximum tolerable downtime (hours)", "Gap"])
    for row in rows:
        seconds, state = bia.tolerable_downtime(row.impacts, points, analysis.tolerance)
        for entry in bia.gaps(row.asset, seconds):
            gaps.append(
                [
                    row.asset.name,
                    entry["objective"].upper(),
                    round(entry["seconds"] / 3600, 2),
                    round(seconds / 3600, 2) if seconds is not None else _duration(state),
                    "Yes" if entry["gap"] else "No",
                ]
            )
    summary = book.create_sheet("Summary", 0)
    tolerance = (
        scale[analysis.tolerance]
        if analysis.tolerance is not None and analysis.tolerance < len(scale)
        else ""
    )
    for label, value in (
        ("Analysis", analysis.name),
        ("Reference", analysis.ref_id),
        ("Perimeter", str(analysis.perimeter)),
        ("Impact scale", str(analysis.risk_matrix)),
        ("Tolerance (impact not tolerable from)", tolerance),
        ("Status", analysis.get_status_display()),
        ("Assets", len(rows)),
        ("Exported", timezone.localdate().isoformat()),
    ):
        summary.append([label, value])
    summary.column_dimensions["A"].width = 38
    summary.column_dimensions["B"].width = 50
    for ws in (sheet, gaps):
        for cell in ws[1]:
            cell.font = Font(bold=True)
        ws.freeze_panes = "B2"
        ws.column_dimensions["A"].width = 36
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _first_point(seconds: int | None, state: str, points: list[int]) -> str:
    if state == "reached" and seconds == 0:
        return f"Under {bia.label(points[0])}"
    if state == "reached":
        return bia.label(seconds or 0)
    return _duration(state)


# --- assets in an analysis ---------------------------------------------------------------------


@extend_schema_serializer(component_name="AssetAssessment")
class AssetAssessmentSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    bia = ScopedRelatedField(model=BusinessImpactAnalysis)
    asset = ScopedRelatedField(model=Asset)
    dependencies = ScopedRelatedField(model=Asset, many=True, required=False)
    tolerable_downtime = serializers.SerializerMethodField()
    tolerance_state = serializers.SerializerMethodField()
    objectives = serializers.SerializerMethodField()
    gap = serializers.SerializerMethodField()

    class Meta:
        model = AssetAssessment
        fields = (
            "id",
            "folder",
            "bia",
            "asset",
            "impacts",
            "dependencies",
            "observation",
            "tolerable_downtime",
            "tolerance_state",
            "objectives",
            "gap",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def _computed(self, obj: AssetAssessment) -> tuple[int | None, str]:
        return bia.tolerable_downtime(obj.impacts, obj.bia.time_points, obj.bia.tolerance)

    @extend_schema_field(
        serializers.IntegerField(
            allow_null=True, help_text="Seconds; 0 means under the first time point; null when not reached"
        )
    )
    def get_tolerable_downtime(self, obj: AssetAssessment) -> int | None:
        return self._computed(obj)[0]

    @extend_schema_field(
        serializers.ChoiceField(choices=["reached", "not_reached", "not_rated", "no_tolerance"])
    )
    def get_tolerance_state(self, obj: AssetAssessment) -> str:
        return self._computed(obj)[1]

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_objectives(self, obj: AssetAssessment) -> list[dict[str, Any]]:
        return bia.gaps(obj.asset, self._computed(obj)[0])

    @extend_schema_field(serializers.BooleanField())
    def get_gap(self, obj: AssetAssessment) -> bool:
        return any(entry["gap"] for entry in bia.gaps(obj.asset, self._computed(obj)[0]))

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: AssetAssessment | None = self.instance
        if instance is not None:
            for field in ("bia", "asset"):
                if field in attrs and getattr(attrs[field], "pk", None) != getattr(instance, f"{field}_id"):
                    errors: dict[str, Any] = {field: ["This cannot be changed; add the asset again instead."]}
                    raise ValidationError(errors)
                attrs.pop(field, None)
        analysis: BusinessImpactAnalysis = attrs.get("bia") or instance.bia  # type: ignore[union-attr]
        if instance is None:
            asset: Asset = attrs["asset"]
            if asset.type != Asset.Type.PRIMARY:
                raise ValidationError({"asset": [bia.NOT_PRIMARY]})
            if AssetAssessment.objects.filter(bia=analysis, asset=asset).exists():
                raise ValidationError({"asset": [bia.ASSET_TAKEN]})
            attrs["folder"] = analysis.folder
        if any(dep.type != Asset.Type.SUPPORTING for dep in attrs.get("dependencies", [])):
            raise ValidationError({"dependencies": [bia.DEPENDENCY_NOT_SUPPORTING]})
        if "impacts" in attrs:
            try:
                attrs["impacts"] = bia.check_impacts(
                    attrs["impacts"],
                    analysis.time_points,
                    bia.impact_size(analysis.risk_matrix.json_definition),
                )
            except ValueError as exc:
                raise ValidationError({"impacts": [str(exc)]}) from exc
        return attrs


class AssetAssessmentViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = AssetAssessment
    serializer_class = AssetAssessmentSerializer
    filterset_fields: ClassVar = ["bia", "asset"]
    search_fields: ClassVar = ["asset__name", "observation"]
    ordering_fields: ClassVar = ["created_at"]
    ordering: ClassVar = ["asset__name"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "bia", "bia__risk_matrix", "asset")
            .prefetch_related("dependencies")
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["bia"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        with transaction.atomic():
            row = create_with_ref(AssetAssessment, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=row.pk)
