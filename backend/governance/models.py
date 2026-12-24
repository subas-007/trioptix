"""R2-3 risk governance (Spec §6.9): risk acceptances, security exceptions, incidents with their
timeline, and findings assessments with their findings.

Every object lives in a domain. A timeline entry and a finding live in their parent's domain, so
the same role grants reach them. Approving an acceptance or an exception needs the custom
permission of the Approver role in that domain *and* being the named approver.
"""

from __future__ import annotations

import datetime
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.base_models import AbstractBaseModel, FolderMixin, NameDescriptionMixin
from core.models import RiskScenario, Vulnerability

Severity = Vulnerability.Severity
Qualification = RiskScenario.Qualification


class RiskAcceptance(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    """An analyst asks; the named approver accepts or rejects, with a justification, until expiry."""

    class State(models.TextChoices):
        CREATED = "created", "Draft"
        SUBMITTED = "submitted", "Submitted"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        REVOKED = "revoked", "Revoked"

    risk_scenarios = models.ManyToManyField("core.RiskScenario", related_name="risk_acceptances")
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    state = models.CharField(max_length=10, choices=State.choices, default=State.CREATED)
    justification = models.TextField(blank=True, default="")
    expiry_date = models.DateField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]
        permissions: ClassVar = [("approve_riskacceptance", "Can accept or reject risk acceptances")]

    def is_expired(self, today: datetime.date) -> bool:
        return self.state == self.State.ACCEPTED and bool(self.expiry_date and self.expiry_date < today)


class SecurityException(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    """A justified, time-limited deviation from requirements or controls."""

    REF_ID_PREFIX: ClassVar[str] = "SE"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_REVIEW = "in_review", "In review"
        APPROVED = "approved", "Approved"
        RESOLVED = "resolved", "Resolved"
        EXPIRED = "expired", "Expired"
        DEPRECATED = "deprecated", "Deprecated"

    #: Where each status may go next. Approving needs the approver (see the serializer).
    FLOW: ClassVar[dict[str, tuple[str, ...]]] = {
        "draft": ("in_review", "deprecated"),
        "in_review": ("approved", "draft", "deprecated"),
        "approved": ("resolved", "deprecated"),
        "resolved": ("deprecated",),
        "expired": ("in_review", "deprecated"),
        "deprecated": (),
    }

    ref_id = models.CharField(max_length=100, blank=True, default="")
    owners = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    severity = models.SmallIntegerField(choices=Severity.choices, default=Severity.MEDIUM)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    expiration_date = models.DateField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    requirement_assessments = models.ManyToManyField(
        "core.RequirementAssessment", blank=True, related_name="security_exceptions"
    )
    applied_controls = models.ManyToManyField(
        "core.AppliedControl", blank=True, related_name="security_exceptions"
    )
    assets = models.ManyToManyField("core.Asset", blank=True, related_name="security_exceptions")
    risk_scenarios = models.ManyToManyField(
        "core.RiskScenario", blank=True, related_name="security_exceptions"
    )
    vulnerabilities = models.ManyToManyField(
        "core.Vulnerability", blank=True, related_name="security_exceptions"
    )

    class Meta:
        ordering: ClassVar = ["ref_id"]
        permissions: ClassVar = [("approve_securityexception", "Can approve security exceptions")]


class Incident(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    REF_ID_PREFIX: ClassVar[str] = "INC"

    class Severity(models.IntegerChoices):
        CRITICAL = 1, "Critical"
        MAJOR = 2, "Major"
        MODERATE = 3, "Moderate"
        MINOR = 4, "Minor"
        LOW = 5, "Low"
        UNKNOWN = 6, "Unknown"

    class Status(models.TextChoices):
        NEW = "new", "New"
        ONGOING = "ongoing", "Ongoing"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"
        DISMISSED = "dismissed", "Dismissed"

    class Detection(models.TextChoices):
        INTERNAL = "internally_detected", "Detected internally"
        EXTERNAL = "externally_detected", "Reported from outside"

    #: The same vocabulary as risk scenarios (core.RiskScenario.Qualification).
    OPEN_STATES: ClassVar[tuple[str, ...]] = ("new", "ongoing")

    ref_id = models.CharField(max_length=100, blank=True, default="")
    qualifications = models.JSONField(default=list, blank=True)
    severity = models.SmallIntegerField(choices=Severity.choices, default=Severity.UNKNOWN)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    detection = models.CharField(max_length=20, choices=Detection.choices, default=Detection.INTERNAL)
    reported_at = models.DateTimeField(default=timezone.now)
    owners = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    assets = models.ManyToManyField("core.Asset", blank=True, related_name="incidents")
    threats = models.ManyToManyField("library.Threat", blank=True, related_name="incidents")
    risk_scenarios = models.ManyToManyField("core.RiskScenario", blank=True, related_name="incidents")

    class Meta:
        ordering: ClassVar = ["-reported_at"]


class TimelineEntry(AbstractBaseModel):
    """One dated entry of an incident. Status and severity changes are written by the system."""

    IAM_SCOPE_FIELD: ClassVar[str] = "incident"

    class Type(models.TextChoices):
        DETECTION = "detection", "Detection"
        MITIGATION = "mitigation", "Mitigation"
        OBSERVATION = "observation", "Observation"
        STATUS_CHANGED = "status_changed", "Status changed"
        SEVERITY_CHANGED = "severity_changed", "Severity changed"

    AUTOMATIC: ClassVar[tuple[str, ...]] = ("status_changed", "severity_changed")

    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="timeline")
    entry = models.CharField(max_length=300)
    entry_type = models.CharField(max_length=20, choices=Type.choices, default=Type.OBSERVATION)
    observation = models.TextField(blank=True, default="")
    timestamp = models.DateTimeField(default=timezone.now)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    evidences = models.ManyToManyField("core.Evidence", blank=True, related_name="timeline_entries")

    class Meta:
        ordering: ClassVar = ["-timestamp", "-created_at"]

    def __str__(self) -> str:
        return self.entry


class FindingsAssessment(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    """The follow-up of one pentest, external audit or review: its findings."""

    class Category(models.TextChoices):
        PENTEST = "pentest", "Penetration test"
        AUDIT = "audit", "External audit"
        INTERNAL_AUDIT = "internal_audit", "Internal audit"
        BUG_BOUNTY = "bug_bounty", "Bug bounty"
        SELF_IDENTIFIED = "self_identified", "Self-identified"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        DONE = "done", "Done"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.PENTEST)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_PROGRESS)
    performed_by = models.CharField(max_length=200, blank=True, default="")
    report_date = models.DateField(null=True, blank=True)
    owner = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["-created_at"]


class Finding(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    REF_ID_PREFIX: ClassVar[str] = "FND"

    class Status(models.TextChoices):
        UNDEFINED = "--", "Undefined"
        IDENTIFIED = "identified", "Identified"
        CONFIRMED = "confirmed", "Confirmed"
        DISMISSED = "dismissed", "Dismissed"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        MITIGATED = "mitigated", "Mitigated"
        RESOLVED = "resolved", "Resolved"
        DEPRECATED = "deprecated", "Deprecated"

    OPEN_STATES: ClassVar[tuple[str, ...]] = ("--", "identified", "confirmed", "assigned", "in_progress")

    ref_id = models.CharField(max_length=100, blank=True, default="")
    findings_assessment = models.ForeignKey(
        FindingsAssessment, on_delete=models.CASCADE, related_name="findings"
    )
    severity = models.SmallIntegerField(choices=Severity.choices, default=Severity.MEDIUM)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IDENTIFIED)
    owner = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    applied_controls = models.ManyToManyField("core.AppliedControl", blank=True, related_name="findings")
    vulnerabilities = models.ManyToManyField("core.Vulnerability", blank=True, related_name="findings")
    eta = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["ref_id"]
