from django.apps import AppConfig


class GovernanceConfig(AppConfig):
    """R2-3 risk governance: risk acceptances, security exceptions, incidents, findings."""

    name = "governance"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from governance.models import (
            Finding,
            FindingsAssessment,
            Incident,
            RiskAcceptance,
            SecurityException,
            TimelineEntry,
        )

        auditlog.register(RiskAcceptance, m2m_fields={"risk_scenarios"})
        auditlog.register(
            SecurityException,
            m2m_fields={"owners", "requirement_assessments", "applied_controls", "assets", "risk_scenarios"},
        )
        auditlog.register(Incident, m2m_fields={"owners", "assets", "threats", "risk_scenarios"})
        auditlog.register(TimelineEntry, m2m_fields={"evidences"})
        auditlog.register(FindingsAssessment, m2m_fields={"owner"})
        auditlog.register(Finding, m2m_fields={"owner", "applied_controls", "vulnerabilities"})
