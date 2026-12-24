"""R3-6: the library builder's API (`/api/library-drafts/`). Administrators only, like uploads."""

from __future__ import annotations

from typing import Any, ClassVar, cast

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_field,
    extend_schema_serializer,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import BaseModelViewSet, ScopedRelatedField
from iam import rbac
from iam.models import Folder, User
from library import drafts, services
from library.models import LibraryDraft, LoadedLibrary, StoredLibrary

MAX_CONTENT_BYTES = services.MAX_UPLOAD_BYTES


class PublishedSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    version = serializers.IntegerField()
    created_at = serializers.DateTimeField()


@extend_schema_serializer(component_name="LibraryDraft")
class LibraryDraftSerializer(serializers.ModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    based_on = ScopedRelatedField(read_only=True)
    created_by = ScopedRelatedField(read_only=True)
    errors = serializers.SerializerMethodField(method_name="errors_of")  # type: ignore[assignment]
    next_version = serializers.SerializerMethodField(method_name="version_of")
    published = serializers.SerializerMethodField(method_name="published_of")

    class Meta:
        model = LibraryDraft
        fields = (
            "id",
            "name",
            "content",
            "folder",
            "based_on",
            "errors",
            "next_version",
            "published",
            "created_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("folder", "based_on", "created_by", "created_at", "updated_at")

    def errors_of(self, draft: LibraryDraft) -> list[str]:
        return drafts.errors_of(draft.content)

    def version_of(self, draft: LibraryDraft) -> int | None:
        urn = (draft.content or {}).get("urn")
        return drafts.next_version(urn) if isinstance(urn, str) else None

    @extend_schema_field(PublishedSerializer(many=True))
    def published_of(self, draft: LibraryDraft) -> list[dict[str, Any]]:
        return [
            {"id": str(s.pk), "version": s.version, "created_at": s.created_at.isoformat()}
            for s in draft.published.order_by("version")
        ]

    def validate_content(self, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValidationError("The draft is one library object.")
        if len(drafts.to_yaml(value)) > MAX_CONTENT_BYTES:
            raise ValidationError("The library is larger than 10 MB.")
        return value


class DraftCreateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=255)
    provider = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    #: Copy a stored library: its next version, unless `as_new` gives the copy a URN of its own.
    library = serializers.PrimaryKeyRelatedField(queryset=StoredLibrary.objects.all(), required=False)
    as_new = serializers.BooleanField(required=False, default=False)


class LibraryDraftViewSet(BaseModelViewSet):
    model = LibraryDraft
    serializer_class = LibraryDraftSerializer
    search_fields: ClassVar = ["name"]
    ordering_fields: ClassVar = ["name", "updated_at"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("based_on", "created_by").prefetch_related("published")

    @extend_schema(request=DraftCreateSerializer, responses={201: LibraryDraftSerializer})
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """A new draft: blank, or a copy of a stored library."""
        root = Folder.get_root_folder()
        if not rbac.is_access_allowed(request.user, "add_librarydraft", root):
            raise PermissionDenied()
        ser = DraftCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        values = ser.validated_data
        source: StoredLibrary | None = values.get("library")
        if source is None:
            content = drafts.blank(values["name"], values["provider"])
        else:
            content = drafts.from_stored(source)
            if values["as_new"]:
                content = drafts.as_new(content, values["name"], values["provider"])
        draft = LibraryDraft.objects.create(
            folder=root,
            name=values["name"],
            content=content,
            based_on=None if values["as_new"] else source,
            created_by=cast(User, request.user),
        )
        return Response(self.get_serializer(draft).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=None,
        responses={
            201: inline_serializer(
                "LibraryPublished",
                {
                    "stored_library": serializers.UUIDField(),
                    "version": serializers.IntegerField(),
                    "loaded": serializers.BooleanField(),
                },
            ),
            400: OpenApiTypes.OBJECT,
        },
        summary="Store the draft as the next version of its library, after the upload's checks",
    )
    @action(detail=True, methods=["post"])
    def publish(self, request: Request, pk: str | None = None) -> Response:
        draft = self.get_object()
        # Publishing is an upload: it needs the right to store libraries (administrators).
        if not rbac.is_access_allowed(request.user, "add_storedlibrary", Folder.get_root_folder_id()):
            raise PermissionDenied()
        try:
            stored = drafts.publish(draft.content)
        except services.LibraryError as exc:
            raise ValidationError({"errors": exc.errors}) from exc
        draft.published.add(stored)
        loaded = LoadedLibrary.objects.filter(urn=stored.urn).exists()
        return Response(
            {"stored_library": str(stored.pk), "version": stored.version, "loaded": loaded},
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        responses={(200, "application/yaml"): OpenApiTypes.STR},
        summary="The draft as a library file (YAML), as it would be published",
    )
    @action(detail=True, methods=["get"], url_path="export/yaml")
    def export_yaml(self, request: Request, pk: str | None = None) -> HttpResponse:
        draft = self.get_object()
        response = HttpResponse(drafts.to_yaml(draft.content), content_type="application/yaml; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{drafts.slug(draft.name)}.yaml"'
        return response
