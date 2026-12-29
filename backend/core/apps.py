from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from core import deploy_checks  # noqa: F401  (P2-2: registers the production check)
        from core.models import (
            AppliedControl,
            Asset,
            AuditShare,
            Campaign,
            ComplianceAssessment,
            ComplianceAssessmentReview,
            Evidence,
            EvidenceRequest,
            EvidenceRevision,
            FilteringLabel,
            Perimeter,
            RequirementAssessment,
            RequirementAssignment,
            RiskAssessment,
            RiskAssessmentReview,
            RiskScenario,
            Vulnerability,
        )

        auditlog.register(Perimeter, m2m_fields={"filtering_labels"})
        auditlog.register(FilteringLabel)
        auditlog.register(ComplianceAssessment, m2m_fields={"authors", "reviewers", "filtering_labels"})
        auditlog.register(RequirementAssessment, m2m_fields={"applied_controls", "evidences"})
        auditlog.register(Campaign, m2m_fields={"perimeters"})
        auditlog.register(ComplianceAssessmentReview)
        auditlog.register(RiskAssessmentReview)
        auditlog.register(
            AppliedControl, m2m_fields={"owner", "owner_teams", "filtering_labels", "evidences"}
        )
        auditlog.register(Evidence, m2m_fields={"owner", "filtering_labels"})
        auditlog.register(EvidenceRevision, exclude_fields=["hash"])
        auditlog.register(EvidenceRequest, exclude_fields=["token_digest"])
        auditlog.register(AuditShare, exclude_fields=["token_digest", "opened_at"])
        auditlog.register(RequirementAssignment, m2m_fields={"assignees", "teams", "requirement_assessments"})
        auditlog.register(Asset, m2m_fields={"parent_assets", "owner", "filtering_labels"})
        auditlog.register(Vulnerability, m2m_fields={"assets", "applied_controls", "filtering_labels"})
        auditlog.register(RiskAssessment, m2m_fields={"authors", "reviewers", "filtering_labels"})
        auditlog.register(
            RiskScenario,
            m2m_fields={
                "assets",
                "threats",
                "vulnerabilities",
                "existing_applied_controls",
                "applied_controls",
                "owner",
            },
        )

        from django.db.models.signals import post_delete

        from core.evidence import remove_file_after_delete

        post_delete.connect(remove_file_after_delete, sender=EvidenceRevision, dispatch_uid="evd-file")
