from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """R2-1 (Spec §10): in-app notifications, email through the worker, webhooks."""

    name = "notifications"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from notifications import tasks  # noqa: F401  (registers the worker's tasks)
        from notifications.models import Webhook

        # The signing secret never reaches the audit log.
        auditlog.register(Webhook, exclude_fields=["secret_blob"])
