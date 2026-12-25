"""Core resources for Phase 1: perimeters, filtering labels, platform endpoints."""

from __future__ import annotations

from typing import Any, ClassVar

from auditlog.models import LogEntry
from django.conf import settings
from django.db import connection
from django.db.models.functions import Lower
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField, choices_payload
from core.models import (
    AppliedControl,
    Asset,
    Campaign,
    ComplianceAssessment,
    ComplianceAssessmentReview,
    Evidence,
    FilteringLabel,
    Perimeter,
    RequirementAssessment,
    RequirementAssignment,
    RiskAssessment,
    RiskAssessmentReview,
    RiskScenario,
    Vulnerability,
)
from core.pagination import DefaultPagination
from core.services import next_ref_id
from ebios.models import EbiosStudy, RoTo, Stakeholder
from governance.models import (
    Finding,
    FindingsAssessment,
    Incident,
    RiskAcceptance,
    SecurityException,
    TimelineEntry,
)
from iam import rbac
from iam.models import Folder
from library.models import ReferenceControl, RequirementNode
from resilience.models import BusinessImpactAnalysis
from secops.models import Patch, ThreatIndicator
from vendors.models import Vendor, VendorFinding, VendorReview


class PerimeterSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)

    class Meta:
        model = Perimeter
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "lc_status",
            "filtering_labels",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def validate_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError("A perimeter must belong to a domain.")
        return folder

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        folder = attrs.get("folder") or getattr(self.instance, "folder", None)
        name = attrs.get("name") or getattr(self.instance, "name", "")
        clash = Perimeter.objects.annotate(lname=Lower("name")).filter(folder=folder, lname=name.lower())
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if folder is not None and clash.exists():
            raise ValidationError({"name": ["A perimeter with this name already exists in this domain."]})
        return attrs


class PerimeterViewSet(BaseModelViewSet):
    model = Perimeter
    serializer_class = PerimeterSerializer
    filterset_fields: ClassVar = ["folder", "lc_status", "filtering_labels"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["name", "ref_id", "lc_status", "created_at"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder").prefetch_related("filtering_labels")

    def save_new(self, serializer: Any) -> None:
        folder = serializer.validated_data["folder"]
        ref_id = serializer.validated_data.get("ref_id") or next_ref_id(
            Perimeter, folder, Perimeter.REF_ID_PREFIX
        )
        serializer.save(ref_id=ref_id)


class FilteringLabelSerializer(BaseModelSerializer):
    class Meta:
        model = FilteringLabel
        fields = ("id", "label", "created_at", "updated_at")
        read_only_fields = ("created_at", "updated_at")


class FilteringLabelViewSet(BaseModelViewSet):
    """Labels live in root. Anyone holding add_filteringlabel creates; only admins change/delete."""

    model = FilteringLabel
    serializer_class = FilteringLabelSerializer
    search_fields: ClassVar = ["label"]
    ordering_fields: ClassVar = ["label"]
    ordering: ClassVar = ["label"]

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        root = Folder.get_root_folder()
        validated_data["folder"] = root
        return root


# --- platform -------------------------------------------------------------------------


class HealthView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        responses={200: inline_serializer("Health", {"status": serializers.CharField()})},
        summary="Liveness + database check",
    )
    def get(self, request: Request) -> Response:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return Response({"status": "unavailable"}, status=503)
        return Response({"status": "ok"})


class BuildView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        responses={
            200: inline_serializer(
                "Build",
                {
                    "product": serializers.CharField(),
                    "version": serializers.CharField(),
                    "commit": serializers.CharField(),
                },
            )
        },
        summary="Build information",
    )
    def get(self, request: Request) -> Response:
        return Response(
            {"product": settings.PRODUCT_NAME, "version": settings.VERSION, "commit": settings.BUILD_COMMIT}
        )


class AuditLogView(APIView):
    """FR-PLT-02: admin only, filterable by actor, model and date."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(
        parameters=[
            OpenApiParameter("actor", str),
            OpenApiParameter("model", str),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
        ],
        responses={
            200: inline_serializer(
                "AuditLogPage", {"count": serializers.IntegerField(), "results": serializers.ListField()}
            )
        },
        summary="Audit log (administrators)",
    )
    def get(self, request: Request) -> Response:
        if not rbac.is_access_allowed(request.user, "view_logentry", Folder.get_root_folder_id()):
            raise PermissionDenied()
        qs = LogEntry.objects.select_related("actor", "content_type").order_by("-timestamp")
        params = request.query_params
        if params.get("actor"):
            qs = qs.filter(actor_id=params["actor"])
        if params.get("model"):
            qs = qs.filter(content_type__model=params["model"].lower())
        if params.get("date_from"):
            qs = qs.filter(timestamp__date__gte=params["date_from"])
        if params.get("date_to"):
            qs = qs.filter(timestamp__date__lte=params["date_to"])
        paginator = DefaultPagination()
        page: list[Any] = paginator.paginate_queryset(qs, request, view=self) or []
        actions = dict(LogEntry.Action.choices)
        return paginator.get_paginated_response(
            [
                {
                    "id": e.pk,
                    "timestamp": e.timestamp,
                    "actor": {"id": str(e.actor_id), "str": str(e.actor)} if e.actor_id else None,
                    "action": actions.get(e.action, e.action),
                    "model": e.content_type.model,
                    "object_id": e.object_pk,
                    "object_repr": e.object_repr,
                    "changes": e.changes,
                }
                for e in page
            ]
        )


# --- choice endpoints (§9.4) --------------------------------------------------------------

CHOICE_FIELDS: dict[str, tuple[Any, str]] = {
    "folders/content_type": (Folder, "content_type"),
    "perimeters/lc_status": (Perimeter, "lc_status"),
    "compliance-assessments/status": (ComplianceAssessment, "status"),
    "requirement-assessments/status": (RequirementAssessment, "status"),
    "requirement-assessments/result": (RequirementAssessment, "result"),
    "requirement-assessments/review_state": (RequirementAssessment, "review_state"),
    "requirement-assignments/status": (RequirementAssignment, "status"),
    "applied-controls/status": (AppliedControl, "status"),
    "applied-controls/priority": (AppliedControl, "priority"),
    "applied-controls/effort": (AppliedControl, "effort"),
    "applied-controls/control_impact": (AppliedControl, "control_impact"),
    "applied-controls/category": (AppliedControl, "category"),
    "applied-controls/csf_function": (AppliedControl, "csf_function"),
    "evidences/status": (Evidence, "status"),
    "assets/type": (Asset, "type"),
    "assets/criticality": (Asset, "criticality"),
    "vulnerabilities/status": (Vulnerability, "status"),
    "vulnerabilities/severity": (Vulnerability, "severity"),
    "patches/status": (Patch, "status"),
    "patches/severity": (Patch, "severity"),
    "threat-intel/indicator_type": (ThreatIndicator, "indicator_type"),
    "threat-intel/confidence": (ThreatIndicator, "confidence"),
    "threat-intel/severity": (ThreatIndicator, "severity"),
    "threat-intel/status": (ThreatIndicator, "status"),
    "vendors/category": (Vendor, "category"),
    "vendors/criticality": (Vendor, "criticality"),
    "vendors/data_classification": (Vendor, "data_classification"),
    "vendors/status": (Vendor, "status"),
    "vendors/review_frequency": (Vendor, "review_frequency"),
    "vendor-reviews/status": (VendorReview, "status"),
    "vendor-findings/severity": (VendorFinding, "severity"),
    "vendor-findings/status": (VendorFinding, "status"),
    "risk-assessments/status": (RiskAssessment, "status"),
    "risk-scenarios/treatment": (RiskScenario, "treatment"),
    "risk-scenarios/strength_of_knowledge": (RiskScenario, "strength_of_knowledge"),
    "reference-controls/category": (ReferenceControl, "category"),
    "reference-controls/csf_function": (ReferenceControl, "csf_function"),
    "requirement-nodes/importance": (RequirementNode, "importance"),
    # R2-3
    "risk-acceptances/state": (RiskAcceptance, "state"),
    "security-exceptions/status": (SecurityException, "status"),
    "security-exceptions/severity": (SecurityException, "severity"),
    "incidents/severity": (Incident, "severity"),
    "incidents/status": (Incident, "status"),
    "incidents/detection": (Incident, "detection"),
    "timeline-entries/entry_type": (TimelineEntry, "entry_type"),
    "findings-assessments/category": (FindingsAssessment, "category"),
    "findings-assessments/status": (FindingsAssessment, "status"),
    "findings/severity": (Finding, "severity"),
    "findings/status": (Finding, "status"),
    # R2-4
    "campaigns/status": (Campaign, "status"),
    "compliance-assessment-reviews/state": (ComplianceAssessmentReview, "state"),
    "risk-assessment-reviews/state": (RiskAssessmentReview, "state"),
    # R3-3
    "business-impact-analyses/status": (BusinessImpactAnalysis, "status"),
    "ebios-studies/status": (EbiosStudy, "status"),
    "ro-to/risk_origin": (RoTo, "risk_origin"),
    "ro-to/motivation": (RoTo, "motivation"),
    "stakeholders/category": (Stakeholder, "category"),
}


# Computed values with a fixed vocabulary (no model field behind them).
STATIC_CHOICES: dict[str, list[tuple[str, str]]] = {
    "vendor-reviews/evidence_kind": [(str(v), str(label)) for v, label in VendorReview.EvidenceKind.choices],
    "applied-controls/quadrant": [
        ("quick_win", "Quick win"),
        ("major_project", "Major project"),
        ("fill_in", "Fill-in"),
        ("questionable", "Questionable"),
    ],
    "risk-scenarios/qualifications": [
        (str(v), str(label)) for v, label in RiskScenario.Qualification.choices
    ],
}


class ChoicesView(APIView):
    permission_classes = (IsAuthenticated,)
    resource_field: str = ""

    @extend_schema(
        responses={
            200: inline_serializer(
                "Choice", {"value": serializers.CharField(), "label": serializers.CharField()}, many=True
            )
        }
    )
    def get(self, request: Request) -> Response:
        if self.resource_field in STATIC_CHOICES:
            return Response(
                [{"value": v, "label": label} for v, label in STATIC_CHOICES[self.resource_field]]
            )
        model, field = CHOICE_FIELDS[self.resource_field]
        return Response(choices_payload(model, field))
