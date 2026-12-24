"""In-app notifications, webhooks and their deliveries (R2-1, Spec §10)."""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin


class Notification(models.Model):
    """One message for one user. Owner-only, like personal access tokens (iam.rbac OWNER_ONLY)."""

    IAM_SCOPE_FIELD: ClassVar[str] = "user"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("iam.User", on_delete=models.CASCADE, related_name="notifications")
    #: The event, e.g. "assignment.started" (notifications.events.EVENTS).
    kind = models.CharField(max_length=50)
    title = models.CharField(max_length=300)
    body = models.TextField(blank=True, default="")
    #: A path in the web app ("/requirement-assignments/<id>"), empty when there is nothing to open.
    link = models.CharField(max_length=500, blank=True, default="")
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]
        indexes: ClassVar = [models.Index(fields=["user", "read_at"])]

    def __str__(self) -> str:
        return self.title


class Webhook(AbstractBaseModel, FolderMixin):
    """An endpoint told about events. Lives in the root folder: administrators only."""

    name = models.CharField(max_length=200, unique=True)
    url = models.CharField(max_length=2048)
    #: The events it receives; see notifications.events.EVENTS.
    events = models.JSONField(default=list, blank=True)
    enabled = models.BooleanField(default=True)
    verify_tls = models.BooleanField(default=True)
    #: Fernet token of {"secret": ...}, the HMAC key of X-Trioptix-Signature (integrations.crypto).
    secret_blob = models.TextField(blank=True, default="")

    class Meta:
        ordering: ClassVar = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def secret(self) -> str:
        from integrations.crypto import unseal

        return str(unseal(self.secret_blob).get("secret", ""))


class WebhookDelivery(models.Model):
    """One event sent (or being sent) to one webhook, with what came back."""

    IAM_SCOPE_FIELD: ClassVar[str] = "webhook"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    webhook = models.ForeignKey(Webhook, on_delete=models.CASCADE, related_name="deliveries")
    event = models.CharField(max_length=50)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    error = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event} → {self.webhook}"
