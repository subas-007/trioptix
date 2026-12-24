"""Patch Management and Threat Intelligence registers (release 2, request 4).

Minimal on purpose: what the integration hub imports into and what the dashboard charts count.
Both follow the vulnerability register's conventions: a domain, a ref id, a name unique per domain.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import models
from django.db.models.functions import Lower

from core.base_models import AbstractBaseModel, CustomFieldsMixin, FolderMixin, NameDescriptionMixin
from core.models import Asset, Vulnerability


class Patch(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    REF_ID_PREFIX: ClassVar[str] = "PAT"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        SCHEDULED = "scheduled", "Scheduled"
        DEPLOYED = "deployed", "Deployed"
        FAILED = "failed", "Failed"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    vendor = models.CharField(max_length=200, blank=True, default="")
    product = models.CharField(max_length=200, blank=True, default="")
    # The vendor's identifier: KB5034441, RHSA-2026:1234, …
    patch_id = models.CharField(max_length=100, blank=True, default="")
    severity = models.SmallIntegerField(
        choices=Vulnerability.Severity.choices, default=Vulnerability.Severity.UNDEFINED
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    release_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    deployed_date = models.DateField(null=True, blank=True)
    assets = models.ManyToManyField(Asset, blank=True, related_name="patches")
    vulnerabilities = models.ManyToManyField(Vulnerability, blank=True, related_name="patches")
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        verbose_name_plural = "patches"
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="secops_patch_unique_name_ci")
        ]


class ThreatIndicator(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """An indicator or report from a threat-intelligence source (IOC, actor, campaign, CVE alert)."""

    REF_ID_PREFIX: ClassVar[str] = "TI"

    class Kind(models.TextChoices):
        IP = "ip", "IP address / range"
        DOMAIN = "domain", "Domain"
        URL = "url", "URL"
        HASH = "hash", "File hash"
        EMAIL = "email", "Email address"
        CVE = "cve", "CVE"
        ACTOR = "actor", "Threat actor"
        CAMPAIGN = "campaign", "Campaign"
        OTHER = "other", "Other"

    class Confidence(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    class Status(models.TextChoices):
        UNDER_REVIEW = "under_review", "Under review"
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        FALSE_POSITIVE = "false_positive", "False positive"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    indicator_type = models.CharField(max_length=20, choices=Kind.choices, default=Kind.OTHER)
    value = models.CharField(max_length=2048, blank=True, default="")
    confidence = models.CharField(max_length=10, choices=Confidence.choices, default=Confidence.MEDIUM)
    severity = models.SmallIntegerField(
        choices=Vulnerability.Severity.choices, default=Vulnerability.Severity.UNDEFINED
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNDER_REVIEW)
    source = models.CharField(max_length=200, blank=True, default="")
    first_seen = models.DateField(null=True, blank=True)
    last_seen = models.DateField(null=True, blank=True)
    threats = models.ManyToManyField("library.Threat", blank=True, related_name="indicators")
    assets = models.ManyToManyField(Asset, blank=True, related_name="threat_indicators")
    vulnerabilities = models.ManyToManyField(Vulnerability, blank=True, related_name="threat_indicators")
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="secops_indicator_unique_name_ci")
        ]
