"""Requirement assignments API — Spec §6.5, §7.6, §9.2, FR-ASG-01…10, LG-13."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db.models import Case, Count, IntegerField, Q, Value, When
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core import assignments
from core.api import BaseModelSerializer, BaseModelViewSet, Conflict, ScopedRelatedField, request_user
from core.compliance import progress
from core.models import (
    ComplianceAssessment,
    RequirementAssessment,
    RequirementAssignment,
    RequirementAssignmentEvent,
)
from iam import rbac
from iam.models import Folder, Team, User

S = RequirementAssignment.Status
AUDIT_IMMUTABLE = "The audit of an assignment cannot be changed."
# My assignments: what needs the assignee first (§11.3 item 5).
STATUS_RANK = {S.CHANGES_REQUESTED: 0, S.IN_PROGRESS: 1, S.SUBMITTED: 2, S.CLOSED: 3, S.DRAFT: 4}


class AssignmentSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    compliance_assessment = ScopedRelatedField(model=ComplianceAssessment)
    framework = ScopedRelatedField(source="compliance_assessment.framework", read_only=True)
    assignees = ScopedRelatedField(model=User, many=True, required=False)
    teams = ScopedRelatedField(model=Team, many=True, required=False)
    requirement_assessments = ScopedRelatedField(model=RequirementAssessment, many=True)
    requirements_count = serializers.SerializerMethodField()
    assessed_count = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()
    notes = serializers.SerializerMethodField(help_text="The reviewer's notes while changes are requested")

    class Meta:
        model = RequirementAssignment
        fields = (
            "id",
            "folder",
            "compliance_assessment",
            "framework",
            "assignees",
            "teams",
            "requirement_assessments",
            "status",
            "requirements_count",
            "assessed_count",
            "progress",
            "notes",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("status", "created_at", "updated_at")

    def _counts(self, obj: RequirementAssignment) -> tuple[int, int]:
        total = getattr(obj, "requirements_count", None)
        assessed = getattr(obj, "assessed_count", None)
        if total is None or assessed is None:
            ras = obj.requirement_assessments.all()
            total = ras.count()
            assessed = ras.exclude(result=RequirementAssessment.Result.NOT_ASSESSED).count()
        return int(total), int(assessed)

    def get_requirements_count(self, obj: RequirementAssignment) -> int:
        return self._counts(obj)[0]

    def get_assessed_count(self, obj: RequirementAssignment) -> int:
        return self._counts(obj)[1]

    def get_progress(self, obj: RequirementAssignment) -> int:
        total, assessed = self._counts(obj)
        return progress(total, assessed)

    def get_notes(self, obj: RequirementAssignment) -> str:
        return assignments.latest_notes(obj)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: RequirementAssignment | None = self.instance  # type: ignore[assignment]
        audit = attrs.get("compliance_assessment")
        if instance is not None:
            if audit is not None and audit.pk != instance.compliance_assessment_id:
                raise ValidationError({"compliance_assessment": [AUDIT_IMMUTABLE]})
            audit = instance.compliance_assessment
        if audit is None:
            raise ValidationError({"compliance_assessment": ["This field is required."]})
        if "assignees" in attrs or "teams" in attrs or instance is None:
            people = attrs.get("assignees", instance.assignees.all() if instance else [])
            teams = attrs.get("teams", instance.teams.all() if instance else [])
            if not people and not teams:
                raise ValidationError({"assignees": [assignments.ASSIGNEES_REQUIRED]})
        if "requirement_assessments" in attrs or instance is None:
            ras = list(attrs.get("requirement_assessments") or [])
            errors = assignments.composition_errors(audit, ras)
            if errors:
                raise ValidationError(errors)
            clash = assignments.overlapping(ras, exclude=instance.pk if instance else None)
            if clash:
                raise ValidationError(
                    {"requirement_assessments": [assignments.OVERLAP.format(", ".join(clash))]}
                )
        return attrs


class EventSerializer(serializers.ModelSerializer):
    event_actor = ScopedRelatedField(read_only=True)

    class Meta:
        model = RequirementAssignmentEvent
        fields = ("id", "event_type", "event_actor", "event_notes", "created_at")


class NotesSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)


class RequirementAssignmentViewSet(BaseModelViewSet):
    feature_flag = "compliance"
    model = RequirementAssignment
    serializer_class = AssignmentSerializer
    filterset_fields: ClassVar = ["folder", "compliance_assessment", "status", "assignees"]
    # The cross-audit list (docs/12 Compliance · Assignments, OQ-25): find by audit or assignee.
    search_fields: ClassVar = [
        "compliance_assessment__name",
        "compliance_assessment__ref_id",
        "assignees__email",
        "assignees__first_name",
        "assignees__last_name",
    ]
    ordering_fields: ClassVar = ["created_at", "updated_at", "status", "compliance_assessment__name"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = dict.fromkeys(
        assignments.HOLDER_ACTIONS, "transition_requirementassignment"
    )

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "compliance_assessment", "compliance_assessment__framework")
            .prefetch_related("assignees", "teams", "requirement_assessments__requirement")
            .annotate(
                requirements_count=Count("requirement_assessments", distinct=True),
                assessed_count=Count(
                    "requirement_assessments",
                    filter=~Q(requirement_assessments__result=RequirementAssessment.Result.NOT_ASSESSED),
                    distinct=True,
                ),
            )
        )

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        if self.action == "submit":
            # LG-13: submit belongs to the assignees, whatever their roles.
            if not obj.is_assignee(request.user):
                raise PermissionDenied(assignments.ONLY_ASSIGNEES)
            return
        super().check_object_permissions(request, obj)
        if self.action in {"update", "partial_update", "destroy"} and obj.status != S.DRAFT:
            raise Conflict(assignments.EDIT_ONLY_DRAFT)  # FR-ASG-07

    def object_permissions(self, obj: Any) -> dict[str, Any]:
        rights: dict[str, Any] = super().object_permissions(obj)
        draft = obj.status == S.DRAFT
        user = self.request.user
        holder = rbac.is_access_allowed(user, "transition_requirementassignment", rbac.get_iam_folder(obj))
        assignee = obj.is_assignee(user)
        rights["change"] = rights["change"] and draft
        rights["delete"] = rights["delete"] and draft
        rights["actions"] = assignments.available_actions(obj, holder=holder, assignee=assignee)
        return rights

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["compliance_assessment"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        folder = serializer.validated_data["compliance_assessment"].folder
        created = serializer.save(folder=folder)
        assignments.record(created, request_user(self.request))
        serializer.instance = self.get_queryset().get(pk=created.pk)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        super().update(request, *args, **kwargs)
        return Response(self.get_serializer(self.get_queryset().get(pk=kwargs["pk"])).data)

    # --- transitions (LG-13) ---
    def _move(self, request: Request, name: str) -> Response:
        assignment = self.get_object()
        notes = ""
        if name == "request_changes":
            body = NotesSerializer(data=request.data)
            body.is_valid(raise_exception=True)
            notes = body.validated_data.get("notes", "")
        moved = assignments.transition(assignment, name, request_user(request), notes)
        # The caller may lose sight of a draft (assignees do); answer from the moved object then.
        fresh = self.get_queryset().filter(pk=moved.pk).first() or moved
        return Response(self.get_serializer(fresh).data)

    @extend_schema(request=None, responses=AssignmentSerializer, summary="Start: draft → in progress")
    @action(detail=True, methods=["post"])
    def start(self, request: Request, pk: str | None = None) -> Response:
        return self._move(request, "start")

    @extend_schema(
        request=None,
        responses=AssignmentSerializer,
        summary="Submit for review (assignees); every requirement must be assessed",
    )
    @action(detail=True, methods=["post"])
    def submit(self, request: Request, pk: str | None = None) -> Response:
        return self._move(request, "submit")

    @extend_schema(
        request=NotesSerializer, responses=AssignmentSerializer, summary="Request changes, with notes"
    )
    @action(detail=True, methods=["post"], url_path="request-changes")
    def request_changes(self, request: Request, pk: str | None = None) -> Response:
        return self._move(request, "request_changes")

    @extend_schema(request=None, responses=AssignmentSerializer, summary="Close a submitted assignment")
    @action(detail=True, methods=["post"])
    def close(self, request: Request, pk: str | None = None) -> Response:
        return self._move(request, "close")

    @extend_schema(
        request=None, responses=AssignmentSerializer, summary="Reopen for review: closed → submitted"
    )
    @action(detail=True, methods=["post"])
    def reopen(self, request: Request, pk: str | None = None) -> Response:
        return self._move(request, "reopen")

    @extend_schema(request=None, responses=AssignmentSerializer, summary="Back to draft for editing")
    @action(detail=True, methods=["post"], url_path="reopen-for-editing")
    def reopen_for_editing(self, request: Request, pk: str | None = None) -> Response:
        return self._move(request, "reopen_for_editing")

    @extend_schema(responses=EventSerializer(many=True), summary="Transition history, oldest first")
    @action(detail=True, methods=["get"])
    def events(self, request: Request, pk: str | None = None) -> Response:
        assignment = self.get_object()
        events = assignment.events.select_related("event_actor").order_by("created_at")
        return Response(EventSerializer(events, many=True, context=self.get_serializer_context()).data)

    @extend_schema(
        responses=AssignmentSerializer(many=True),
        summary="The caller's started assignments, what needs them first",
    )
    @action(detail=False, methods=["get"])
    def mine(self, request: Request) -> Response:
        rank = Case(
            *[When(status=s, then=Value(n)) for s, n in STATUS_RANK.items()], output_field=IntegerField()
        )
        qs = (
            self.get_queryset()
            .filter(
                RequirementAssignment.assigned_to(request.user), status__in=rbac.ASSIGNMENT_VISIBLE_STATUSES
            )
            .annotate(rank=rank)
            .order_by("rank", "-updated_at")
        )
        return Response(self.get_serializer(qs, many=True).data)
