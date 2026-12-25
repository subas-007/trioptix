"""R2-1 API: your notifications (owner-only), and webhooks (administrators only)."""

from __future__ import annotations

import secrets as pysecrets
from typing import Any, ClassVar

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import UUID_REGEX, BaseModelViewSet
from iam import rbac
from iam.models import Folder
from integrations.crypto import mask, seal
from notifications import events as ev
from notifications.models import Notification, Webhook, WebhookDelivery

# --- Notifications -------------------------------------------------------------------------------


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "kind", "title", "body", "link", "read_at", "created_at")
        read_only_fields = fields


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Your own notifications, newest first. `?unread=true` lists the unread ones."""

    serializer_class = NotificationSerializer
    permission_classes = (IsAuthenticated,)
    lookup_value_regex = UUID_REGEX

    def get_queryset(self) -> Any:
        qs = Notification.objects.filter(pk__in=rbac.viewable_ids(self.request.user, Notification))
        if self.request.query_params.get("unread") in {"true", "1"}:
            qs = qs.filter(read_at__isnull=True)
        return qs.order_by("-created_at")

    @extend_schema(request=None, responses={200: NotificationSerializer})
    @action(detail=True, methods=["post"])
    def read(self, request: Request, pk: str | None = None) -> Response:
        """Mark one as read."""
        note = self.get_object()
        if note.read_at is None:
            note.read_at = timezone.now()
            note.save(update_fields=["read_at"])
        return Response(NotificationSerializer(note).data)

    @extend_schema(
        request=None, responses={200: inline_serializer("ReadAll", {"updated": serializers.IntegerField()})}
    )
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request: Request) -> Response:
        """Mark all of yours as read."""
        updated = (
            Notification.objects.filter(pk__in=rbac.viewable_ids(request.user, Notification))
            .filter(read_at__isnull=True)
            .update(read_at=timezone.now())
        )
        return Response({"updated": updated})

    @extend_schema(
        responses={
            200: inline_serializer(
                "NotificationStatus",
                {
                    "unread": serializers.IntegerField(),
                    "email_configured": serializers.BooleanField(),
                    "email_enabled": serializers.BooleanField(),
                    "choices": inline_serializer(
                        "NotificationChoice",
                        {
                            "kind": serializers.CharField(),
                            "label": serializers.CharField(),
                            "in_app": serializers.BooleanField(),
                            "email": serializers.BooleanField(),
                        },
                        many=True,
                    ),
                },
            )
        }
    )
    @action(detail=False, methods=["get"])
    def status(self, request: Request) -> Response:
        """The unread count for the bell, whether email reaches you, and your choice per event."""
        user = request.user
        unread = (
            Notification.objects.filter(pk__in=rbac.viewable_ids(request.user, Notification))
            .filter(read_at__isnull=True)
            .count()
        )
        return Response(
            {
                "unread": unread,
                "email_configured": ev.mail_configured(),
                "email_enabled": ev.wants_email(user),
                # R3-0: `email` is the choice for that event, before the master switch.
                "choices": [
                    {
                        "kind": kind,
                        "label": label,
                        "in_app": ev.chosen(user, kind, "in_app"),
                        "email": ev.chosen(user, kind, "email"),
                    }
                    for kind, label in ev.EVENTS.items()
                ],
            }
        )


# --- Webhooks ------------------------------------------------------------------------------------


class WebhookSerializer(serializers.ModelSerializer):
    #: Write-only; left out on create, one is generated. Returned once, on create, as `secret`.
    secret = serializers.CharField(write_only=True, required=False, min_length=16, max_length=200)
    secret_set = serializers.SerializerMethodField()
    # Not URLField: single-label hosts are valid on a self-hosted network; the address guard decides.
    url = serializers.CharField(max_length=2048)
    events = serializers.ListField(
        child=serializers.ChoiceField(choices=sorted(ev.EVENTS)), allow_empty=False
    )

    class Meta:
        model = Webhook
        fields = (
            "id",
            "name",
            "url",
            "events",
            "enabled",
            "verify_tls",
            "secret",
            "secret_set",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_secret_set(self, obj: Webhook) -> str:
        return mask(obj.secret) if obj.secret else ""

    def validate_url(self, value: str) -> str:
        if not value.lower().startswith(("http://", "https://")):
            raise ValidationError("Use an http:// or https:// URL.")
        return value

    def validate_events(self, value: list[str]) -> list[str]:
        return sorted(set(value))

    def create(self, validated: dict[str, Any]) -> Webhook:
        secret = validated.pop("secret", None) or pysecrets.token_urlsafe(32)
        hook = Webhook(**validated, secret_blob=seal({"secret": secret}))
        hook.save()
        hook._new_secret = secret  # type: ignore[attr-defined]
        return hook

    def update(self, instance: Webhook, validated: dict[str, Any]) -> Webhook:
        secret = validated.pop("secret", None)
        if secret:
            instance.secret_blob = seal({"secret": secret})
        return super().update(instance, validated)

    def to_representation(self, instance: Webhook) -> dict[str, Any]:
        data = super().to_representation(instance)
        new = getattr(instance, "_new_secret", None)
        if new:
            data["secret"] = new  # shown once
        return data


class DeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookDelivery
        fields = (
            "id",
            "event",
            "status",
            "attempts",
            "response_status",
            "error",
            "payload",
            "created_at",
            "delivered_at",
        )
        read_only_fields = fields


class WebhookViewSet(BaseModelViewSet):
    model = Webhook
    serializer_class = WebhookSerializer
    ordering: ClassVar[list[str]] = ["name"]
    filterset_fields: ClassVar[list[str]] = ["enabled"]
    search_fields: ClassVar[list[str]] = ["name", "url"]

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        return Folder.get_root_folder()

    def save_new(self, serializer: Any) -> None:
        serializer.save(folder=Folder.get_root_folder())

    @extend_schema(
        responses={
            200: inline_serializer(
                "WebhookEvent",
                {"value": serializers.CharField(), "label": serializers.CharField()},
                many=True,
            )
        }
    )
    @action(detail=False, methods=["get"])
    def events(self, request: Request) -> Response:
        """The events a webhook can subscribe to."""
        return Response([{"value": k, "label": v} for k, v in ev.EVENTS.items()])

    @extend_schema(responses={200: DeliverySerializer(many=True)})
    @action(detail=True, methods=["get"])
    def deliveries(self, request: Request, pk: str | None = None) -> Response:
        """The last 50 deliveries, newest first."""
        hook = self.get_object()
        return Response(DeliverySerializer(hook.deliveries.order_by("-created_at")[:50], many=True).data)

    @extend_schema(request=None, responses={200: DeliverySerializer})
    @action(detail=True, methods=["post"])
    def ping(self, request: Request, pk: str | None = None) -> Response:
        """Send a signed test event now and answer with the outcome (one attempt, no retry)."""
        from notifications import tasks

        hook = self.get_object()
        if not rbac.can_on_object(request.user, "change", hook):
            raise PermissionDenied()
        with transaction.atomic():
            delivery = WebhookDelivery.objects.create(
                webhook=hook,
                event=ev.PING,
                payload={"event": ev.PING, "title": "Test delivery", "webhook": hook.name},
            )
        delivery.attempts = 1
        try:
            status = tasks.post(hook, delivery.event, str(delivery.pk), delivery.payload, tasks.TRANSPORT)
            delivery.response_status = status
            ok = 200 <= status < 300
            delivery.error = "" if ok else f"The endpoint answered HTTP {status}."
        except Exception as exc:
            ok = False
            delivery.error = str(exc)[:500] or type(exc).__name__
        delivery.status = WebhookDelivery.Status.DELIVERED if ok else WebhookDelivery.Status.FAILED
        delivery.delivered_at = timezone.now() if ok else None
        delivery.save()
        return Response(DeliverySerializer(delivery).data)
