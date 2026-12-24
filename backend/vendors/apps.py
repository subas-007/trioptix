from django.apps import AppConfig


class VendorsConfig(AppConfig):
    """Third-party governance (release 2, request 6): vendors, their reviews and findings."""

    name = "vendors"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from vendors.models import Vendor, VendorFinding, VendorReview

        auditlog.register(Vendor, m2m_fields={"owner", "filtering_labels"})
        auditlog.register(VendorReview, m2m_fields={"reviewers", "evidences"})
        auditlog.register(VendorFinding, m2m_fields={"owner", "risk_scenarios"})
