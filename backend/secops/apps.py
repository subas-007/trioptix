from django.apps import AppConfig


class SecopsConfig(AppConfig):
    """Security operations registers (release 2): patches and threat intelligence."""

    name = "secops"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from secops.models import Patch, ThreatIndicator

        auditlog.register(Patch, m2m_fields={"assets", "vulnerabilities", "filtering_labels"})
        auditlog.register(
            ThreatIndicator, m2m_fields={"assets", "vulnerabilities", "threats", "filtering_labels"}
        )
