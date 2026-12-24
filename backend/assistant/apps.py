from django.apps import AppConfig


class AssistantConfig(AppConfig):
    """R3-7: the AI assistant, off until an administrator sets an API key."""

    name = "assistant"
    label = "assistant"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from assistant.models import AssistantSettings

        auditlog.register(AssistantSettings, exclude_fields=["sealed_key"])
