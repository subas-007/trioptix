"""Applied controls API — Spec §6.6, §7.9, §9.2; FR-CTL-01…06."""

from __future__ import annotations

from typing import Any, ClassVar
from urllib.parse import urlparse

import django_filters
from django.db.models import Count, QuerySet
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core import clock, controls
from core.api import CREATE_DENIED, BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from core.models import AppliedControl, Evidence, FilteringLabel
from iam import rbac
from iam.models import Folder, Team, User
from library.models import ReferenceControl

NAME_TAKEN = "An applied control with this name already exists in this domain."
NAME_REQUIRED = "Give a name or choose a reference control."
LINK_SCHEME = "Use an http or https link."
COST_SHAPE = 'Give the cost as {"build": number, "run": number}, both 0 or more.'


def validate_link(value: str) -> str:
    """FR-CTL-04 / LG-16: only http and https links."""
    if value and urlparse(value).scheme.lower() not in {"http", "https"}:
        raise ValidationError(LINK_SCHEME)
    return value


class AppliedControlSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    reference_control = ScopedRelatedField(model=ReferenceControl, required=False, allow_null=True)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    owner_teams = ScopedRelatedField(model=Team, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)
    evidences = ScopedRelatedField(model=Evidence, many=True, required=False)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    progress_field = serializers.IntegerField(min_value=0, max_value=100, required=False)
    quadrant = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    requirements_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = AppliedControl
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "reference_control",
            "category",
            "csf_function",
            "status",
            "priority",
            "effort",
            "control_impact",
            "eta",
            "start_date",
            "expiry_date",
            "link",
            "cost",
            "progress_field",
            "owner",
            "owner_teams",
            "filtering_labels",
            "observation",
            "evidences",
            "quadrant",
            "is_overdue",
            "requirements_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_quadrant(self, obj: AppliedControl) -> str | None:
        return controls.quadrant(obj.effort, obj.control_impact)

    def get_is_overdue(self, obj: AppliedControl) -> bool:
        return controls.is_overdue(obj.eta, obj.status)

    def validate_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError("An applied control must belong to a domain.")
        return folder

    def validate_link(self, value: str) -> str:
        return validate_link(value)

    def validate_cost(self, value: Any) -> Any:
        if value is None:
            return value
        if not isinstance(value, dict) or set(value) - {"build", "run"}:
            raise ValidationError(COST_SHAPE)
        for key in ("build", "run"):
            amount = value.get(key, 0)
            if isinstance(amount, bool) or not isinstance(amount, int | float) or amount < 0:
                raise ValidationError(COST_SHAPE)
        return {"build": value.get("build", 0), "run": value.get("run", 0)}

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: AppliedControl | None = self.instance
        reference: ReferenceControl | None = attrs.get("reference_control")
        if instance is None and reference is not None:
            # FR-CTL-02: prefill from the reference control; what the caller typed wins.
            attrs["name"] = attrs.get("name") or reference.name[:200]
            attrs["category"] = attrs.get("category") or reference.category
            attrs["csf_function"] = attrs.get("csf_function") or reference.csf_function
        name = attrs.get("name", getattr(instance, "name", ""))
        if not (name or "").strip():
            raise ValidationError({"name": [NAME_REQUIRED]})
        folder = attrs.get("folder") or getattr(instance, "folder", None)
        if folder is not None and controls.name_taken(folder.pk, name, getattr(instance, "pk", None)):
            raise ValidationError({"name": [NAME_TAKEN]})
        return attrs


class AppliedControlFilter(django_filters.FilterSet):
    quadrant = django_filters.ChoiceFilter(
        choices=[(q, q) for q in controls.QUADRANTS], field_name="quadrant_db", label="Quadrant"
    )
    overdue = django_filters.BooleanFilter(method="filter_overdue", label="Overdue")
    upcoming = django_filters.BooleanFilter(method="filter_upcoming", label="Due in the next 30 days")

    class Meta:
        model = AppliedControl
        fields: ClassVar = [
            "folder",
            "status",
            "priority",
            "effort",
            "control_impact",
            "category",
            "csf_function",
            "reference_control",
            "owner",
            "filtering_labels",
        ]

    def filter_overdue(self, qs: QuerySet[Any], name: str, value: bool) -> QuerySet[Any]:
        q = controls.overdue_q()
        return qs.filter(q) if value else qs.exclude(q)

    def filter_upcoming(self, qs: QuerySet[Any], name: str, value: bool) -> QuerySet[Any]:
        q = controls.upcoming_q()
        return qs.filter(q) if value else qs.exclude(q)


class AppliedControlViewSet(BaseModelViewSet):
    model = AppliedControl
    serializer_class = AppliedControlSerializer
    filterset_class = AppliedControlFilter
    # The reference control too: "MFA" finds the control made from RC-MFA (UAT-UI-06).
    search_fields: ClassVar = [
        "name",
        "ref_id",
        "description",
        "reference_control__ref_id",
        "reference_control__name",
    ]
    ordering_fields: ClassVar = [
        "ref_id",
        "name",
        "status",
        "priority",
        "eta",
        "category",
        "requirements_count",
        "created_at",
    ]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "reference_control")
            .prefetch_related("owner", "owner_teams", "filtering_labels", "evidences")
            .annotate(
                quadrant_db=controls.quadrant_expression(),
                requirements_count=Count("requirement_assessments", distinct=True),
            )
        )

    @classmethod
    def queryset_for(cls, request: Request) -> Any:
        view = cls()
        view.request = request
        view.format_kwarg = None
        return view.get_queryset()

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        rights["duplicate"] = rbac.is_access_allowed(self.request.user, "add_appliedcontrol", obj.folder)
        return rights

    def save_new(self, serializer: Any) -> None:
        control = controls.create_control(dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=control.pk)

    @extend_schema(
        responses={
            200: inline_serializer(
                "AppliedControlTodo",
                {
                    "today": serializers.DateField(),
                    "overdue": AppliedControlSerializer(many=True),
                    "upcoming": AppliedControlSerializer(many=True),
                },
            )
        },
        summary="Overdue controls and controls due in the next 30 days",
    )
    @action(detail=False, methods=["get"])
    def todo(self, request: Request) -> Response:
        """FR-CTL-05: what needs attention, oldest ETA first. Same scope and filters as the list."""
        qs = self.filter_queryset(self.get_queryset()).order_by("eta", "ref_id")
        context = self.get_serializer_context()
        return Response(
            {
                "today": clock.today(),
                "overdue": AppliedControlSerializer(
                    qs.filter(controls.overdue_q()), many=True, context=context
                ).data,
                "upcoming": AppliedControlSerializer(
                    qs.filter(controls.upcoming_q()), many=True, context=context
                ).data,
            }
        )

    @extend_schema(request=None, responses={201: AppliedControlSerializer}, summary="Copy the control")
    @action(detail=True, methods=["post"])
    def duplicate(self, request: Request, pk: str | None = None) -> Response:
        source = self.get_object()
        if not rbac.is_access_allowed(request.user, "add_appliedcontrol", source.folder):
            raise PermissionDenied(CREATE_DENIED)
        copy = controls.duplicate(source)
        data = self.get_serializer(self.get_queryset().get(pk=copy.pk)).data
        return Response(data, status=status.HTTP_201_CREATED)


class GapControlSerializer(serializers.Serializer):
    """§7.10 body: `{name, owner[], eta?, priority?}` (description optional)."""

    name = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    owner = ScopedRelatedField(model=User, many=True, required=False)
    eta = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(
        choices=AppliedControl.Priority.choices, required=False, allow_null=True
    )


def create_gap_control(view: Any, request: Request, target: Any, link: Any, folder: Folder) -> Response:
    """Shared by requirement assessments and risk scenarios (FR-CMP-13, FR-RSK-06)."""
    if not rbac.is_access_allowed(request.user, "add_appliedcontrol", folder):
        raise PermissionDenied(CREATE_DENIED)
    body = GapControlSerializer(data=request.data, context=view.get_serializer_context())
    body.is_valid(raise_exception=True)
    if controls.name_taken(folder.pk, body.validated_data["name"]):
        raise ValidationError({"name": [NAME_TAKEN]})
    control = controls.create_from_gap(folder, link, dict(body.validated_data))
    fresh = AppliedControlViewSet.queryset_for(request).get(pk=control.pk)
    data = AppliedControlSerializer(fresh, context=view.get_serializer_context()).data
    return Response(data, status=status.HTTP_201_CREATED)
