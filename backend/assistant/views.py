"""R3-7: the assistant's API: whether it is on, its settings (administrators), and one question."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import structlog
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from assistant import chat
from assistant.models import EFFORTS, MODELS, AssistantSettings
from iam import rbac
from integrations.crypto import mask

log = structlog.get_logger(__name__)

MAX_MESSAGES = 20
MAX_CHARS = 4000

NOTICE = (
    "Your questions, and the records the assistant reads to answer them, are sent to the model "
    "provider (Anthropic). It sees only what you may see, and it can't change anything."
)


class SettingsSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(required=False)
    model = serializers.ChoiceField(choices=MODELS, required=False)
    effort = serializers.ChoiceField(choices=EFFORTS, required=False)
    api_key = serializers.CharField(required=False, allow_blank=True, write_only=True, max_length=500)
    api_key_set = serializers.CharField(read_only=True)


def _settings_data(config: AssistantSettings) -> dict[str, Any]:
    return {
        "enabled": config.enabled,
        "model": config.model,
        "effort": config.effort,
        "api_key_set": mask(config.api_key),
    }


class AssistantStatusView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="assistant_status",
        responses={
            200: inline_serializer(
                "AssistantStatus",
                {
                    "available": serializers.BooleanField(),
                    "model": serializers.CharField(),
                    "notice": serializers.CharField(),
                    "can_configure": serializers.BooleanField(),
                },
            )
        },
    )
    def get(self, request: Request) -> Response:
        config = AssistantSettings.load()
        return Response(
            {
                "available": config.available,
                "model": config.model if config.available else "",
                "notice": NOTICE,
                "can_configure": rbac.can_on_object(request.user, "change", config),
            }
        )


class AssistantSettingsView(APIView):
    permission_classes = (IsAuthenticated,)

    def _config(self, request: Request, verb: str) -> AssistantSettings:
        config = AssistantSettings.load()
        if not rbac.can_on_object(request.user, verb, config):
            raise PermissionDenied()
        return config

    @extend_schema(operation_id="assistant_settings_retrieve", responses={200: SettingsSerializer})
    def get(self, request: Request) -> Response:
        return Response(_settings_data(self._config(request, "view")))

    @extend_schema(
        operation_id="assistant_settings_update",
        request=SettingsSerializer,
        responses={200: SettingsSerializer},
    )
    def patch(self, request: Request) -> Response:
        config = self._config(request, "change")
        ser = SettingsSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        values = ser.validated_data
        for name in ("enabled", "model", "effort"):
            if name in values:
                setattr(config, name, values[name])
        if "api_key" in values:
            config.api_key = values["api_key"].strip()
        config.save()
        return Response(_settings_data(config))


class TurnSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=("user", "assistant"))
    content = serializers.CharField(max_length=MAX_CHARS, trim_whitespace=True)


class QuestionSerializer(serializers.Serializer):
    messages = TurnSerializer(many=True)

    def validate_messages(self, value: list[dict[str, str]]) -> list[dict[str, str]]:
        if not value or len(value) > MAX_MESSAGES:
            raise serializers.ValidationError(f"Send between 1 and {MAX_MESSAGES} messages.")
        if value[-1]["role"] != "user":
            raise serializers.ValidationError("The last message must be the question.")
        if any(a["role"] == b["role"] for a, b in pairwise(value)):
            raise serializers.ValidationError("Questions and answers must alternate.")
        if value[0]["role"] != "user":
            raise serializers.ValidationError("The conversation must start with a question.")
        return value


class AssistantThrottle(UserRateThrottle):
    scope = "assistant"
    rate = "30/min"


class AssistantChatView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (AssistantThrottle,)

    @extend_schema(
        operation_id="assistant_chat",
        request=QuestionSerializer,
        responses={
            200: inline_serializer(
                "AssistantAnswer",
                {
                    "reply": serializers.CharField(),
                    "stop_reason": serializers.CharField(),
                    "sources": serializers.ListField(child=serializers.DictField()),
                    "tools_used": serializers.ListField(child=serializers.CharField()),
                },
            )
        },
    )
    def post(self, request: Request) -> Response:
        ser = QuestionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            out = chat.answer(request.user, ser.validated_data["messages"])
        except chat.AssistantUnavailable:
            return Response(
                {"detail": "The assistant is off. An administrator can switch it on."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except chat.ProviderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        log.info("assistant_answer", user=str(request.user.pk), tools=out.tools_used, stop=out.stop_reason)
        return Response(
            {
                "reply": out.reply,
                "stop_reason": out.stop_reason,
                "sources": out.sources,
                "tools_used": out.tools_used,
            }
        )
