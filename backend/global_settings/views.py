"""Global settings and feature flags singletons (Spec §6.8, FR-PLT-04)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import request_payload
from core.assets import DISPLAY_SCALES
from global_settings.models import FeatureFlags, GlobalSettings
from iam import rbac

SettingsPayload = inline_serializer("SettingsPayload", {"value": serializers.DictField()})


class _SingletonView(APIView):
    permission_classes = (IsAuthenticated,)
    model: Any = None

    def _check(self, request: Request, verb: str) -> Any:
        obj = self.model.load()
        if not rbac.can_on_object(request.user, verb, obj):
            raise PermissionDenied()
        return obj

    def get(self, request: Request) -> Response:
        obj = self._check(request, "view")
        return Response({"value": obj.merged()})

    def patch(self, request: Request) -> Response:
        obj = self._check(request, "change")
        value = request_payload(request).get("value")
        if not isinstance(value, dict):
            raise ValidationError({"value": ["Expected an object."]})
        unknown = set(value) - set(self.model.DEFAULTS)
        if unknown:
            raise ValidationError({"value": [f"Unknown keys: {', '.join(sorted(unknown))}"]})
        self.validate_value(value)
        obj.value = {**obj.merged(), **value}
        obj.save()
        return Response({"value": obj.merged()})

    def validate_value(self, value: dict[str, Any]) -> None:
        return None


@extend_schema(request=SettingsPayload, responses={200: SettingsPayload})
class GlobalSettingsView(_SingletonView):
    model = GlobalSettings

    def validate_value(self, value: dict[str, Any]) -> None:
        if "default_language" in value and value["default_language"] not in {"en", "fr"}:
            raise ValidationError({"value": ["default_language must be en or fr."]})
        if "currency" in value and (not isinstance(value["currency"], str) or len(value["currency"]) > 5):
            raise ValidationError({"value": ["currency must be a short string."]})
        if "security_objective_scale" in value and value["security_objective_scale"] not in DISPLAY_SCALES:
            raise ValidationError(
                {"value": [f"security_objective_scale must be one of: {', '.join(DISPLAY_SCALES)}."]}
            )


@extend_schema(request=SettingsPayload, responses={200: SettingsPayload})
class FeatureFlagsView(_SingletonView):
    model = FeatureFlags

    def validate_value(self, value: dict[str, Any]) -> None:
        if any(not isinstance(v, bool) for v in value.values()):
            raise ValidationError({"value": ["Feature flags must be true or false."]})
