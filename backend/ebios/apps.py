from django.apps import AppConfig


class EbiosConfig(AppConfig):
    """R3-3: EBIOS Risk Manager studies in five workshops."""

    name = "ebios"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from ebios.models import (
            EbiosStudy,
            FearedEvent,
            OperationalScenario,
            RoTo,
            Stakeholder,
            StrategicScenario,
        )

        for model in (EbiosStudy, FearedEvent, RoTo, Stakeholder, StrategicScenario, OperationalScenario):
            auditlog.register(model)
