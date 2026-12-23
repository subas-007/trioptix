"""Audits and requirement assessments API — Spec §6.5, §7, FR-CMP-01…10, 12."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import transaction
from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.text import slugify
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_field, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core import compliance
from core import evidence as evidence_service
from core.api import (
    CREATE_DENIED,
    BaseModelSerializer,
    BaseModelViewSet,
    Conflict,
    ScopedRelatedField,
    csv_rows,
)
from core.control_views import AppliedControlSerializer, GapControlSerializer, create_gap_control
from core.evidence_views import NAME_TAKEN as EVIDENCE_NAME_TAKEN
from core.evidence_views import EvidenceSerializer, EvidenceViewSet, UploadEvidenceSerializer
from core.models import (
    AppliedControl,
    ComplianceAssessment,
    Evidence,
    FilteringLabel,
    Perimeter,
    RequirementAssessment,
    RequirementAssignment,
)
from iam import rbac
from iam.models import Folder, User
from library.models import Framework, RequirementNode
from library.views import RequirementNodeSerializer, nest

DUE_DATE_PAST = "The due date cannot be in the past."
DUE_DATE_PAST_WARNING = "The due date is in the past."
FRAMEWORK_IMMUTABLE = "The framework of an audit cannot be changed."
BASELINE_FRAMEWORK = "The baseline must be an audit of the same framework."
NAME_VERSION_TAKEN = "An audit with this name and version already exists on this perimeter."
AUDIT_LOCKED = "Audit is locked."  # OQ-04: 403 with this exact text
NA_JUSTIFICATION = "A justification is required for Not applicable."
SECTION_NOT_ASSESSABLE = "This requirement is a section and cannot be assessed."
# LG-04 FIELDS_OK: what an assignee (without a normal change grant) may change.
ASSIGNEE_FIELDS = frozenset(
    {"result", "score", "is_scored", "observation", "status", "evidences", "applied_controls", "answers"}
)
ASSIGNEE_FIELD_DENIED = (
    "As an assignee you can change only the result, score, observation, status, evidences and controls."
)
RA_EDIT_ACTIONS = frozenset({"update", "partial_update", "create_applied_control", "upload_evidence"})


def done_blocked(progress: int) -> str:
    return f"An audit can be done only when every requirement is assessed (progress {progress}%)."


class ComplianceAssessmentSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    perimeter = ScopedRelatedField(model=Perimeter)
    framework = ScopedRelatedField(model=Framework)
    authors = ScopedRelatedField(model=User, many=True, required=False)
    reviewers = ScopedRelatedField(model=User, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)
    baseline = ScopedRelatedField(
        model=ComplianceAssessment, write_only=True, required=False, allow_null=True
    )
    force = serializers.BooleanField(write_only=True, required=False, default=False)
    requirements_count = serializers.IntegerField(read_only=True)
    selected_count = serializers.IntegerField(read_only=True)
    progress = serializers.SerializerMethodField()
    compliance_percentage = serializers.SerializerMethodField()
    score = serializers.SerializerMethodField()

    class Meta:
        model = ComplianceAssessment
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "perimeter",
            "framework",
            "version",
            "status",
            "eta",
            "due_date",
            "authors",
            "reviewers",
            "observation",
            "is_locked",
            "selected_implementation_groups",
            "min_score",
            "max_score",
            "scores_definition",
            "score_calculation_method",
            "filtering_labels",
            "baseline",
            "requirements_count",
            "selected_count",
            "progress",
            "compliance_percentage",
            "score",
            "force",
            "created_at",
            "updated_at",
        )
        # Lock and done rules land with WBS 2.4; the sum method and documentation score are R2.
        read_only_fields = (
            "is_locked",
            "min_score",
            "max_score",
            "scores_definition",
            "score_calculation_method",
            "created_at",
            "updated_at",
        )

    def get_progress(self, obj: Any) -> int:
        return int(compliance.summary(obj)["progress"])

    def get_compliance_percentage(self, obj: Any) -> int | None:
        value: int | None = compliance.summary(obj)["compliance_percentage"]
        return value

    def get_score(self, obj: Any) -> float | None:
        value: float | None = compliance.summary(obj)["score"]
        return value

    def validate_due_date(self, value: Any) -> Any:
        # FR-CMP-07: refused on create; on update the view only warns.
        if self.instance is None and value is not None and value < timezone.localdate():
            raise ValidationError(DUE_DATE_PAST)
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: ComplianceAssessment | None = self.instance
        if instance is not None:
            if "framework" in attrs and attrs["framework"].pk != instance.framework_id:
                raise ValidationError({"framework": [FRAMEWORK_IMMUTABLE]})
            attrs.pop("framework", None)
            if attrs.pop("baseline", None) is not None:
                raise ValidationError(
                    {"baseline": ["A baseline can only be given when the audit is created."]}
                )
        framework: Framework = attrs.get("framework") or instance.framework  # type: ignore[union-attr]
        perimeter: Perimeter = attrs.get("perimeter") or instance.perimeter  # type: ignore[union-attr]
        if "perimeter" in attrs:
            # The audit lives in its perimeter's domain (Spec §6.5: folder MUST equal it).
            attrs["folder"] = perimeter.folder

        baseline = attrs.get("baseline")
        if baseline is not None and baseline.framework_id != framework.pk:
            raise ValidationError({"baseline": [BASELINE_FRAMEWORK]})

        groups = attrs.get("selected_implementation_groups")
        if groups is not None:
            known = compliance.framework_groups(framework)
            if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
                raise ValidationError({"selected_implementation_groups": ["Give a list of group ids."]})
            unknown = sorted(set(groups) - set(known))
            if unknown:
                raise ValidationError(
                    {
                        "selected_implementation_groups": [
                            f"Unknown implementation group: {', '.join(unknown)}."
                        ]
                    }
                )
            attrs["selected_implementation_groups"] = list(dict.fromkeys(groups))

        # LG-10: done needs every requirement assessed, unless the caller (who may change it) forces it.
        force = attrs.pop("force", False)
        status = attrs.get("status")
        if status == ComplianceAssessment.Status.DONE and getattr(instance, "status", None) != status:
            done = compliance.audit_progress(instance) if instance is not None else 0
            if done < 100 and not force:
                raise ValidationError({"status": [done_blocked(done)]})

        name = attrs.get("name", getattr(instance, "name", ""))
        version = attrs.get("version", getattr(instance, "version", "1.0"))
        clash = ComplianceAssessment.objects.filter(perimeter=perimeter, name=name, version=version)
        if instance is not None:
            clash = clash.exclude(pk=instance.pk)
        if clash.exists():
            raise ValidationError({"name": [NAME_VERSION_TAKEN]})
        return attrs


class ComplianceAssessmentViewSet(BaseModelViewSet):
    feature_flag = "compliance"
    model = ComplianceAssessment
    serializer_class = ComplianceAssessmentSerializer
    filterset_fields: ClassVar = ["folder", "perimeter", "framework", "status", "filtering_labels"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["name", "ref_id", "status", "eta", "due_date", "created_at"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "perimeter", "framework")
            .prefetch_related("authors", "reviewers", "filtering_labels")
            .annotate(**compliance.metric_annotations())
        )

    permission_overrides: ClassVar = {
        "lock": "change_complianceassessment",
        "unlock": "change_complianceassessment",
    }

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        super().check_object_permissions(request, obj)
        # LG-11: a locked audit accepts only reads and unlock.
        if self.action in {"update", "partial_update", "destroy"} and obj.is_locked:
            raise PermissionDenied(AUDIT_LOCKED)

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        can_change = rights["change"]
        if obj.is_locked:
            rights = {"change": False, "delete": False}
        rights["lock"] = can_change and not obj.is_locked
        rights["unlock"] = can_change and obj.is_locked
        return rights

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["perimeter"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        data = dict(serializer.validated_data)
        baseline = data.pop("baseline", None)
        audit = compliance.create_audit(data, baseline=baseline)
        # Re-read through the annotated queryset so the counts are in the 201 body.
        serializer.instance = self.get_queryset().get(pk=audit.pk)

    def perform_update(self, serializer: Any) -> None:
        before = serializer.instance.selected_implementation_groups
        super().perform_update(serializer)
        if serializer.instance.selected_implementation_groups != before:
            compliance.apply_groups(serializer.instance)
        if serializer.instance.folder_id:
            for related in (
                serializer.instance.requirement_assessments,
                serializer.instance.requirement_assignments,
            ):
                related.exclude(folder_id=serializer.instance.folder_id).update(
                    folder_id=serializer.instance.folder_id
                )

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        super().update(request, *args, **kwargs)
        audit = self.get_queryset().get(pk=kwargs["pk"])
        data = dict(self.get_serializer(audit).data)
        # FR-CMP-07: a past due date is accepted on update, with a warning.
        if audit.due_date is not None and audit.due_date < timezone.localdate():
            data["warnings"] = [DUE_DATE_PAST_WARNING]
        return Response(data)

    # --- lock (FR-CMP-09, LG-11) ---
    def _set_lock(self, locked: bool) -> Response:
        audit = self.get_object()
        if audit.is_locked == locked:
            raise Conflict("The audit is already locked." if locked else "The audit is not locked.")
        audit.is_locked = locked
        audit.save(update_fields=["is_locked", "updated_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=audit.pk)).data)

    @extend_schema(request=None, summary="Lock the audit: it and its requirements become read-only")
    @action(detail=True, methods=["post"])
    def lock(self, request: Request, pk: str | None = None) -> Response:
        return self._set_lock(True)

    @extend_schema(request=None, summary="Unlock the audit")
    @action(detail=True, methods=["post"])
    def unlock(self, request: Request, pk: str | None = None) -> Response:
        return self._set_lock(False)

    # --- export (FR-CMP-11) ---
    @extend_schema(
        responses={(200, "text/csv"): OpenApiResponse(OpenApiTypes.STR, description="CSV with a header row")},
        summary="Export the audit: one row per requirement the caller may view",
        operation_id="compliance_assessments_export_audit_csv",
    )
    @action(detail=True, methods=["get"], url_path="export/csv", url_name="export-audit-csv")
    def export_audit_csv(self, request: Request, pk: str | None = None) -> StreamingHttpResponse:
        audit = self.get_object()
        visible = (
            RequirementAssessment.objects.filter(
                compliance_assessment=audit,
                pk__in=rbac.viewable_ids(request.user, RequirementAssessment),
            )
            .select_related("requirement")
            .prefetch_related("applied_controls", "evidences")
            .order_by("requirement__order_id")
        )
        rows = compliance.audit_csv_rows(audit, visible)
        header = list(compliance.AUDIT_CSV_HEADER)
        response = StreamingHttpResponse(csv_rows(header, iter(rows)), content_type="text/csv; charset=utf-8")
        name = slugify(audit.name) or "audit"
        response["Content-Disposition"] = (
            f'attachment; filename="audit-{name}-{timezone.localdate().isoformat()}.csv"'
        )
        return response

    # --- metrics and tree (FR-CMP-06, FR-CMP-10) ---
    @extend_schema(
        responses={
            200: inline_serializer(
                "AuditMetrics",
                {
                    "assessable_count": serializers.IntegerField(),
                    "progress": serializers.IntegerField(),
                    "results": serializers.DictField(child=serializers.IntegerField()),
                    "compliance_percentage": serializers.IntegerField(allow_null=True),
                    "score": serializers.FloatField(allow_null=True),
                    "statuses": serializers.DictField(child=serializers.IntegerField()),
                },
            )
        },
        summary="Progress, result distribution, compliance percentage, score and status counts",
    )
    @action(detail=True, methods=["get"])
    def metrics(self, request: Request, pk: str | None = None) -> Response:
        return Response(compliance.metrics(self.get_object()))

    @extend_schema(
        responses={
            200: inline_serializer(
                "AuditTree", {"id": serializers.UUIDField(), "children": serializers.ListField()}
            )
        },
        summary="The audit's requirements as a nested tree, each with its assessment summary",
    )
    @action(detail=True, methods=["get"])
    def tree(self, request: Request, pk: str | None = None) -> Response:
        audit = self.get_object()
        nodes = RequirementNode.objects.filter(framework_id=audit.framework_id).order_by("order_id")
        data = RequirementNodeSerializer(nodes, many=True, context=self.get_serializer_context()).data
        # ADR-0004: an assignee without a role on the audit sees only its assigned requirements.
        visible = RequirementAssessment.objects.filter(
            compliance_assessment=audit,
            pk__in=rbac.viewable_ids(request.user, RequirementAssessment),
        )
        assessments = {str(ra.requirement_id): ra for ra in visible}
        partial = not rbac.is_access_allowed(request.user, "view_requirementassessment", audit.folder)

        def assessment(node: Any) -> dict[str, Any]:
            ra = assessments.get(str(node["id"]))
            if ra is None:
                return {"assessment": None}
            return {
                "assessment": {
                    "id": str(ra.pk),
                    "result": ra.result,
                    "status": ra.status,
                    "score": ra.score,
                    "is_scored": ra.is_scored,
                    "selected": ra.selected,
                    "review_state": ra.review_state,
                }
            }

        children = nest(data, assessment)
        if partial:
            children = prune(children)
        return Response({"id": str(audit.pk), "str": str(audit), "children": children})


def prune(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the nodes that carry a visible assessment, with the sections above them."""
    kept = []
    for item in items:
        item["children"] = prune(item["children"])
        if item.get("assessment") is not None or item["children"]:
            kept.append(item)
    return kept


# --- requirement assessments (FR-CMP-05, 09, 12; LG-11, LG-12) -----------------------------------


class RequirementAssessmentSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    compliance_assessment = ScopedRelatedField(read_only=True)
    requirement = ScopedRelatedField(read_only=True)
    ref_id = serializers.CharField(source="requirement.ref_id", read_only=True)
    name = serializers.CharField(source="requirement.name", read_only=True)
    assessable = serializers.BooleanField(source="requirement.assessable", read_only=True)
    applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    evidences = ScopedRelatedField(model=Evidence, many=True, required=False)
    assignment = serializers.SerializerMethodField(
        help_text="The open assignment holding this requirement (banner, FR-ASG-09), or null"
    )

    class Meta:
        model = RequirementAssessment
        fields = (
            "id",
            "folder",
            "compliance_assessment",
            "requirement",
            "ref_id",
            "name",
            "assessable",
            "status",
            "result",
            "score",
            "is_scored",
            "observation",
            "eta",
            "due_date",
            "selected",
            "review_state",
            "review_observation",
            "applied_controls",
            "evidences",
            "assignment",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("selected", "created_at", "updated_at")

    @extend_schema_field(
        inline_serializer(
            "OpenAssignment",
            {
                "id": serializers.UUIDField(),
                "status": serializers.CharField(),
                "assignees": serializers.ListField(child=serializers.CharField()),
            },
            allow_null=True,
        )
    )
    def get_assignment(self, obj: RequirementAssessment) -> dict[str, Any] | None:
        for assignment in obj.assignments.all():
            if assignment.status != RequirementAssignment.Status.CLOSED:
                return {
                    "id": str(assignment.pk),
                    "status": assignment.status,
                    "assignees": sorted(str(u) for u in assignment.assignees.all()),
                }
        return None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        ra: RequirementAssessment = self.instance  # type: ignore[assignment]
        if not ra.requirement.assessable:
            raise ValidationError(SECTION_NOT_ASSESSABLE)
        result = attrs.get("result", ra.result)
        observation = attrs.get("observation", ra.observation) or ""
        if result == RequirementAssessment.Result.NOT_APPLICABLE and not observation.strip():
            raise ValidationError({"observation": [NA_JUSTIFICATION]})
        if attrs.get("is_scored", ra.is_scored):
            audit = ra.compliance_assessment
            score = attrs.get("score", ra.score)
            if score is None or not audit.min_score <= score <= audit.max_score:
                raise ValidationError(
                    {"score": [f"The score must be between {audit.min_score} and {audit.max_score}."]}
                )
        return attrs


class RequirementAssessmentViewSet(BaseModelViewSet):
    """Created with their audit and deleted with it; here they are only read and updated."""

    feature_flag = "compliance"

    model = RequirementAssessment
    serializer_class = RequirementAssessmentSerializer
    http_method_names = ("get", "post", "patch", "put", "head", "options")
    filterset_fields: ClassVar = [
        "compliance_assessment",
        "result",
        "status",
        "selected",
        "review_state",
        "applied_controls",
        "evidences",
        "assignments",
    ]
    search_fields: ClassVar = ["requirement__ref_id", "requirement__name", "observation"]
    ordering_fields: ClassVar = ["requirement__order_id", "result", "status", "updated_at"]
    ordering: ClassVar = ["compliance_assessment", "requirement__order_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "compliance_assessment", "requirement", "requirement__framework")
            .prefetch_related("applied_controls", "evidences", "assignments__assignees")
        )

    def assignee_only(self, obj: Any) -> bool:
        """LG-04: no normal change grant, but an assignee of a started, editable assignment."""
        user = self.request.user
        return not rbac.can_on_object(user, "change", obj) and rbac.can_edit_as_assignee(user, obj)

    permission_overrides: ClassVar = {
        "create_applied_control": "change_requirementassessment",
        "upload_evidence": "change_requirementassessment",
    }

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Requirement assessments are made with their audit (FR-CMP-01); POST serves actions only.
        raise MethodNotAllowed("POST")

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        # LG-04 order, once visible (404 came first): assessable (400) → lock (403) → permission (403).
        if self.action in RA_EDIT_ACTIONS:
            if not obj.requirement.assessable:
                raise ValidationError({"non_field_errors": [SECTION_NOT_ASSESSABLE]})
            if obj.compliance_assessment.is_locked:
                raise PermissionDenied(AUDIT_LOCKED)
            if self.action != "create_applied_control" and self.assignee_only(obj):
                data = request.data if hasattr(request.data, "keys") else {}
                if self.action != "upload_evidence" and set(data.keys()) - ASSIGNEE_FIELDS:
                    raise PermissionDenied(ASSIGNEE_FIELD_DENIED)
                return
        super().check_object_permissions(request, obj)

    @extend_schema(
        request=GapControlSerializer,
        responses={201: AppliedControlSerializer},
        summary="Create a to-do control in the audit's domain and link it to this requirement",
    )
    @action(detail=True, methods=["post"], url_path="create-applied-control")
    def create_applied_control(self, request: Request, pk: str | None = None) -> Response:
        """FR-CMP-13 / §7.10: gap → remediation, atomically."""
        ra = self.get_object()
        if not ra.requirement.assessable:
            raise ValidationError(SECTION_NOT_ASSESSABLE)
        return create_gap_control(self, request, ra, ra.applied_controls, ra.compliance_assessment.folder)

    @extend_schema(
        request={"multipart/form-data": UploadEvidenceSerializer},
        responses={201: EvidenceSerializer},
        summary="Upload new evidence: an Evidence and its first revision, linked to this requirement",
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="upload-evidence",
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def upload_evidence(self, request: Request, pk: str | None = None) -> Response:
        """§11.3 item 3: "upload new → creates Evidence + Revision", in the audit's domain, atomically."""
        ra = self.get_object()
        if not ra.requirement.assessable:
            raise ValidationError(SECTION_NOT_ASSESSABLE)
        folder = ra.compliance_assessment.folder
        # Assignees may add evidence on their assigned items (§6.2 "VAC on assigned items").
        if not self.assignee_only(ra):
            for perm in ("add_evidence", "add_evidencerevision"):
                if not rbac.is_access_allowed(request.user, perm, folder):
                    raise PermissionDenied(CREATE_DENIED)
        body = UploadEvidenceSerializer(data=request.data, context=self.get_serializer_context())
        body.is_valid(raise_exception=True)
        data = body.validated_data
        if evidence_service.name_taken(folder.pk, data["name"]):
            raise ValidationError({"name": [EVIDENCE_NAME_TAKEN]})
        with transaction.atomic():
            created = evidence_service.create_evidence(
                {"name": data["name"], "description": data.get("description", ""), "folder": folder}
            )
            evidence_service.add_revision(
                created,
                upload=data.get("attachment"),
                checked=data.get("checked"),
                link=data.get("link", ""),
                observation=data.get("observation", ""),
            )
            ra.evidences.add(created)
        fresh = EvidenceViewSet.queryset_for(request).get(pk=created.pk)
        return Response(EvidenceSerializer(fresh, context=self.get_serializer_context()).data, status=201)

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        locked = obj.compliance_assessment.is_locked
        open_ = not locked and obj.requirement.assessable
        assignee = open_ and self.assignee_only(obj)
        full = rights["change"] and open_
        folder = obj.compliance_assessment.folder
        user = self.request.user
        return {
            "upload_evidence": assignee
            or (
                full
                and rbac.is_access_allowed(user, "add_evidence", folder)
                and rbac.is_access_allowed(user, "add_evidencerevision", folder)
            ),
            "change": full or assignee,
            # LG-04: assignees change only ASSIGNEE_FIELDS, so the reviewer flag stays with the team.
            "review": full,
            "assignee_only": assignee,
            "delete": False,
            # §7.10: change here and add_appliedcontrol in the audit's domain.
            "create_control": full and rbac.is_access_allowed(user, "add_appliedcontrol", folder),
        }
