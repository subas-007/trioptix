"""Library and referential API (Spec §9.2, FR-LIB-01…12)."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils.translation import get_language_from_request
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from iam import rbac
from iam.models import Folder
from library import services, sheets
from library import update as library_update
from library.models import (
    Framework,
    LoadedLibrary,
    ReferenceControl,
    RequirementMappingSet,
    RequirementNode,
    RiskMatrix,
    StoredLibrary,
    Threat,
)

LIBRARY_ONLY = "This kind of object comes only from a library."
TRANSLATABLE = ("name", "description", "annotation", "typical_evidence")


def _library_error(exc: services.LibraryError) -> ValidationError:
    return ValidationError({"errors": exc.errors})


# --- serializers --------------------------------------------------------------------------


class TranslatedSerializer(BaseModelSerializer):
    """FR-LIB-07: text fields in the request's language, falling back to the library's own."""

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data = super().to_representation(instance)
        request = self.context.get("request")
        translations = getattr(instance, "translations", None) or {}
        if request is None or not translations:
            return data
        lang = get_language_from_request(request)
        chosen = translations.get(lang) or translations.get(lang.split("-")[0]) or {}
        for field in TRANSLATABLE:
            if field in data and chosen.get(field):
                data[field] = chosen[field]
        return data


REFERENTIAL_FIELDS = (
    "id",
    "urn",
    "ref_id",
    "name",
    "description",
    "annotation",
    "provider",
    "folder",
    "library",
    "is_published",
    "created_at",
    "updated_at",
)
REFERENTIAL_READ_ONLY = ("urn", "provider", "library", "is_published", "created_at", "updated_at")


class LibraryMetaSerializer(TranslatedSerializer):
    class Meta:
        fields = (
            "id",
            "urn",
            "locale",
            "ref_id",
            "name",
            "description",
            "copyright",
            "version",
            "publication_date",
            "provider",
            "packager",
            "objects_meta",
            "dependencies",
            "created_at",
        )


class StoredLibrarySerializer(LibraryMetaSerializer):
    class Meta:
        model = StoredLibrary
        fields = (*LibraryMetaSerializer.Meta.fields, "is_loaded", "builtin", "hash_checksum")
        read_only_fields = fields


class LoadedLibrarySerializer(LibraryMetaSerializer):
    dependencies = ScopedRelatedField(read_only=True, many=True)

    class Meta:
        model = LoadedLibrary
        fields = LibraryMetaSerializer.Meta.fields
        read_only_fields = fields


class FrameworkSerializer(TranslatedSerializer):
    requirements_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Framework
        fields = (
            *REFERENTIAL_FIELDS,
            "min_score",
            "max_score",
            "scores_definition",
            "implementation_groups_definition",
            "requirements_count",
        )
        read_only_fields = fields


class RequirementNodeSerializer(TranslatedSerializer):
    framework = ScopedRelatedField(read_only=True)
    reference_controls = ScopedRelatedField(read_only=True, many=True)
    threats = ScopedRelatedField(read_only=True, many=True)

    class Meta:
        model = RequirementNode
        fields = (
            *REFERENTIAL_FIELDS,
            "framework",
            "parent_urn",
            "order_id",
            "assessable",
            "depth",
            "implementation_groups",
            "weight",
            "importance",
            "typical_evidence",
            "questions",
            "reference_controls",
            "threats",
        )
        read_only_fields = fields


class LocalReferentialSerializer(TranslatedSerializer):
    """Reference controls and threats: library ones are read-only, local ones live in a domain."""

    folder = ScopedRelatedField(model=Folder)

    def validate_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError("Create it in a domain.")
        return folder


class ReferenceControlSerializer(LocalReferentialSerializer):
    class Meta:
        model = ReferenceControl
        fields = (*REFERENTIAL_FIELDS, "category", "csf_function", "typical_evidence")
        read_only_fields = REFERENTIAL_READ_ONLY


class ThreatSerializer(LocalReferentialSerializer):
    class Meta:
        model = Threat
        fields = REFERENTIAL_FIELDS
        read_only_fields = REFERENTIAL_READ_ONLY


class RiskMatrixSerializer(TranslatedSerializer):
    class Meta:
        model = RiskMatrix
        fields = (*REFERENTIAL_FIELDS, "json_definition", "is_enabled")
        read_only_fields = fields


class RequirementMappingSetSerializer(TranslatedSerializer):
    source_framework = ScopedRelatedField(read_only=True)
    target_framework = ScopedRelatedField(read_only=True)
    rules_count = serializers.SerializerMethodField()

    class Meta:
        model = RequirementMappingSet
        fields = (*REFERENTIAL_FIELDS, "source_framework", "target_framework", "rules_count", "mapping_rules")
        read_only_fields = fields

    def get_rules_count(self, obj: RequirementMappingSet) -> int:
        return len(obj.mapping_rules or [])


# --- viewsets -----------------------------------------------------------------------------


class TemplateSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    title = serializers.CharField()
    edition = serializers.CharField()
    provider = serializers.CharField()
    requirements = serializers.IntegerField(help_text="Rows that are requirements (not headings).")
    note = serializers.CharField()


LIBRARY_ERRORS = inline_serializer("LibraryErrors", {"errors": serializers.ListField()})


class StoredLibraryViewSet(BaseModelViewSet):
    """Upload, inspect and import library files. Creating goes through upload/, not POST /."""

    model = StoredLibrary
    serializer_class = StoredLibrarySerializer
    http_method_names = ("get", "post", "delete", "head", "options")
    filterset_fields: ClassVar = ["is_loaded", "builtin", "provider"]
    search_fields: ClassVar = ["name", "ref_id", "urn", "provider"]
    ordering_fields: ClassVar = ["name", "version", "provider", "created_at"]
    ordering: ClassVar = ["name", "-version"]
    permission_overrides: ClassVar = {
        "import_library": "add_loadedlibrary",
        "update_preview": "change_loadedlibrary",
        "update_library": "change_loadedlibrary",
    }

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        raise MethodNotAllowed("POST", detail="Upload a library file to stored-libraries/upload/.")

    @extend_schema(
        request={
            "multipart/form-data": inline_serializer("LibraryUpload", {"file": serializers.FileField()})
        },
        responses={
            201: StoredLibrarySerializer,
            400: LIBRARY_ERRORS,
        },
        summary="Upload a library file: YAML, JSON or an Excel workbook made from a template (FR-LIB-01, 02)",
    )
    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def upload(self, request: Request) -> Response:
        if not rbac.is_access_allowed(request.user, "add_storedlibrary", Folder.get_root_folder_id()):
            raise PermissionDenied()
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"errors": ["Choose a library file to upload."]})
        if upload.size is not None and upload.size > services.MAX_UPLOAD_BYTES:
            raise ValidationError({"errors": ["The file is larger than 10 MB."]})
        raw = upload.read(services.MAX_UPLOAD_BYTES + 1)
        try:
            if sheets.is_workbook(raw):  # the import kit (§2.5): becomes an ordinary YAML library
                raw = sheets.workbook_to_yaml(raw)
            stored = services.store(raw)
        except services.LibraryError as exc:
            raise _library_error(exc) from exc
        return Response(self.get_serializer(stored).data, status=status.HTTP_201_CREATED)

    def _require_upload(self, request: Request) -> None:
        if not rbac.is_access_allowed(request.user, "add_storedlibrary", Folder.get_root_folder_id()):
            raise PermissionDenied()

    @extend_schema(
        responses={200: TemplateSerializer(many=True)},
        summary="Spreadsheet templates for frameworks that cannot be bundled (Spec §2.5)",
    )
    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def templates(self, request: Request) -> Response:
        self._require_upload(request)
        rows = [
            {
                "key": t.key,
                "title": t.title,
                "edition": t.edition,
                "provider": t.provider,
                "requirements": t.requirements,
                "note": t.note,
            }
            for t in sheets.TEMPLATES.values()
        ]
        return Response(TemplateSerializer(rows, many=True).data)

    @extend_schema(
        responses={(200, sheets.XLSX): OpenApiTypes.BINARY},
        summary="Download a structure-only template workbook",
    )
    @action(detail=False, methods=["get"], url_path=r"templates/(?P<key>[a-z0-9.-]+)", filter_backends=[])
    def template(self, request: Request, key: str) -> HttpResponse:
        self._require_upload(request)
        if key not in sheets.TEMPLATES:
            raise NotFound()
        response = HttpResponse(sheets.template_workbook(key), content_type=sheets.XLSX)
        response["Content-Disposition"] = f'attachment; filename="trioptix-template-{key}.xlsx"'
        return response

    @extend_schema(
        request=None,
        responses={201: LoadedLibrarySerializer},
        summary="Import (load) a stored library (FR-LIB-03)",
    )
    @action(detail=True, methods=["post"], url_path="import")
    def import_library(self, request: Request, pk: str | None = None) -> Response:
        stored = self.get_object()
        try:
            loaded = services.import_library(stored)
        except services.LibraryError as exc:
            raise _library_error(exc) from exc
        return Response(
            LoadedLibrarySerializer(loaded, context=self.get_serializer_context()).data, status=201
        )

    def _update_pair(self) -> tuple[LoadedLibrary, StoredLibrary]:
        stored = self.get_object()
        loaded = LoadedLibrary.objects.filter(urn=stored.urn).first()
        if loaded is None:
            raise ValidationError({"errors": ["This library is not loaded yet: import it instead."]})
        return loaded, stored

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT, 400: LIBRARY_ERRORS},
        summary="R2-5: what updating the loaded library to this stored version would do",
    )
    @action(detail=True, methods=["get"], url_path="update-preview")
    def update_preview(self, request: Request, pk: str | None = None) -> Response:
        try:
            return Response(library_update.plan(*self._update_pair()))
        except services.LibraryError as exc:
            raise _library_error(exc) from exc

    @extend_schema(
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: LIBRARY_ERRORS},
        summary="R2-5: update the loaded library to this stored version, keeping every audit result",
    )
    @action(detail=True, methods=["post"], url_path="update")
    def update_library(self, request: Request, pk: str | None = None) -> Response:
        try:
            return Response(library_update.apply(*self._update_pair()))
        except services.LibraryError as exc:
            raise _library_error(exc) from exc

    @extend_schema(
        responses={200: inline_serializer("LibraryContent", {"content": serializers.CharField()})},
        summary="The library file as stored",
    )
    @action(detail=True, methods=["get"])
    def content(self, request: Request, pk: str | None = None) -> Response:
        return Response({"content": self.get_object().content})

    def perform_destroy(self, instance: StoredLibrary) -> None:
        if instance.is_loaded:
            raise ValidationError({"errors": ["This library is loaded. Unload it first."]})
        instance.delete()


class LoadedLibraryViewSet(BaseModelViewSet):
    """DELETE unloads the library and everything it created, when nothing uses it (FR-LIB-05)."""

    model = LoadedLibrary
    serializer_class = LoadedLibrarySerializer
    http_method_names = ("get", "delete", "head", "options")
    search_fields: ClassVar = ["name", "ref_id", "urn", "provider"]
    ordering_fields: ClassVar = ["name", "version", "provider", "created_at"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().prefetch_related("dependencies")

    def perform_destroy(self, instance: LoadedLibrary) -> None:
        try:
            services.unload(instance)
        except services.LibraryError as exc:
            raise _library_error(exc) from exc


class LibraryOnlyViewSet(BaseModelViewSet):
    """Frameworks, requirement nodes and risk matrices come only from libraries, so every one of them is
    read-only: writes reach the LG-05 library rule and get 403 (FR-LIB-04), creation is refused."""

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        raise PermissionDenied(LIBRARY_ONLY)


TREE_FIELDS = (
    "id",
    "urn",
    "ref_id",
    "name",
    "description",
    "assessable",
    "depth",
    "implementation_groups",
    "importance",
)


def nest(nodes: Any, extra: Any = None) -> list[dict[str, Any]]:
    """Serialized requirement nodes (file order) → nested children lists, by parent_urn.

    `extra(node)` may return more keys for each item (the audit tree adds its assessment).
    """
    by_urn: dict[str, dict[str, Any]] = {}
    roots: list[dict[str, Any]] = []
    for node in nodes:
        item = {k: node[k] for k in TREE_FIELDS}
        if extra is not None:
            item.update(extra(node))
        item["children"] = []
        by_urn[node["urn"]] = item
        parent = by_urn.get(node["parent_urn"] or "")
        (parent["children"] if parent else roots).append(item)
    return roots


class FrameworkViewSet(LibraryOnlyViewSet):
    model = Framework
    serializer_class = FrameworkSerializer
    filterset_fields: ClassVar = ["library", "folder"]
    search_fields: ClassVar = ["name", "ref_id", "urn", "description"]
    ordering_fields: ClassVar = ["name", "ref_id", "created_at"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "library")
            .annotate(
                requirements_count=Count("requirement_nodes", filter=Q(requirement_nodes__assessable=True))
            )
        )

    @extend_schema(
        responses={
            200: inline_serializer(
                "FrameworkTree", {"id": serializers.UUIDField(), "children": serializers.ListField()}
            )
        },
        summary="The framework's requirement nodes as a nested tree, in file order (FR-LIB-09)",
    )
    @action(detail=True, methods=["get"])
    def tree(self, request: Request, pk: str | None = None) -> Response:
        framework = self.get_object()
        nodes = RequirementNode.objects.filter(framework=framework, is_published=True).order_by("order_id")
        data = RequirementNodeSerializer(nodes, many=True, context=self.get_serializer_context()).data
        return Response({"id": str(framework.pk), "str": str(framework), "children": nest(data)})


class RequirementNodeViewSet(LibraryOnlyViewSet):
    model = RequirementNode
    serializer_class = RequirementNodeSerializer
    filterset_fields: ClassVar = ["framework", "assessable", "importance"]
    search_fields: ClassVar = ["name", "ref_id", "urn", "description"]
    ordering_fields: ClassVar = ["order_id", "ref_id", "name"]
    ordering: ClassVar = ["framework", "order_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("framework", "folder", "library")
            .prefetch_related("reference_controls", "threats")
        )


class LocalReferentialViewSet(BaseModelViewSet):
    filterset_fields: ClassVar = ["folder", "library"]
    search_fields: ClassVar = ["name", "ref_id", "urn", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "created_at"]
    ordering: ClassVar = ["ref_id", "name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", "library")


class ReferenceControlViewSet(LocalReferentialViewSet):
    model = ReferenceControl
    serializer_class = ReferenceControlSerializer
    filterset_fields: ClassVar = ["folder", "library", "category", "csf_function"]


class ThreatViewSet(LocalReferentialViewSet):
    model = Threat
    serializer_class = ThreatSerializer


class RiskMatrixViewSet(LibraryOnlyViewSet):
    model = RiskMatrix
    serializer_class = RiskMatrixSerializer
    filterset_fields: ClassVar = ["library", "is_enabled"]
    search_fields: ClassVar = ["name", "ref_id", "urn"]
    ordering_fields: ClassVar = ["name", "ref_id"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", "library")


class RequirementMappingSetViewSet(LibraryOnlyViewSet):
    """R2-5: mapping sets between two frameworks, loaded from libraries; used to infer audit results."""

    model = RequirementMappingSet
    serializer_class = RequirementMappingSetSerializer
    filterset_fields: ClassVar = ["library", "source_framework", "target_framework"]
    search_fields: ClassVar = ["name", "ref_id", "urn"]
    ordering_fields: ClassVar = ["name", "ref_id"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .filter(is_published=True)
            .select_related("folder", "library", "source_framework", "target_framework")
        )
