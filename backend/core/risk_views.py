"""Risk assessments and scenarios API — Spec §6.7, §7.8, §7.10, §9.2; FR-RSK-01…06."""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

import django_filters
from django.db.models import Count, Prefetch, Q
from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.text import slugify
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_field, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core import fair, reviews, risk
from core.api import BaseModelSerializer, BaseModelViewSet, Conflict, ScopedRelatedField, csv_rows
from core.compliance_views import DUE_DATE_PAST
from core.control_views import AppliedControlSerializer, GapControlSerializer, create_gap_control
from core.models import (
    AppliedControl,
    Asset,
    FilteringLabel,
    Perimeter,
    RiskAssessment,
    RiskScenario,
    Vulnerability,
)
from core.services import create_with_ref
from global_settings.models import GlobalSettings
from iam import rbac
from iam.models import Folder, User
from library.models import RiskMatrix, Threat

LEVEL_FIELDS = tuple(f"{s}_{axis}" for s in risk.STAGES for axis in ("proba", "impact"))


class RiskItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    abbreviation = serializers.CharField(allow_null=True)
    name = serializers.CharField()
    hexcolor = serializers.CharField(allow_null=True)
    levels_count = serializers.IntegerField()


# --- risk assessments ------------------------------------------------------------------------------


class RiskAssessmentSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    perimeter = ScopedRelatedField(model=Perimeter)
    risk_matrix = ScopedRelatedField(model=RiskMatrix)
    authors = ScopedRelatedField(model=User, many=True, required=False)
    reviewers = ScopedRelatedField(model=User, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)
    scenarios_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = RiskAssessment
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "perimeter",
            "risk_matrix",
            "version",
            "status",
            "eta",
            "due_date",
            "authors",
            "reviewers",
            "observation",
            "is_locked",
            "risk_tolerance",
            "filtering_labels",
            "scenarios_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("is_locked", "created_at", "updated_at")

    def validate_due_date(self, value: Any) -> Any:
        if self.instance is None and value is not None and value < timezone.localdate():
            raise ValidationError(DUE_DATE_PAST)
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: RiskAssessment | None = self.instance
        if instance is not None:
            if "risk_matrix" in attrs and attrs["risk_matrix"].pk != instance.risk_matrix_id:
                raise ValidationError({"risk_matrix": [risk.MATRIX_IMMUTABLE]})
            attrs.pop("risk_matrix", None)
        matrix: RiskMatrix = attrs.get("risk_matrix") or instance.risk_matrix  # type: ignore[union-attr]
        if instance is None and not matrix.is_enabled:
            raise ValidationError({"risk_matrix": [risk.MATRIX_DISABLED]})
        perimeter: Perimeter = attrs.get("perimeter") or instance.perimeter  # type: ignore[union-attr]
        if "perimeter" in attrs:
            attrs["folder"] = perimeter.folder

        if attrs.get("risk_tolerance") is not None:
            _, _, n_levels = risk.sizes(matrix.json_definition)
            if not 0 <= attrs["risk_tolerance"] < n_levels:
                raise ValidationError({"risk_tolerance": [risk.tolerance_out_of_range(n_levels)]})

        # P1-1 (Spec §6.9): with reviewers named, done waits for every validation (never forced).
        status = attrs.get("status")
        if instance is not None and status == RiskAssessment.Status.DONE and instance.status != status:
            named = attrs["reviewers"] if "reviewers" in attrs else list(instance.reviewers.all())
            waiting = reviews.waiting_for(instance, named, voided=bool(set(attrs) - {"status"}))
            if waiting:
                raise ValidationError({"status": [reviews.waiting_message(waiting, "risk assessment")]})

        name = attrs.get("name", getattr(instance, "name", ""))
        version = attrs.get("version", getattr(instance, "version", "1.0"))
        clash = RiskAssessment.objects.filter(perimeter=perimeter, name=name, version=version)
        if instance is not None:
            clash = clash.exclude(pk=instance.pk)
        if clash.exists():
            raise ValidationError({"name": [risk.NAME_VERSION_TAKEN]})
        return attrs


class FairSummarySerializer(serializers.Serializer[Any]):
    currency = serializers.CharField()
    scenarios = serializers.IntegerField(help_text="Scenarios in the assessment.")
    quantified = serializers.IntegerField(help_text="Scenarios with a FAIR analysis.")
    current_ale = serializers.FloatField(help_text="Sum of the scenarios' expected annual loss, now.")
    residual_ale = serializers.FloatField(help_text="The same after treatment (current where none is given).")


class RiskAssessmentViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = RiskAssessment
    serializer_class = RiskAssessmentSerializer
    filterset_fields: ClassVar = ["folder", "perimeter", "risk_matrix", "status", "filtering_labels"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = [
        "name",
        "ref_id",
        "status",
        "eta",
        "due_date",
        "created_at",
        "scenarios_count",
    ]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {
        "lock": "change_riskassessment",
        "unlock": "change_riskassessment",
    }

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "perimeter", "risk_matrix")
            .prefetch_related("authors", "reviewers", "filtering_labels")
            .annotate(scenarios_count=Count("risk_scenarios", distinct=True))
        )

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        super().check_object_permissions(request, obj)
        if self.action in {"update", "partial_update", "destroy"} and obj.is_locked:
            raise PermissionDenied(risk.LOCKED)

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        can_change = rights["change"]
        if obj.is_locked:
            rights = {"change": False, "delete": False}
        rights["lock"] = can_change and not obj.is_locked
        rights["unlock"] = can_change and obj.is_locked
        rights["add_scenario"] = not obj.is_locked and rbac.is_access_allowed(
            self.request.user, "add_riskscenario", obj.folder
        )
        return rights

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["perimeter"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        assessment = create_with_ref(RiskAssessment, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=assessment.pk)

    def perform_update(self, serializer: Any) -> None:
        status_before = serializer.instance.status
        # P1-1: an edit beyond the status makes the reviews out of date.
        if set(serializer.validated_data) - {"status"}:
            reviews.deprecate(serializer.instance)
        super().perform_update(serializer)
        assessment = serializer.instance
        if assessment.status == RiskAssessment.Status.IN_REVIEW and status_before != assessment.status:
            reviews.request_reviews(assessment)
        risk.sync_folder(assessment)

    def _set_lock(self, locked: bool) -> Response:
        assessment = self.get_object()
        if assessment.is_locked == locked:
            raise Conflict(
                "The risk assessment is already locked." if locked else "The risk assessment is not locked."
            )
        assessment.is_locked = locked
        assessment.save(update_fields=["is_locked", "updated_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=assessment.pk)).data)

    @extend_schema(request=None, summary="Lock the risk assessment: it and its scenarios become read-only")
    @action(detail=True, methods=["post"])
    def lock(self, request: Request, pk: str | None = None) -> Response:
        return self._set_lock(True)

    @extend_schema(request=None, summary="Unlock the risk assessment")
    @action(detail=True, methods=["post"])
    def unlock(self, request: Request, pk: str | None = None) -> Response:
        return self._set_lock(False)

    @extend_schema(
        responses={
            200: inline_serializer(
                "RiskAssessmentMatrix",
                {
                    "risk_matrix": serializers.DictField(),
                    "definition": serializers.DictField(),
                    "risk_tolerance": serializers.IntegerField(allow_null=True),
                    "cells": inline_serializer(
                        "RiskMatrixCell",
                        {
                            "probability": serializers.IntegerField(),
                            "impact": serializers.IntegerField(),
                            "level": serializers.IntegerField(),
                            "current": serializers.ListField(child=serializers.UUIDField()),
                            "residual": serializers.ListField(child=serializers.UUIDField()),
                        },
                        many=True,
                    ),
                    "unrated": serializers.DictField(
                        child=serializers.ListField(child=serializers.UUIDField())
                    ),
                },
            )
        },
        summary="Every matrix cell with the scenarios whose current and residual rating fall in it",
    )
    @action(detail=True, methods=["get"])
    def matrix(self, request: Request, pk: str | None = None) -> Response:
        assessment = self.get_object()
        definition = assessment.risk_matrix.json_definition
        scenarios = assessment.risk_scenarios.order_by("created_at")
        return Response(
            {
                "risk_matrix": {"id": str(assessment.risk_matrix_id), "str": str(assessment.risk_matrix)},
                "definition": definition,
                "risk_tolerance": assessment.risk_tolerance,
                **risk.matrix_cells(definition, scenarios),
            }
        )

    @extend_schema(
        responses={200: FairSummarySerializer},
        summary="Total expected annual loss of the scenarios with a FAIR analysis",
    )
    @action(detail=True, methods=["get"], url_path="fair-summary")
    def fair_summary(self, request: Request, pk: str | None = None) -> Response:
        assessment = self.get_object()
        analyses = list(assessment.risk_scenarios.values_list("fair", flat=True))
        done = [a for a in analyses if a]
        current = sum(a["current"]["results"]["mean"] for a in done)
        residual = sum((a.get("residual") or a["current"])["results"]["mean"] for a in done)
        return Response(
            {
                "currency": str(GlobalSettings.load().value.get("currency") or ""),
                "scenarios": len(analyses),
                "quantified": len(done),
                "current_ale": round(current, 2),
                "residual_ale": round(residual, 2),
            }
        )

    @extend_schema(
        responses={(200, "text/csv"): OpenApiResponse(OpenApiTypes.STR, description="CSV with a header row")},
        summary="Export the scenarios of the risk assessment",
        operation_id="risk_assessments_export_scenarios_csv",
    )
    @action(detail=True, methods=["get"], url_path="export/csv", url_name="export-scenarios-csv")
    def export_scenarios_csv(self, request: Request, pk: str | None = None) -> StreamingHttpResponse:
        assessment = self.get_object()
        scenarios = assessment.risk_scenarios.prefetch_related(
            "assets", "threats", "vulnerabilities", "existing_applied_controls", "applied_controls", "owner"
        ).order_by("created_at")
        rows = risk.scenario_csv_rows(assessment.risk_matrix.json_definition, scenarios)
        response = StreamingHttpResponse(
            csv_rows(list(risk.SCENARIO_CSV_HEADER), rows), content_type="text/csv; charset=utf-8"
        )
        name = slugify(assessment.name) or "risk-assessment"
        response["Content-Disposition"] = (
            f'attachment; filename="risks-{name}-{timezone.localdate().isoformat()}.csv"'
        )
        return response


# --- risk scenarios --------------------------------------------------------------------------------


# --- FAIR (quantitative analysis, Release 3) -----------------------------------------------------


class FairRangeSerializer(serializers.Serializer[Any]):
    min = serializers.FloatField(min_value=0)
    likely = serializers.FloatField(min_value=0)
    max = serializers.FloatField(min_value=0)


class FairStageSerializer(serializers.Serializer[Any]):
    """One stage's estimates: LEF directly, or TEF x vulnerability (%); losses in the workspace currency."""

    lef = FairRangeSerializer(required=False, help_text="Loss events a year.")
    tef = FairRangeSerializer(required=False, help_text="Threat events a year.")
    vulnerability = FairRangeSerializer(
        required=False, help_text="% of threat events that become loss events."
    )
    primary_loss = FairRangeSerializer(help_text="Loss per event.")
    secondary_probability = FairRangeSerializer(
        required=False, help_text="% of loss events with a secondary loss."
    )
    secondary_loss = FairRangeSerializer(required=False)


class FairInputSerializer(serializers.Serializer[Any]):
    current = FairStageSerializer()
    residual = FairStageSerializer(required=False, allow_null=True)

    def to_internal_value(self, data: Any) -> Any:
        if not isinstance(data, dict):
            raise ValidationError({"non_field_errors": ["Send the estimates as an object."]})
        errors = [
            e for stage in fair.STAGES if data.get(stage) for e in fair.stage_errors(data[stage], stage)
        ]
        if not data.get("current"):
            errors.insert(0, "current: the estimates for the current risk are required.")
        if errors:
            raise ValidationError({"errors": errors})
        return {stage: data[stage] for stage in fair.STAGES if data.get(stage)}


class FairResultsSerializer(serializers.Serializer[Any]):
    mean = serializers.FloatField(help_text="Expected (average) annual loss.")
    p10 = serializers.FloatField()
    p50 = serializers.FloatField()
    p90 = serializers.FloatField(help_text="A loss this large or larger happens one year in ten.")
    p95 = serializers.FloatField()
    p99 = serializers.FloatField()
    max = serializers.FloatField()
    loss_year_probability = serializers.FloatField(help_text="Share of simulated years with any loss.")
    lef_mean = serializers.FloatField()
    loss_per_event_mean = serializers.FloatField()
    exceedance = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        help_text="[annual loss, probability of a year with a larger loss] points.",
    )


class FairStageResultSerializer(serializers.Serializer[Any]):
    inputs = FairStageSerializer()
    results = FairResultsSerializer()


class FairAnalysisSerializer(serializers.Serializer[Any]):
    currency = serializers.CharField()
    iterations = serializers.IntegerField()
    current = FairStageResultSerializer()
    residual = FairStageResultSerializer(required=False)


class RiskScenarioSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    risk_assessment = ScopedRelatedField(model=RiskAssessment)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    threats = ScopedRelatedField(model=Threat, many=True, required=False)
    vulnerabilities = ScopedRelatedField(model=Vulnerability, many=True, required=False)
    existing_applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    qualifications = serializers.MultipleChoiceField(
        choices=RiskScenario.Qualification.choices, required=False
    )
    risk_levels = serializers.SerializerMethodField()
    warnings = serializers.SerializerMethodField()
    fair = FairAnalysisSerializer(read_only=True, allow_null=True)
    acceptance = serializers.SerializerMethodField(
        help_text="R2-3: the accepted risk acceptance covering it, or null"
    )

    class Meta:
        model = RiskScenario
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "risk_assessment",
            "assets",
            "threats",
            "vulnerabilities",
            "existing_applied_controls",
            "applied_controls",
            *LEVEL_FIELDS,
            "inherent_level",
            "current_level",
            "residual_level",
            "risk_levels",
            "treatment",
            "strength_of_knowledge",
            "justification",
            "owner",
            "target_treatment_date",
            "qualifications",
            "warnings",
            "fair",
            "acceptance",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("inherent_level", "current_level", "residual_level", "created_at", "updated_at")

    @extend_schema_field(
        inline_serializer(
            "ScenarioAcceptance",
            {
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "expiry_date": serializers.DateField(allow_null=True),
                "expired": serializers.BooleanField(),
            },
            allow_null=True,
        )
    )
    def get_acceptance(self, obj: RiskScenario) -> dict[str, Any] | None:
        from governance.views import acceptance_of

        return acceptance_of(obj, self.context["request"].user)

    @extend_schema_field(
        inline_serializer(
            "ScenarioRiskLevels",
            {s: RiskItemSerializer(allow_null=True) for s in risk.STAGES},
        )
    )
    def get_risk_levels(self, obj: RiskScenario) -> dict[str, Any]:
        """Each level as the matrix names it, for lists that show a labelled chip."""
        definition = obj.risk_assessment.risk_matrix.json_definition
        return {s: risk.risk_item(definition, getattr(obj, f"{s}_level")) for s in risk.STAGES}

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_warnings(self, obj: RiskScenario) -> list[str]:
        return risk.warnings(obj)

    def to_representation(self, instance: Any) -> Any:
        data = super().to_representation(instance)
        # A stable order (the vocabulary's), not the set's.
        order = [value for value, _ in RiskScenario.Qualification.choices]
        data["qualifications"] = [q for q in order if q in set(data.get("qualifications") or [])]
        return data

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: RiskScenario | None = self.instance
        if instance is not None:
            if "risk_assessment" in attrs and attrs["risk_assessment"].pk != instance.risk_assessment_id:
                raise ValidationError({"risk_assessment": [risk.ASSESSMENT_IMMUTABLE]})
            attrs.pop("risk_assessment", None)
        assessment: RiskAssessment = attrs.get("risk_assessment") or instance.risk_assessment  # type: ignore[union-attr]
        if instance is None:
            attrs["folder"] = assessment.folder

        given = {f: attrs[f] for f in LEVEL_FIELDS if f in attrs}
        errors = risk.range_errors(assessment.risk_matrix.json_definition, given)
        if errors:
            raise ValidationError(errors)

        if "qualifications" in attrs:
            order = [value for value, _ in RiskScenario.Qualification.choices]
            attrs["qualifications"] = [q for q in order if q in set(attrs["qualifications"])]

        name = attrs.get("name", getattr(instance, "name", ""))
        clash = RiskScenario.objects.filter(risk_assessment=assessment, name__iexact=name)
        if instance is not None:
            clash = clash.exclude(pk=instance.pk)
        if clash.exists():
            raise ValidationError({"name": [risk.SCENARIO_NAME_TAKEN]})
        return attrs


class RiskScenarioFilter(django_filters.FilterSet):
    high = django_filters.BooleanFilter(method="filter_high", label="High risk (LG-21)")
    control = django_filters.UUIDFilter(
        method="filter_control", label="Uses this applied control (existing or additional)"
    )
    current_level = django_filters.NumberFilter()
    residual_level = django_filters.NumberFilter()
    current_proba = django_filters.NumberFilter()
    current_impact = django_filters.NumberFilter()
    residual_proba = django_filters.NumberFilter()
    residual_impact = django_filters.NumberFilter()
    cell = django_filters.CharFilter(
        method="filter_cell",
        label="One heatmap cell: <risk matrix id>:<probability>:<impact>, on the current level",
    )

    class Meta:
        model = RiskScenario
        fields: ClassVar = [
            "folder",
            "risk_assessment",
            "treatment",
            "assets",
            "threats",
            "vulnerabilities",
            "applied_controls",
            "existing_applied_controls",
            "owner",
        ]

    def filter_high(self, qs: Any, name: str, value: bool) -> Any:
        from core.analytics import high_q

        q = high_q(self.request.user)
        return qs.filter(q) if value else qs.exclude(q)

    def filter_cell(self, qs: Any, name: str, value: str) -> Any:
        # The dashboard's heatmap opens the scenarios of one cell; the matrix keeps two matrices
        # with the same scales apart. A malformed value matches nothing rather than everything.
        matrix, _, rest = value.partition(":")
        proba, _, impact = rest.partition(":")
        try:
            matrix_id = uuid.UUID(matrix)
            p, i = int(proba), int(impact)
        except ValueError:
            return qs.none()
        return qs.filter(risk_assessment__risk_matrix_id=matrix_id, current_proba=p, current_impact=i)

    def filter_control(self, qs: Any, name: str, value: Any) -> Any:
        # A control's detail page lists every scenario it treats, in either list (UAT-CTL-06).
        return qs.filter(Q(existing_applied_controls=value) | Q(applied_controls=value)).distinct()


class RiskScenarioViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = RiskScenario
    serializer_class = RiskScenarioSerializer
    filterset_class = RiskScenarioFilter
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = [
        "ref_id",
        "name",
        "treatment",
        "inherent_level",
        "current_level",
        "residual_level",
        "target_treatment_date",
        "created_at",
    ]
    ordering: ClassVar = ["created_at"]
    permission_overrides: ClassVar = {
        "create_applied_control": "change_riskscenario",
        "fair": "change_riskscenario",
    }

    def get_queryset(self) -> Any:
        from governance.views import visible_acceptances

        return (
            super()
            .get_queryset()
            .select_related("folder", "risk_assessment__risk_matrix")
            .prefetch_related(
                "assets",
                "threats",
                "vulnerabilities",
                "existing_applied_controls",
                "applied_controls",
                "owner",
                Prefetch(
                    "risk_acceptances",
                    queryset=visible_acceptances(self.request.user),
                    to_attr="visible_acceptances",
                ),
            )
        )

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        super().check_object_permissions(request, obj)
        writes = {"update", "partial_update", "destroy", "create_applied_control", "fair"}
        if self.action in writes and obj.risk_assessment.is_locked:
            raise PermissionDenied(risk.LOCKED)

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        if obj.risk_assessment.is_locked:
            rights = {"change": False, "delete": False}
        rights["create_control"] = rights["change"] and rbac.is_access_allowed(
            self.request.user, "add_appliedcontrol", obj.folder
        )
        return rights

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["risk_assessment"].folder
        return folder

    def check_create(self, validated_data: dict[str, Any]) -> Folder:
        folder = super().check_create(validated_data)
        if validated_data["risk_assessment"].is_locked:
            raise PermissionDenied(risk.LOCKED)
        return folder

    def save_new(self, serializer: Any) -> None:
        scenario = create_with_ref(RiskScenario, dict(serializer.validated_data))
        reviews.deprecate(scenario.risk_assessment)  # P1-1: a scenario change is an assessment change
        serializer.instance = self.get_queryset().get(pk=scenario.pk)

    def perform_update(self, serializer: Any) -> None:
        reviews.deprecate(serializer.instance.risk_assessment)  # its assessment is fixed (immutable)
        super().perform_update(serializer)
        serializer.instance = self.get_queryset().get(pk=serializer.instance.pk)

    def perform_destroy(self, instance: Any) -> None:
        reviews.deprecate(instance.risk_assessment)
        super().perform_destroy(instance)

    @extend_schema(
        methods=["PUT"],
        request=FairInputSerializer,
        responses={
            200: RiskScenarioSerializer,
            400: inline_serializer("FairErrors", {"errors": serializers.ListField()}),
        },
        summary="Save the FAIR estimates and run the simulation (10,000 simulated years)",
    )
    @extend_schema(
        methods=["DELETE"], request=None, responses={204: None}, summary="Remove the FAIR analysis"
    )
    @action(detail=True, methods=["put", "delete"])
    def fair(self, request: Request, pk: str | None = None) -> Response:
        scenario = self.get_object()
        if request.method == "DELETE":
            RiskScenario.objects.filter(pk=scenario.pk).update(fair=None, updated_at=timezone.now())
            reviews.deprecate(scenario.risk_assessment)
            return Response(status=204)
        serializer = FairInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reviews.deprecate(scenario.risk_assessment)
        currency = str(GlobalSettings.load().value.get("currency") or "")
        scenario.fair = fair.analyse(scenario.pk, serializer.validated_data, currency)
        scenario.save(update_fields=["fair", "updated_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=scenario.pk)).data)

    @extend_schema(
        request=GapControlSerializer,
        responses={201: AppliedControlSerializer},
        summary="Create a to-do control in the scenario's domain and add it to the scenario's controls",
    )
    @action(detail=True, methods=["post"], url_path="create-applied-control")
    def create_applied_control(self, request: Request, pk: str | None = None) -> Response:
        """FR-RSK-06 / §7.10: the same action as for requirements, linked to `applied_controls`."""
        scenario = self.get_object()
        response = create_gap_control(self, request, scenario, scenario.applied_controls, scenario.folder)
        if response.status_code < 300:
            reviews.deprecate(scenario.risk_assessment)
        return response
