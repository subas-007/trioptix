"""Evidences and evidence revisions API — Spec §6.6, §9.2; FR-EVD-01…05, LG-16, LG-17."""

from __future__ import annotations

import datetime
from typing import Any, ClassVar

import django_filters
from django.db.models import Count, Q, QuerySet
from django.http import FileResponse, Http404, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import renderers, serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request

from core import clock, evidence, files
from core.api import CREATE_DENIED, BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from core.control_views import validate_link
from core.models import Evidence, EvidenceRevision, FilteringLabel
from iam import rbac
from iam.models import Folder, User

NAME_TAKEN = "An evidence with this name already exists in this domain."
FILE_OR_LINK = "Give a file, a link, or both."


def may_add_revision(user: Any, target: Evidence) -> bool:
    """add_evidencerevision on the evidence's folder, or an assignee working on an item it backs."""
    return rbac.is_access_allowed(user, "add_evidencerevision", target.folder) or (
        rbac.assignee_editable(user, Evidence).filter(pk=target.pk).exists()
    )


class EvidenceSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)
    effective_status = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()
    revisions_count = serializers.IntegerField(read_only=True, default=0)
    last_revision = serializers.SerializerMethodField()

    class Meta:
        model = Evidence
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "status",
            "effective_status",
            "is_expired",
            "expiry_date",
            "owner",
            "filtering_labels",
            "revisions_count",
            "last_revision",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_effective_status(self, obj: Evidence) -> str:
        return evidence.effective_status(obj.status, obj.expiry_date)

    def get_is_expired(self, obj: Evidence) -> bool:
        return evidence.effective_status(obj.status, obj.expiry_date) == Evidence.Status.EXPIRED

    def get_last_revision(self, obj: Evidence) -> dict[str, Any] | None:
        latest = max(obj.revisions.all(), key=lambda r: r.version, default=None)
        if latest is None:
            return None
        return {
            "id": str(latest.pk),
            "version": latest.version,
            "filename": latest.filename,
            "link": latest.link,
            "has_attachment": bool(latest.attachment),
        }

    def validate_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError("An evidence must belong to a domain.")
        return folder

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: Evidence | None = self.instance
        name = attrs.get("name", getattr(instance, "name", ""))
        folder = attrs.get("folder") or getattr(instance, "folder", None)
        if folder is not None and evidence.name_taken(folder.pk, name, getattr(instance, "pk", None)):
            raise ValidationError({"name": [NAME_TAKEN]})
        return attrs


class EvidenceFilter(django_filters.FilterSet):
    expired = django_filters.BooleanFilter(method="filter_expired", label="Expired")
    expiring = django_filters.BooleanFilter(method="filter_expiring", label="Expiring in the next 30 days")

    class Meta:
        model = Evidence
        fields: ClassVar = [
            "folder",
            "status",
            "owner",
            "filtering_labels",
            "applied_controls",
            "requirement_assessments",
        ]

    def filter_expired(self, qs: QuerySet[Any], name: str, value: bool) -> QuerySet[Any]:
        q = Q(expiry_date__lt=clock.today())
        return qs.filter(q) if value else qs.exclude(q)

    def filter_expiring(self, qs: QuerySet[Any], name: str, value: bool) -> QuerySet[Any]:
        today = clock.today()
        q = Q(expiry_date__gte=today, expiry_date__lte=today + datetime.timedelta(days=30))
        return qs.filter(q) if value else qs.exclude(q)


class PassthroughRenderer(renderers.BaseRenderer):
    """Lets any Accept header reach a view that streams a file (no JSON rendering)."""

    media_type = "*/*"
    format = "file"

    def render(self, data: Any, accepted_media_type: Any = None, renderer_context: Any = None) -> Any:
        return data


class EvidenceViewSet(BaseModelViewSet):
    feature_flag = "evidence"
    model = Evidence
    serializer_class = EvidenceSerializer
    filterset_class = EvidenceFilter
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "status", "expiry_date", "created_at"]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder")
            .prefetch_related("owner", "filtering_labels", "revisions")
            .annotate(revisions_count=Count("revisions", distinct=True))
        )

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        rights["add_revision"] = may_add_revision(self.request.user, obj)
        return rights

    @classmethod
    def queryset_for(cls, request: Request) -> Any:
        view = cls()
        view.request = request
        view.format_kwarg = None
        return view.get_queryset()

    def save_new(self, serializer: Any) -> None:
        created = evidence.create_evidence(dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=created.pk)

    @extend_schema(
        responses={(200, "application/zip"): OpenApiResponse(OpenApiTypes.BINARY)},
        summary="R2-6: the list's evidences (same filters) as a zip: each one's latest file, and a manifest",
    )
    @action(detail=False, methods=["get"], url_path="export/zip", renderer_classes=[PassthroughRenderer])
    def export_zip(self, request: Request) -> FileResponse:
        from core.evidence_zip import build_zip

        items = list(self.filter_queryset(self.get_queryset()))
        try:
            handle = build_zip(items)
        except evidence.ZipTooLarge as exc:
            return JsonResponse({"detail": str(exc)}, status=400)  # type: ignore[return-value]
        name = f"evidence-{clock.today().isoformat()}.zip"
        return FileResponse(handle, as_attachment=True, filename=name, content_type="application/zip")


# --- revisions --------------------------------------------------------------------------------


class RevisionSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    evidence = ScopedRelatedField(model=Evidence)
    attachment = serializers.FileField(write_only=True, required=False, allow_empty_file=True)
    has_attachment = serializers.SerializerMethodField()

    class Meta:
        model = EvidenceRevision
        fields = (
            "id",
            "evidence",
            "folder",
            "version",
            "attachment",
            "has_attachment",
            "filename",
            "link",
            "observation",
            "hash",
            "size",
            "content_type",
            "submitted_by",
            "created_at",
        )
        read_only_fields = (
            "version",
            "filename",
            "hash",
            "size",
            "content_type",
            "submitted_by",
            "created_at",
        )

    def get_has_attachment(self, obj: EvidenceRevision) -> bool:
        return bool(obj.attachment)

    def validate_link(self, value: str) -> str:
        return validate_link(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        return validate_file_or_link(attrs)


def validate_file_or_link(attrs: dict[str, Any]) -> dict[str, Any]:
    """LG-16 REVISION_OK: a file or a link (or both); a file passes FILE_OK."""
    upload = attrs.get("attachment")
    if upload is None and not attrs.get("link"):
        raise ValidationError({"non_field_errors": [FILE_OR_LINK]})
    if upload is not None:
        attrs["checked"] = files.check_upload(upload)
    return attrs


class EvidenceRevisionViewSet(BaseModelViewSet):
    """Revisions are immutable (FR-EVD-02): create, read and delete only."""

    feature_flag = "evidence"

    model = EvidenceRevision
    serializer_class = RevisionSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ("get", "post", "delete", "head", "options")
    filterset_fields: ClassVar = ["evidence"]
    ordering_fields: ClassVar = ["version", "created_at"]
    ordering: ClassVar = ["evidence", "-version"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", "evidence")

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        return {"change": False, "delete": rights["delete"]}

    def may_create_somewhere(self) -> bool:
        # Assignees may add revisions to the evidences of their assigned items (§6.2, ADR-0004).
        return super().may_create_somewhere() or rbac.assignee_editable(self.request.user, Evidence).exists()

    def check_create(self, validated_data: dict[str, Any]) -> Folder:
        target: Evidence = validated_data["evidence"]
        if may_add_revision(self.request.user, target):
            return target.folder
        raise PermissionDenied(CREATE_DENIED)

    def save_new(self, serializer: Any) -> None:
        data = serializer.validated_data
        serializer.instance = evidence.add_revision(
            data["evidence"],
            upload=data.get("attachment"),
            checked=data.get("checked"),
            link=data.get("link", ""),
            observation=data.get("observation", ""),
        )

    @extend_schema(
        parameters=[OpenApiParameter("inline", OpenApiTypes.BOOL, description="Images only: show in place")],
        responses={(200, "application/octet-stream"): OpenApiResponse(OpenApiTypes.BINARY)},
        summary="Download the revision's file (private; headers per LG-17)",
    )
    @action(detail=True, methods=["get"], renderer_classes=[PassthroughRenderer])
    def attachment(self, request: Request, pk: str | None = None) -> FileResponse:
        revision = self.get_object()  # LG-17: not viewable → 404
        if not revision.attachment:
            raise Http404()
        inline = request.query_params.get("inline") in {"1", "true"}
        response = FileResponse(
            revision.attachment.open("rb"), content_type=revision.content_type or "application/octet-stream"
        )
        for name, value in files.download_headers(revision.filename, revision.content_type, inline).items():
            response[name] = value
        return response


class UploadEvidenceSerializer(serializers.Serializer):
    """`upload-evidence` body: the new evidence's name, and its first revision's file and/or link."""

    name = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    attachment = serializers.FileField(required=False, allow_empty_file=True)
    link = serializers.URLField(required=False, allow_blank=True, max_length=2048, default="")
    observation = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_link(self, value: str) -> str:
        return validate_link(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        return validate_file_or_link(attrs)
