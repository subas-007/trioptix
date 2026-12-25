from django.apps import AppConfig


class ReportingConfig(AppConfig):
    """R3-5: custom metrics and the Power BI feeds."""

    name = "reporting"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from reporting.models import Metric

        auditlog.register(Metric)
