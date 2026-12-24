from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    """API integration & troubleshooting hub (release 2, request 4)."""

    name = "integrations"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from integrations.models import Connection, Ticket

        # Secrets never reach the audit log (only that they changed is visible through updated_at).
        auditlog.register(Connection, exclude_fields=["secret_blob"])
        auditlog.register(Ticket, include_fields=["key", "status", "is_done", "last_error"])
