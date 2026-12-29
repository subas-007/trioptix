"""R2-3 risk governance API: risk acceptances, security exceptions, incidents and their timeline,
findings assessments and findings (docs/13-R2-Plan.md §R2-3)."""

from __future__ import annotations

import datetime
from typing import Any, ClassVar

import django_filters
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core import clock
from core.api import BaseModelSerializer, BaseModelViewSet, Conflict, ScopedRelatedField, request_user
from core.models import (
    AppliedControl,
    Asset,
    Evidence,
    RequirementAssessment,
    RiskAssessment,
    RiskScenario,
    Vulnerability,
)
from core.services import create_with_ref
from governance.models import (
    Finding,
    FindingsAssessment,
    Incident,
    Qualification,
    RiskAcceptance,
    SecurityException,
    TimelineEntry,
)
from iam import rbac
from iam.models import Folder, User
from library.models import Threat
from secops.views import _DomainNamed

A = RiskAcceptance.State
ONLY_APPROVER = "Only the named approver can decide."
CANNOT_APPROVE = "This person cannot approve in this domain."
JUSTIFY = "Give a justification."
APPROVE_BY_ACTION = "Only the named approver approves, with Approve."
SAME_DOMAIN = "Choose objects of this domain."


def _same_domain(items: list[Any], folder: Folder, field: str) -> None:
    if any(getattr(o, "folder_id", None) != folder.pk for o in items):
        raise ValidationError({field: [SAME_DOMAIN]})


def _approver_ok(approver: User | None, perm: str, folder: Folder) -> None:
    if approver is not None and not rbac.is_access_allowed(approver, perm, folder):
        raise ValidationError({"approver": [CANNOT_APPROVE]})


# --- risk acceptances ------------------------------------------------------------------------------


class RiskAcceptanceSerializer(_DomainNamed):
    name_taken = "A risk acceptance with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    risk_scenarios = ScopedRelatedField(model=RiskScenario, many=True)
    approver = ScopedRelatedField(model=User, required=False, allow_null=True)
    requested_by = ScopedRelatedField(read_only=True)
    expired = serializers.SerializerMethodField()
    effective_state = serializers.SerializerMethodField(
        help_text="The state, or `expired` for an accepted acceptance past its expiry date"
    )

    class Meta:
        model = RiskAcceptance
        fields = (
            "id",
            "name",
            "description",
            "folder",
            "risk_scenarios",
            "approver",
            "requested_by",
            "state",
            "effective_state",
            "expired",
            "justification",
            "expiry_date",
            "submitted_at",
            "accepted_at",
            "rejected_at",
            "revoked_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "state",
            "justification",
            "submitted_at",
            "accepted_at",
            "rejected_at",
            "revoked_at",
            "created_at",
            "updated_at",
        )

    def get_expired(self, obj: RiskAcceptance) -> bool:
        return obj.is_expired(clock.today())

    def get_effective_state(self, obj: RiskAcceptance) -> str:
        return "expired" if obj.is_expired(clock.today()) else obj.state

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        folder = attrs.get("folder") or getattr(self.instance, "folder", None)
        if folder is not None:
            if "risk_scenarios" in attrs:
                if not attrs["risk_scenarios"]:
                    raise ValidationError({"risk_scenarios": ["Choose at least one risk scenario."]})
                _same_domain(attrs["risk_scenarios"], folder, "risk_scenarios")
            _approver_ok(
                attrs.get("approver", getattr(self.instance, "approver", None)),
                "approve_riskacceptance",
                folder,
            )
        return attrs


class DecisionSerializer(serializers.Serializer):
    justification = serializers.CharField(max_length=5000, trim_whitespace=True)


class RiskAcceptanceFilter(django_filters.FilterSet):
    expired = django_filters.BooleanFilter(method="filter_expired")

    class Meta:
        model = RiskAcceptance
        fields: ClassVar = ["folder", "state", "approver", "risk_scenarios"]

    def filter_expired(self, qs: Any, name: str, value: bool) -> Any:
        q = Q(state=A.ACCEPTED, expiry_date__lt=clock.today())
        return qs.filter(q) if value else qs.exclude(q)


def _notify(kind: str, users: list[Any], title: str, body: str, link: str, payload: dict[str, Any]) -> None:
    from notifications.events import emit

    emit(kind, users=[u for u in users if u is not None], title=title, body=body, link=link, payload=payload)


class RiskAcceptanceViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = RiskAcceptance
    serializer_class = RiskAcceptanceSerializer
    filterset_class = RiskAcceptanceFilter
    search_fields: ClassVar = ["name", "description"]
    ordering_fields: ClassVar = ["name", "state", "expiry_date", "created_at"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {
        "submit": "change_riskacceptance",
        "accept": "approve_riskacceptance",
        "reject": "approve_riskacceptance",
        "revoke": "approve_riskacceptance",
    }

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "approver", "requested_by")
            .prefetch_related("risk_scenarios")
        )

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        super().check_object_permissions(request, obj)
        if self.action in {"update", "partial_update"} and obj.state != A.CREATED:
            raise Conflict(
                "Only a draft can be edited. Submitted, decided and revoked acceptances are kept as they are."
            )
        if self.action in {"accept", "reject", "revoke"} and obj.approver_id != request.user.pk:
            raise PermissionDenied(ONLY_APPROVER)

    def object_permissions(self, obj: Any) -> dict[str, Any]:
        rights: dict[str, Any] = super().object_permissions(obj)
        user = self.request.user
        folder = rbac.get_iam_folder(obj)
        can_change = rights["change"]
        decides = obj.approver_id == user.pk and rbac.is_access_allowed(
            user, "approve_riskacceptance", folder
        )
        rights["change"] = can_change and obj.state == A.CREATED
        rights["actions"] = [
            a
            for a, ok in (
                ("submit", can_change and obj.state == A.CREATED),
                ("accept", decides and obj.state == A.SUBMITTED),
                ("reject", decides and obj.state == A.SUBMITTED),
                ("revoke", decides and obj.state == A.ACCEPTED),
            )
            if ok
        ]
        return rights

    def save_new(self, serializer: Any) -> None:
        serializer.save(requested_by=request_user(self.request))

    def _link(self, obj: RiskAcceptance) -> str:
        return f"/risk-acceptances/{obj.pk}"

    def _payload(self, obj: RiskAcceptance) -> dict[str, Any]:
        return {"risk_acceptance": {"id": str(obj.pk), "name": obj.name, "state": obj.state}}

    def _respond(self, obj: RiskAcceptance) -> Response:
        fresh = self.get_queryset().get(pk=obj.pk)
        data = dict(self.get_serializer(fresh).data)
        data["permissions"] = self.object_permissions(fresh)
        return Response(data)

    @extend_schema(request=None, responses={200: RiskAcceptanceSerializer}, summary="Submit to the approver")
    @action(detail=True, methods=["post"])
    def submit(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        with transaction.atomic():
            obj = RiskAcceptance.objects.select_for_update().get(pk=obj.pk)
            if obj.state != A.CREATED:
                raise Conflict("Only a draft can be submitted.")
            errors: dict[str, list[str]] = {}
            if obj.approver is None:
                errors["approver"] = ["Choose the approver."]
            if not obj.risk_scenarios.exists():
                errors["risk_scenarios"] = ["Choose at least one risk scenario."]
            if obj.expiry_date is None or obj.expiry_date <= clock.today():
                errors["expiry_date"] = ["An acceptance needs an expiry date in the future."]
            if errors:
                raise ValidationError(errors)
            _approver_ok(obj.approver, "approve_riskacceptance", obj.folder)
            obj.state, obj.submitted_at = A.SUBMITTED, timezone.now()
            obj.save(update_fields=["state", "submitted_at", "updated_at"])
            who = request_user(request)
            _notify(
                "risk_acceptance.submitted",
                [obj.approver],
                f"Risk acceptance to decide: {obj.name}",
                f"{who.email} asks you to accept the risk of {obj.risk_scenarios.count()} scenario(s) "
                f"until {obj.expiry_date.isoformat() if obj.expiry_date else ''}.",
                self._link(obj),
                self._payload(obj),
            )
        return self._respond(obj)

    def _decide(self, request: Request, to: str) -> Response:
        obj = self.get_object()
        ser = DecisionSerializer(data=request.data)
        if not ser.is_valid():
            raise ValidationError({"justification": [JUSTIFY]})
        with transaction.atomic():
            obj = RiskAcceptance.objects.select_for_update().get(pk=obj.pk)
            if obj.state != A.SUBMITTED:
                raise Conflict("Only a submitted acceptance can be decided.")
            now = timezone.now()
            obj.state, obj.justification = to, ser.validated_data["justification"]
            if to == A.ACCEPTED:
                obj.accepted_at = now
                # Spec §6.9: the risk assessments it covers are locked once accepted.
                RiskAssessment.objects.filter(risk_scenarios__risk_acceptances=obj).update(is_locked=True)
            else:
                obj.rejected_at = now
            obj.save()
            verb = "accepted" if to == A.ACCEPTED else "rejected"
            _notify(
                f"risk_acceptance.{verb}",
                [obj.requested_by],
                f"Risk acceptance {verb}: {obj.name}",
                obj.justification,
                self._link(obj),
                self._payload(obj),
            )
        return self._respond(obj)

    @extend_schema(
        request=DecisionSerializer, responses={200: RiskAcceptanceSerializer}, summary="Accept (the approver)"
    )
    @action(detail=True, methods=["post"])
    def accept(self, request: Request, pk: str | None = None) -> Response:
        return self._decide(request, A.ACCEPTED)

    @extend_schema(
        request=DecisionSerializer, responses={200: RiskAcceptanceSerializer}, summary="Reject (the approver)"
    )
    @action(detail=True, methods=["post"])
    def reject(self, request: Request, pk: str | None = None) -> Response:
        return self._decide(request, A.REJECTED)

    @extend_schema(
        request=None, responses={200: RiskAcceptanceSerializer}, summary="Revoke an accepted acceptance"
    )
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        with transaction.atomic():
            obj = RiskAcceptance.objects.select_for_update().get(pk=obj.pk)
            if obj.state != A.ACCEPTED:
                raise Conflict("Only an accepted acceptance can be revoked.")
            obj.state, obj.revoked_at = A.REVOKED, timezone.now()
            obj.save(update_fields=["state", "revoked_at", "updated_at"])
        return self._respond(obj)


# --- security exceptions ---------------------------------------------------------------------------

X = SecurityException.Status


class SecurityExceptionSerializer(_DomainNamed):
    name_taken = "A security exception with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    owners = ScopedRelatedField(model=User, many=True, required=False)
    approver = ScopedRelatedField(model=User, required=False, allow_null=True)
    requirement_assessments = ScopedRelatedField(model=RequirementAssessment, many=True, required=False)
    applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    risk_scenarios = ScopedRelatedField(model=RiskScenario, many=True, required=False)
    vulnerabilities = ScopedRelatedField(model=Vulnerability, many=True, required=False)
    next_statuses = serializers.SerializerMethodField()

    class Meta:
        model = SecurityException
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "owners",
            "approver",
            "severity",
            "status",
            "expiration_date",
            "approved_at",
            "requirement_assessments",
            "applied_controls",
            "assets",
            "risk_scenarios",
            "vulnerabilities",
            "next_statuses",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("approved_at", "created_at", "updated_at")

    def get_next_statuses(self, obj: SecurityException) -> list[str]:
        """Where a PATCH may move it; approving is the approver's own action (`POST /approve/`)."""
        return [st for st in SecurityException.FLOW.get(obj.status, ()) if st != X.APPROVED]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        instance: SecurityException | None = self.instance  # type: ignore[assignment]
        folder = attrs.get("folder") or getattr(instance, "folder", None)
        approver = attrs.get("approver", getattr(instance, "approver", None))
        if folder is not None:
            _approver_ok(approver, "approve_securityexception", folder)
        before = getattr(instance, "status", None)
        after = attrs.get("status", before or X.DRAFT)
        labels = dict(X.choices)
        if before is None and after not in (X.DRAFT, X.IN_REVIEW):
            raise ValidationError({"status": ["A new exception starts as a draft or in review."]})
        if before is not None and after != before:
            if after not in SecurityException.FLOW[before]:
                allowed = ", ".join(str(labels[s]) for s in SecurityException.FLOW[before]) or "none"
                raise ValidationError(
                    {"status": [f"From {labels[before]} the exception can move to: {allowed}."]}
                )
            if after == X.APPROVED:
                raise ValidationError({"status": [APPROVE_BY_ACTION]})
        if instance is not None and before == X.APPROVED and after == X.APPROVED:
            # Approved terms are the approver's: other edits send it back to review first.
            changed = {k for k in attrs if k not in {"status", "owners", "description"}}
            if changed:
                raise ValidationError(
                    {"status": ["Move the exception back to review before changing what was approved."]}
                )
        return attrs


class SecurityExceptionViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = SecurityException
    serializer_class = SecurityExceptionSerializer
    filterset_fields: ClassVar = ["folder", "status", "severity", "owners", "approver", "applied_controls"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "status", "severity", "expiration_date", "created_at"]
    ordering: ClassVar = ["ref_id"]
    permission_overrides: ClassVar = {"approve": "approve_securityexception"}

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "approver")
            .prefetch_related(
                "owners",
                "requirement_assessments",
                "applied_controls",
                "assets",
                "risk_scenarios",
                "vulnerabilities",
            )
        )

    def save_new(self, serializer: Any) -> None:
        obj = create_with_ref(SecurityException, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=obj.pk)

    def check_object_permissions(self, request: Request, obj: Any) -> None:
        super().check_object_permissions(request, obj)
        if self.action == "approve" and obj.approver_id != request.user.pk:
            raise PermissionDenied(ONLY_APPROVER)

    def object_permissions(self, obj: Any) -> dict[str, Any]:
        rights: dict[str, Any] = super().object_permissions(obj)
        user = self.request.user
        decides = obj.approver_id == user.pk and rbac.is_access_allowed(
            user, "approve_securityexception", rbac.get_iam_folder(obj)
        )
        rights["actions"] = ["approve"] if decides and obj.status == X.IN_REVIEW else []
        return rights

    @extend_schema(
        request=None, responses={200: SecurityExceptionSerializer}, summary="Approve (the named approver)"
    )
    @action(detail=True, methods=["post"])
    def approve(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        with transaction.atomic():
            obj = SecurityException.objects.select_for_update().get(pk=obj.pk)
            if obj.status != X.IN_REVIEW:
                raise Conflict("Only an exception in review can be approved.")
            if obj.expiration_date is None or obj.expiration_date <= clock.today():
                raise ValidationError(
                    {"expiration_date": ["An approved exception needs an expiry date in the future."]}
                )
            obj.status, obj.approved_at = X.APPROVED, timezone.now()
            obj.save(update_fields=["status", "approved_at", "updated_at"])
        fresh = self.get_queryset().get(pk=obj.pk)
        data = dict(self.get_serializer(fresh).data)
        data["permissions"] = self.object_permissions(fresh)
        return Response(data)


def expire_exceptions(today: datetime.date | None = None) -> int:
    """Daily: approved exceptions past their expiry date become `expired` (the worker runs it)."""
    today = today or clock.today()
    return SecurityException.objects.filter(status=X.APPROVED, expiration_date__lt=today).update(
        status=X.EXPIRED, updated_at=timezone.now()
    )


# --- incidents and their timeline ------------------------------------------------------------------


class IncidentSerializer(_DomainNamed):
    name_taken = "An incident with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    owners = ScopedRelatedField(model=User, many=True, required=False)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    threats = ScopedRelatedField(model=Threat, many=True, required=False)
    risk_scenarios = ScopedRelatedField(model=RiskScenario, many=True, required=False)
    qualifications = serializers.MultipleChoiceField(choices=Qualification.choices, required=False)

    class Meta:
        model = Incident
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "qualifications",
            "severity",
            "status",
            "detection",
            "reported_at",
            "owners",
            "assets",
            "threats",
            "risk_scenarios",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def to_representation(self, instance: Any) -> Any:
        data = super().to_representation(instance)
        order = [v for v, _ in Qualification.choices]
        data["qualifications"] = [q for q in order if q in set(data.get("qualifications") or [])]
        return data

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        if "qualifications" in attrs:
            order = [v for v, _ in Qualification.choices]
            attrs["qualifications"] = [q for q in order if q in set(attrs["qualifications"])]
        return attrs


class TimelineEntrySerializer(serializers.ModelSerializer):
    author = ScopedRelatedField(read_only=True)
    evidences = ScopedRelatedField(model=Evidence, many=True, required=False)

    class Meta:
        model = TimelineEntry
        fields = (
            "id",
            "entry",
            "entry_type",
            "observation",
            "timestamp",
            "author",
            "evidences",
            "created_at",
        )
        read_only_fields = ("author", "created_at")

    def validate_entry_type(self, value: str) -> str:
        if value in TimelineEntry.AUTOMATIC:
            raise ValidationError("Status and severity changes are recorded by the system.")
        return value

    def validate_timestamp(self, value: datetime.datetime) -> datetime.datetime:
        if value > timezone.now() + datetime.timedelta(minutes=5):
            raise ValidationError("An entry cannot be dated in the future.")
        return value


class IncidentViewSet(BaseModelViewSet):
    feature_flag = "incidents"
    model = Incident
    serializer_class = IncidentSerializer
    filterset_fields: ClassVar = ["folder", "status", "severity", "detection", "owners", "assets"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "status", "severity", "reported_at", "created_at"]
    ordering: ClassVar = ["-reported_at"]
    permission_overrides: ClassVar = {"timeline": "view_incident"}

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder")
            .prefetch_related("owners", "assets", "threats", "risk_scenarios")
        )

    def save_new(self, serializer: Any) -> None:
        user = request_user(self.request)
        with transaction.atomic():
            obj = create_with_ref(Incident, dict(serializer.validated_data))
            TimelineEntry.objects.create(
                incident=obj,
                entry="Incident recorded",
                entry_type=TimelineEntry.Type.DETECTION,
                timestamp=obj.reported_at,
                author=user,
            )
        serializer.instance = self.get_queryset().get(pk=obj.pk)

    def perform_update(self, serializer: Any) -> None:
        before: Incident = serializer.instance
        old_status, old_severity = before.status, before.severity
        super().perform_update(serializer)
        obj: Incident = serializer.instance
        user = request_user(self.request)
        status_labels, severity_labels = dict(Incident.Status.choices), dict(Incident.Severity.choices)
        if obj.status != old_status:
            TimelineEntry.objects.create(
                incident=obj,
                entry=f"Status: {status_labels[old_status]} → {status_labels[obj.status]}",
                entry_type=TimelineEntry.Type.STATUS_CHANGED,
                author=user,
            )
        if obj.severity != old_severity:
            TimelineEntry.objects.create(
                incident=obj,
                entry=f"Severity: {severity_labels[old_severity]} → {severity_labels[obj.severity]}",
                entry_type=TimelineEntry.Type.SEVERITY_CHANGED,
                author=user,
            )

    @extend_schema(
        methods=["GET"],
        responses={200: TimelineEntrySerializer(many=True)},
        summary="The incident's timeline, newest first",
    )
    @extend_schema(
        methods=["POST"],
        request=TimelineEntrySerializer,
        responses={201: TimelineEntrySerializer},
        summary="Add a detection, mitigation or observation entry (change_incident)",
    )
    @action(detail=True, methods=["get", "post"])
    def timeline(self, request: Request, pk: str | None = None) -> Response:
        incident = self.get_object()
        if request.method == "GET":
            rows = incident.timeline.select_related("author").prefetch_related("evidences")
            return Response(
                TimelineEntrySerializer(rows, many=True, context=self.get_serializer_context()).data
            )
        if not rbac.can_on_object(request.user, "change", incident):
            raise PermissionDenied()
        ser = TimelineEntrySerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        evidences = ser.validated_data.get("evidences") or []
        if any(e.folder_id != incident.folder_id for e in evidences):
            raise ValidationError({"evidences": [SAME_DOMAIN]})
        entry = ser.save(incident=incident, author=request_user(request))
        return Response(
            TimelineEntrySerializer(entry, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )


# --- findings assessments and findings -------------------------------------------------------------


class FindingsAssessmentSerializer(_DomainNamed):
    name_taken = "A findings assessment with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    findings_count = serializers.IntegerField(read_only=True, default=0)
    open_findings = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = FindingsAssessment
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "category",
            "status",
            "performed_by",
            "report_date",
            "owner",
            "findings_count",
            "open_findings",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")


class FindingsAssessmentViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = FindingsAssessment
    serializer_class = FindingsAssessmentSerializer
    filterset_fields: ClassVar = ["folder", "category", "status", "owner"]
    search_fields: ClassVar = ["name", "description", "performed_by"]
    ordering_fields: ClassVar = ["name", "status", "report_date", "created_at"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder")
            .prefetch_related("owner")
            .annotate(
                findings_count=Count("findings", distinct=True),
                open_findings=Count(
                    "findings", filter=Q(findings__status__in=Finding.OPEN_STATES), distinct=True
                ),
            )
        )

    def save_new(self, serializer: Any) -> None:
        obj = serializer.save()
        serializer.instance = self.get_queryset().get(pk=obj.pk)


class FindingSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    findings_assessment = ScopedRelatedField(model=FindingsAssessment)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    vulnerabilities = ScopedRelatedField(model=Vulnerability, many=True, required=False)
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Finding
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "findings_assessment",
            "severity",
            "status",
            "owner",
            "applied_controls",
            "vulnerabilities",
            "eta",
            "due_date",
            "overdue",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_overdue(self, obj: Finding) -> bool:
        return bool(obj.due_date and obj.status in Finding.OPEN_STATES and obj.due_date < clock.today())

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: Finding | None = self.instance  # type: ignore[assignment]
        parent = attrs.get("findings_assessment")
        if instance is not None and parent is not None and parent.pk != instance.findings_assessment_id:
            raise ValidationError({"findings_assessment": ["A finding stays with its assessment."]})
        folder = (parent or instance.findings_assessment).folder  # type: ignore[union-attr]
        for field in ("applied_controls", "vulnerabilities"):
            if attrs.get(field):
                _same_domain(attrs[field], folder, field)
        return attrs


class FindingFilter(django_filters.FilterSet):
    open = django_filters.BooleanFilter(method="filter_open")

    class Meta:
        model = Finding
        fields: ClassVar = ["folder", "findings_assessment", "severity", "status", "owner"]

    def filter_open(self, qs: Any, name: str, value: bool) -> Any:
        q = Q(status__in=Finding.OPEN_STATES)
        return qs.filter(q) if value else qs.exclude(q)


class FindingViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = Finding
    serializer_class = FindingSerializer
    filterset_class = FindingFilter
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "severity", "status", "due_date", "created_at"]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "findings_assessment")
            .prefetch_related("owner", "applied_controls", "vulnerabilities")
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["findings_assessment"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        data = dict(serializer.validated_data)
        data["folder"] = data["findings_assessment"].folder
        obj = create_with_ref(Finding, data)
        serializer.instance = self.get_queryset().get(pk=obj.pk)


def visible_acceptances(user: Any) -> Any:
    """The accepted (not revoked) acceptances the caller can see, newest first; for a prefetch."""
    return RiskAcceptance.objects.filter(
        state=A.ACCEPTED, pk__in=rbac.viewable_ids(user, RiskAcceptance)
    ).order_by("-accepted_at")


def acceptance_of(scenario: RiskScenario, user: Any) -> dict[str, Any] | None:
    """The scenario's accepted (not revoked) acceptance the caller can see, newest first.

    P2-4: a list prefetches them (RiskScenarioViewSet, to_attr "visible_acceptances"), so this
    costs no query per row there.
    """
    prefetched = getattr(scenario, "visible_acceptances", None)
    if prefetched is not None:
        acc = prefetched[0] if prefetched else None
    else:
        acc = visible_acceptances(user).filter(risk_scenarios=scenario).first()
    if acc is None:
        return None
    return {
        "id": str(acc.pk),
        "name": acc.name,
        "expiry_date": acc.expiry_date.isoformat() if acc.expiry_date else None,
        "expired": acc.is_expired(clock.today()),
    }
