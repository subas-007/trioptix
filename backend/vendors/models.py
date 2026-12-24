"""Third-party governance (release 2, request 6): the vendor register, reviews and findings.

A vendor lives in a domain; its reviews and findings live in the vendor's domain too, so the same
role grants reach all three. A review follows a fixed workflow; the vendor's next review is due one
review period after its last approved review (or now, if it never had one).
"""

from __future__ import annotations

import datetime
from typing import ClassVar

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from core.base_models import AbstractBaseModel, CustomFieldsMixin, FolderMixin, NameDescriptionMixin
from core.models import Vulnerability


class Vendor(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    REF_ID_PREFIX: ClassVar[str] = "VEN"

    class Category(models.TextChoices):
        SAAS = "saas", "SaaS application"
        CLOUD = "cloud", "Cloud infrastructure"
        IT_SERVICES = "it_services", "IT / managed services"
        PROFESSIONAL = "professional", "Professional services"
        PAYMENTS = "payments", "Payments / finance"
        HARDWARE = "hardware", "Hardware / supply"
        LOGISTICS = "logistics", "Logistics"
        OTHER = "other", "Other"

    class Tier(models.TextChoices):
        CRITICAL = "critical", "Critical"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    class DataClass(models.TextChoices):
        NONE = "none", "No company data"
        PUBLIC = "public", "Public"
        INTERNAL = "internal", "Internal"
        CONFIDENTIAL = "confidential", "Confidential"
        RESTRICTED = "restricted", "Restricted / personal data"

    class Frequency(models.TextChoices):
        ANNUAL = "annual", "Annual"
        SEMI_ANNUAL = "semi_annual", "Semi-annual"

    class Status(models.TextChoices):
        ONBOARDING = "onboarding", "Onboarding"
        ACTIVE = "active", "Active"
        OFFBOARDED = "offboarded", "Offboarded"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    service = models.CharField(max_length=300, blank=True, default="")
    criticality = models.CharField(max_length=10, choices=Tier.choices, default=Tier.MEDIUM)
    data_classification = models.CharField(
        max_length=20, choices=DataClass.choices, default=DataClass.INTERNAL
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    owner = models.ManyToManyField("iam.User", blank=True, related_name="+")
    website = models.URLField(max_length=500, blank=True, default="")
    contact_email = models.EmailField(blank=True, default="")
    contract_start = models.DateField(null=True, blank=True)
    contract_end = models.DateField(null=True, blank=True)
    # 0 (no concern) to 100 (severe): the reviewer's or an imported rating.
    risk_score = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    review_frequency = models.CharField(max_length=12, choices=Frequency.choices, default=Frequency.ANNUAL)
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["name"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="vendors_vendor_unique_name_ci")
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def period_days(self) -> int:
        return 182 if self.review_frequency == self.Frequency.SEMI_ANNUAL else 365


class VendorReview(AbstractBaseModel, FolderMixin, CustomFieldsMixin):
    REF_ID_PREFIX: ClassVar[str] = "VR"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        QUESTIONNAIRE_SENT = "questionnaire_sent", "Questionnaire sent"
        UNDER_REVIEW = "under_review", "Under review"
        REMEDIATION_REQUIRED = "remediation_required", "Remediation required"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    # Where each status may go next. Approved and rejected are final: a new period is a new review.
    FLOW: ClassVar[dict[str, tuple[str, ...]]] = {
        "not_started": ("questionnaire_sent", "under_review"),
        "questionnaire_sent": ("under_review", "not_started"),
        "under_review": ("remediation_required", "approved", "rejected", "questionnaire_sent"),
        "remediation_required": ("under_review", "approved", "rejected"),
        "approved": (),
        "rejected": (),
    }
    CLOSED: ClassVar[tuple[str, ...]] = ("approved", "rejected")

    class EvidenceKind(models.TextChoices):
        SOC2 = "soc2", "SOC 2 report"
        ISO27001 = "iso27001", "ISO/IEC 27001 certificate"
        PENTEST = "pentest", "Penetration test report"
        NDA = "nda", "NDA"
        DPA = "dpa", "Data processing agreement"
        QUESTIONNAIRE = "questionnaire", "Security questionnaire"
        OTHER = "other", "Other"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    name = models.CharField(max_length=200)
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name="reviews")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.NOT_STARTED)
    due_date = models.DateField(null=True, blank=True)
    completed_date = models.DateField(null=True, blank=True)
    reviewers = models.ManyToManyField("iam.User", blank=True, related_name="+")
    # [{"kind": "soc2", "reference": "SOC 2 Type II 2026", "valid_until": "2027-03-31"}]
    evidence_refs = models.JSONField(default=list, blank=True)
    evidences = models.ManyToManyField("core.Evidence", blank=True, related_name="vendor_reviews")
    conclusion = models.TextField(blank=True, default="")

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.vendor.name} – {self.name}"


class VendorFinding(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    REF_ID_PREFIX: ClassVar[str] = "VF"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        RESOLVED = "resolved", "Resolved"
        ACCEPTED = "accepted", "Risk accepted"

    OPEN_STATES: ClassVar[tuple[str, ...]] = ("open", "in_progress")

    ref_id = models.CharField(max_length=100, blank=True, default="")
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name="findings")
    review = models.ForeignKey(
        VendorReview, null=True, blank=True, on_delete=models.SET_NULL, related_name="findings"
    )
    severity = models.SmallIntegerField(
        choices=Vulnerability.Severity.choices, default=Vulnerability.Severity.MEDIUM
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    owner = models.ManyToManyField("iam.User", blank=True, related_name="+")
    due_date = models.DateField(null=True, blank=True)
    risk_scenarios = models.ManyToManyField("core.RiskScenario", blank=True, related_name="vendor_findings")

    class Meta:
        ordering: ClassVar = ["ref_id"]


def next_review_due(
    vendor: Vendor, last_approved: datetime.date | None, today: datetime.date
) -> datetime.date:
    """One review period after the last approved review; never reviewed: due now."""
    if last_approved is None:
        return today
    return last_approved + datetime.timedelta(days=vendor.period_days)
