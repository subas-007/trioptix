"""Form schemas API (release 2, request 2): everyone reads, administrators change."""

from __future__ import annotations

from typing import Any

from django.db import transaction
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import Conflict, request_payload
from customization.engine import MODULES, clean_definition
from customization.models import FormSchema
from iam import rbac
from iam.models import Folder


class FormSchemaPayloadSerializer(serializers.Serializer):
    module = serializers.CharField(read_only=True)
    definition = serializers.DictField()
    version = serializers.IntegerField()
    can_change = serializers.BooleanField(read_only=True)


SchemaPayload = FormSchemaPayloadSerializer
STALE = "Someone saved this form in the meantime. Reload it and make your change again."


def _row(module: str) -> FormSchema:
    if module not in MODULES:
        raise NotFound("No such form.")
    row = FormSchema.objects.filter(module=module).first()
    return row or FormSchema(
        module=module, folder=Folder.get_root_folder(), definition={"fields": []}, version=0
    )


def _out(row: FormSchema, user: Any) -> dict[str, Any]:
    return {
        "module": row.module,
        "definition": {"fields": row.fields},
        "version": row.version,
        "can_change": rbac.can_on_object(user, "change", row),
    }


class FormSchemaListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="form_schemas_list",
        responses={
            200: inline_serializer("FormSchemaList", {"results": FormSchemaPayloadSerializer(many=True)})
        },
    )
    def get(self, request: Request) -> Response:
        rows = {r.module: r for r in FormSchema.objects.all()}
        root = Folder.get_root_folder()
        probe = FormSchema(module="", folder=root)
        if not rbac.can_on_object(request.user, "view", probe):
            raise PermissionDenied()
        results = [_out(rows.get(m) or _row(m), request.user) for m in MODULES]
        return Response({"results": results})


class FormSchemaView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: SchemaPayload})
    def get(self, request: Request, module: str) -> Response:
        row = _row(module)
        if not rbac.can_on_object(request.user, "view", row):
            raise PermissionDenied()
        return Response(_out(row, request.user))

    @extend_schema(request=SchemaPayload, responses={200: SchemaPayload})
    def put(self, request: Request, module: str) -> Response:
        payload = request_payload(request)
        with transaction.atomic():
            existing = FormSchema.objects.select_for_update().filter(module=module).first()
            row = existing or _row(module)
            if not rbac.can_on_object(request.user, "change", row):
                raise PermissionDenied("Only administrators can customise forms.")
            version = payload.get("version")
            if not isinstance(version, int) or isinstance(version, bool):
                raise ValidationError({"version": ["Send the version you loaded."]})
            if version != row.version:
                raise Conflict(STALE)
            row.definition = clean_definition(module, payload.get("definition"), row.fields)
            row.version += 1
            row.save()
        return Response(_out(row, request.user))
