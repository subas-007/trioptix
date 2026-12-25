"""Generic API building blocks wired to the resolver (Spec §6.3, §9.1, LG-05, LG-06)."""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterator
from typing import Any, ClassVar, cast

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models, transaction
from django.db.models.deletion import Collector
from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from global_settings.models import FeatureFlags
from iam import rbac
from iam.models import Folder, User

UUID_REGEX = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
CREATE_DENIED = "You do not have permission to create this object in this folder."
NOT_ACCESSIBLE = "Object not found or not accessible."
BUILTIN_DELETE_DENIED = "Builtin objects cannot be deleted."
LIBRARY_READ_ONLY = "Objects loaded from a library are read-only. Unload the library to remove them."
# Spreadsheet tools read cells starting with these as formulas (OWASP CSV injection).
#: Rows read and serialised together by a CSV export.
EXPORT_CHUNK = 500
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

VERB_BY_METHOD = {
    "GET": "view",
    "HEAD": "view",
    "OPTIONS": "view",
    "POST": "add",
    "PUT": "change",
    "PATCH": "change",
    "DELETE": "delete",
}


class Conflict(APIException):
    """409 for invalid state transitions (Spec §9.1)."""

    status_code = 409
    default_detail = "This change is not allowed in the current state."
    default_code = "conflict"


# --- serializers -------------------------------------------------------------------


class ScopedRelatedField(serializers.PrimaryKeyRelatedField):
    """Reads as {id, str}; writes accept a UUID that must be viewable (LG-06 link gate)."""

    default_error_messages = {
        "does_not_exist": NOT_ACCESSIBLE,
        "incorrect_type": NOT_ACCESSIBLE,
    }

    def __init__(self, model: type[models.Model] | None = None, **kwargs: Any) -> None:
        self._model = model
        if not kwargs.get("read_only"):
            kwargs.setdefault("queryset", model.objects.all() if model else None)  # type: ignore[attr-defined]
        super().__init__(**kwargs)

    def use_pk_only_optimization(self) -> bool:
        return False

    def get_queryset(self) -> Any:
        qs = super().get_queryset()
        if qs is None:
            raise RuntimeError("ScopedRelatedField needs a queryset on write")
        request = self.context.get("request")
        if request is None:
            return qs.none()
        return qs.filter(pk__in=rbac.viewable_ids(request.user, qs.model))

    def to_representation(self, value: Any) -> dict[str, str]:
        return {"id": str(value.pk), "str": str(value)}

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            data = data.get("id")
        return super().to_internal_value(data)


class BaseModelSerializer(serializers.ModelSerializer):
    """Also applies the module's form definition (release 2): `custom_fields` and built-in rules."""

    serializer_related_field = ScopedRelatedField

    def _form_module(self) -> str | None:
        from customization.engine import module_for_model

        model: Any = self.Meta.model
        return module_for_model(f"{model._meta.app_label}.{model.__name__}")

    def get_field_names(self, declared_fields: Any, info: Any) -> Any:
        names = super().get_field_names(declared_fields, info)
        if self._form_module() and "custom_fields" not in names:
            return [*names, "custom_fields"]
        return names

    def to_internal_value(self, data: Any) -> Any:
        attrs = super().to_internal_value(data)
        module = self._form_module()
        if module:
            from customization.engine import validate_record

            attrs = validate_record(self, module, attrs, data)
        return attrs

    def to_representation(self, instance: Any) -> Any:
        data = super().to_representation(instance)
        module = self._form_module()
        if module and "custom_fields" in data:
            from customization.engine import represent

            data["custom_fields"] = represent(module, data["custom_fields"], self.context.get("request"))
        return data

    def build_relational_field(self, field_name: str, relation_info: Any) -> Any:
        field_class, kwargs = super().build_relational_field(field_name, relation_info)
        if field_class is ScopedRelatedField:
            kwargs["model"] = relation_info.related_model
            kwargs.pop("queryset", None)
            if kwargs.get("read_only"):
                kwargs.pop("model", None)
        return field_class, kwargs


# --- permissions ---------------------------------------------------------------------


def from_library(obj: models.Model) -> bool:
    """FR-LIB-04 / LG-05 H: a referential object a library created (local ones have library=None)."""
    return getattr(obj, "library_id", None) is not None


class FeatureFlagRequired(BasePermission):
    """FR-PLT-04: a module switched off in Settings → Feature flags answers 403 on every request.

    A viewset names its module with `feature_flag` (compliance, risk, assets, vulnerabilities,
    evidence). Shared objects (applied controls, the library catalog, IAM) have none.
    """

    message = "This module is disabled."

    def has_permission(self, request: Request, view: Any) -> bool:
        flag = getattr(view, "feature_flag", None)
        return flag is None or bool(FeatureFlags.load().merged().get(flag, False))


class RBACPermissions(BasePermission):
    """Verb → permission on the object's IAM folder (LG-05). Create is checked in perform_create."""

    def has_permission(self, request: Request, view: Any) -> bool:
        return bool(request.user and request.user.is_authenticated and request.user.is_active)

    def has_object_permission(self, request: Request, view: Any, obj: models.Model) -> bool:
        override = getattr(view, "permission_overrides", {}).get(getattr(view, "action", ""), None)
        if override:
            return rbac.is_access_allowed(request.user, override, rbac.get_iam_folder(obj))
        verb = VERB_BY_METHOD.get(request.method or "GET", "view")
        if verb == "delete" and getattr(obj, "builtin", False):
            self.message = BUILTIN_DELETE_DENIED
            return False
        if not rbac.can_on_object(request.user, verb, obj):
            return False
        if verb in {"change", "delete"} and from_library(obj):
            self.message = LIBRARY_READ_ONLY
            return False
        return True


# --- viewsets ---------------------------------------------------------------------


class BaseModelViewSet(viewsets.ModelViewSet):
    """Querysets are always resolver-scoped: lists never leak, out-of-scope detail is 404."""

    model: ClassVar[type[models.Model]]
    permission_classes = [FeatureFlagRequired, RBACPermissions]
    #: The module this viewset belongs to (FR-PLT-04): while its flag is off, every request is 403.
    feature_flag: ClassVar[str | None] = None
    lookup_value_regex = UUID_REGEX
    permission_overrides: ClassVar[dict[str, str]] = {}
    ordering: ClassVar[list[str]] = []

    #: R3-5: a fixed set of ids in place of the caller's scope (a metric's snapshot over its domain).
    scope_ids: Any = None

    def get_queryset(self) -> Any:
        ids = (
            self.scope_ids if self.scope_ids is not None else rbac.viewable_ids(self.request.user, self.model)
        )
        qs = self.model.objects.filter(pk__in=ids)  # type: ignore[attr-defined]
        return qs.order_by(*self.ordering) if self.ordering else qs

    # Detail responses carry the caller's rights so the UI can hide actions (§9.1).
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        data = dict(self.get_serializer(instance).data)
        data["permissions"] = self.object_permissions(instance)
        return Response(data)

    def object_permissions(self, obj: models.Model) -> dict[str, bool]:
        user = self.request.user
        return {
            "change": rbac.can_on_object(user, "change", obj) and not from_library(obj),
            "delete": rbac.can_on_object(user, "delete", obj)
            and not getattr(obj, "builtin", False)
            and not from_library(obj),
        }

    # --- write gates (LG-06) ---
    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder = validated_data.get("folder")
        if folder is None:
            raise PermissionDenied(CREATE_DENIED)
        return folder  # type: ignore[no-any-return]

    def check_create(self, validated_data: dict[str, Any]) -> Folder:
        folder = self.get_target_folder(validated_data)
        if not rbac.is_access_allowed(self.request.user, f"add_{self.model._meta.model_name}", folder):
            raise PermissionDenied(CREATE_DENIED)
        return folder

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # LG-05: a caller who may not create this kind of object anywhere gets 403 before validation,
        # so link-gate 400s never reveal anything to them.
        if not self.may_create_somewhere():
            raise PermissionDenied(CREATE_DENIED)
        self.check_payload_folder(request)
        return super().create(request, *args, **kwargs)

    def check_payload_folder(self, request: Request) -> None:
        """LG-06 create-in-folder, before the link gates (UAT dry run D-04).

        Where the folder comes straight from the payload, a folder the caller may not create in is
        403 with the fixed message. A folder they cannot see, or that does not exist, gets the
        same 403, so the answer never tells whether it exists. Viewsets that derive the folder from
        a parent (`get_target_folder` overridden) keep the check in `perform_create`.
        """
        if type(self).get_target_folder is not BaseModelViewSet.get_target_folder:
            return
        raw = request.data.get("folder") if hasattr(request.data, "get") else None
        if isinstance(raw, dict):
            raw = raw.get("id")
        if not raw:
            return  # missing folder: validation answers with its own field error
        try:
            folder = Folder.objects.filter(pk=raw).first()
        except ValueError, DjangoValidationError:  # not a UUID
            folder = None
        if folder is None or not rbac.is_access_allowed(
            self.request.user, f"add_{self.model._meta.model_name}", folder
        ):
            raise PermissionDenied(CREATE_DENIED)

    def may_create_somewhere(self) -> bool:
        return rbac.holds_permission_anywhere(self.request.user, f"add_{self.model._meta.model_name}")

    def perform_create(self, serializer: Any) -> None:
        with transaction.atomic():
            self.check_create(serializer.validated_data)
            self.save_new(serializer)

    def save_new(self, serializer: Any) -> None:
        serializer.save()

    def perform_update(self, serializer: Any) -> None:
        instance = serializer.instance
        new_folder = serializer.validated_data.get("folder")
        if new_folder is not None and new_folder.pk != getattr(instance, "folder_id", None):
            name = self.model._meta.model_name
            if not (
                rbac.is_access_allowed(self.request.user, f"change_{name}", instance.folder)
                and rbac.is_access_allowed(self.request.user, f"add_{name}", new_folder)
            ):
                raise PermissionDenied("You do not have permission to move this object to that folder.")
        serializer.save()

    @extend_schema(
        responses={(200, "text/csv"): OpenApiResponse(OpenApiTypes.STR, description="CSV with a header row")},
        summary="Export the filtered list as CSV",
    )
    @action(detail=False, methods=["get"], url_path="export/csv")
    def export_csv(self, request: Request) -> StreamingHttpResponse:
        """FR-RPT-03: the list as CSV, scoped and filtered exactly like the list itself, unpaginated."""
        queryset = self.filter_queryset(self.get_queryset())
        serializer_class = self.get_serializer_class()
        context = self.get_serializer_context()
        fields = cast(serializers.Serializer, serializer_class(context=context)).fields
        header = [name for name, field in fields.items() if not field.write_only]

        def rows() -> Iterator[dict[str, Any]]:
            # One list serializer per chunk, as a list page does: building a serializer per row
            # copies every field each time, and loses the caches a serializer keeps across rows.
            chunk: list[Any] = []
            for obj in queryset.iterator(chunk_size=EXPORT_CHUNK):
                chunk.append(obj)
                if len(chunk) == EXPORT_CHUNK:
                    yield from serializer_class(chunk, many=True, context=context).data
                    chunk = []
            if chunk:
                yield from serializer_class(chunk, many=True, context=context).data

        name = f"{self.model._meta.model_name}s-{timezone.localdate().isoformat()}.csv"
        response = StreamingHttpResponse(csv_rows(header, rows()), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response

    @action(detail=True, methods=["get"], url_path="cascade-info")
    def cascade_info(self, request: Request, pk: str | None = None) -> Response:
        """FR-IAM-03: what a delete would remove, by model."""
        obj = self.get_object()
        if not rbac.can_on_object(request.user, "delete", obj):
            raise PermissionDenied()
        collector = Collector(using="default")
        collector.collect([obj])
        counts: Counter[str] = Counter()
        for model, instances in collector.data.items():
            if model._meta.app_label in {"iam", "core", "global_settings", "library"}:
                counts[str(model._meta.verbose_name_plural)] += len(instances)
        return Response({"str": str(obj), "objects": dict(sorted(counts.items()))}, status=status.HTTP_200_OK)


# --- CSV export (FR-RPT-03) -------------------------------------------------------------


class _Echo:
    """A file-like sink so csv.writer returns each row instead of buffering the whole file."""

    def write(self, value: str) -> str:
        return value


def csv_cell(value: Any) -> str:
    """One serialized value as text: refs as their label, lists joined, formulas neutralised."""
    if value is None:
        text = ""
    elif isinstance(value, dict):
        text = str(value.get("str", value.get("id", "")))
    elif isinstance(value, list):
        text = "; ".join(csv_cell(item) for item in value)
    elif isinstance(value, bool):
        text = "true" if value else "false"
    else:
        text = str(value)
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text


def csv_rows(header: list[str], rows: Iterator[dict[str, Any]]) -> Iterator[str]:
    writer = csv.writer(_Echo())
    yield "\ufeff" + writer.writerow(header)  # BOM: spreadsheet tools then read UTF-8 correctly
    for row in rows:
        yield writer.writerow([csv_cell(row.get(name)) for name in header])


def request_user(request: Request) -> User:
    """The authenticated user. Views using this sit behind IsAuthenticated/RBACPermissions."""
    return cast(User, request.user)


def request_payload(request: Request) -> dict[str, Any]:
    data = request.data
    if not isinstance(data, dict):
        raise ValidationError({"non_field_errors": ["Expected a JSON object."]})
    return data


def choices_payload(model: type[models.Model], field_name: str) -> list[dict[str, Any]]:
    field = model._meta.get_field(field_name)
    return [{"value": value, "label": str(label)} for value, label in field.choices or []]  # type: ignore[union-attr]
