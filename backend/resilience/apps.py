from django.apps import AppConfig


class ResilienceConfig(AppConfig):
    """R3-3: business impact analysis."""

    name = "resilience"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from resilience.models import AssetAssessment, BusinessImpactAnalysis

        auditlog.register(BusinessImpactAnalysis, m2m_fields={"authors", "reviewers"})
        auditlog.register(AssetAssessment)
