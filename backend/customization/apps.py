from django.apps import AppConfig


class CustomizationConfig(AppConfig):
    name = "customization"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from customization.models import FormSchema

        auditlog.register(FormSchema)
