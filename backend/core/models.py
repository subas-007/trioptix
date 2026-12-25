"""Core platform models for Phase 1 (Spec §6.1 Perimeter, §6.8 FilteringLabel)."""

from __future__ import annotations

import os
import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.core.files.storage import FileSystemStorage, Storage
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from core.base_models import AbstractBaseModel, CustomFieldsMixin, FolderMixin, NameDescriptionMixin
from library.models import ReferenceControl


class Perimeter(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """Scope grouping inside a domain. No access-control effect."""

    REF_ID_PREFIX: ClassVar[str] = "PER"

    class LcStatus(models.TextChoices):
        UNDEFINED = "undefined", "Undefined"
        IN_DESIGN = "in_design", "In design"
        IN_DEV = "in_dev", "In development"
        IN_PROD = "in_prod", "In production"
        EOL = "eol", "End of life"
        DROPPED = "dropped", "Dropped"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    lc_status = models.CharField(max_length=20, choices=LcStatus.choices, default=LcStatus.UNDEFINED)
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["name"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="core_perimeter_unique_name_ci")
        ]


class FilteringLabel(AbstractBaseModel, FolderMixin):
    label = models.CharField(
        max_length=36,
        unique=True,
        validators=[RegexValidator(r"^\w{1,36}$", "Use 1-36 letters, digits or underscores.")],
    )

    class Meta:
        ordering: ClassVar = ["label"]

    def __str__(self) -> str:
        return self.label


class ComplianceAssessment(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """An audit of one perimeter against one framework (Spec §6.5). UI label: "Audit"."""

    REF_ID_PREFIX: ClassVar[str] = "CA"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"
        DEPRECATED = "deprecated", "Deprecated"

    class ScoreMethod(models.TextChoices):
        AVERAGE = "average", "Average"
        SUM = "sum", "Sum"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    perimeter = models.ForeignKey(Perimeter, on_delete=models.PROTECT, related_name="compliance_assessments")
    # Immutable after create (invariant 5); PROTECT blocks unloading a library an audit uses (FR-LIB-07).
    framework = models.ForeignKey(
        "library.Framework", on_delete=models.PROTECT, related_name="compliance_assessments"
    )
    version = models.CharField(max_length=100, default="1.0")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    eta = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    authors = models.ManyToManyField("iam.User", blank=True, related_name="+")
    reviewers = models.ManyToManyField("iam.User", blank=True, related_name="+")
    observation = models.TextField(blank=True, default="")
    is_locked = models.BooleanField(default=False)
    # null = every group; otherwise the selected implementation-group ref_ids (§7.5).
    selected_implementation_groups = models.JSONField(null=True, blank=True)
    min_score = models.IntegerField(default=0)
    max_score = models.IntegerField(default=100)
    scores_definition = models.JSONField(null=True, blank=True)
    score_calculation_method = models.CharField(
        max_length=10, choices=ScoreMethod.choices, default=ScoreMethod.AVERAGE
    )
    show_documentation_score = models.BooleanField(default=False)
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")
    # R2-4: the campaign that created it, if any (one framework over several perimeters).
    campaign = models.ForeignKey(
        "core.Campaign", null=True, blank=True, on_delete=models.SET_NULL, related_name="audits"
    )

    class Meta:
        verbose_name = "audit"
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint("perimeter", "name", "version", name="core_audit_unique_name_version")
        ]


class RequirementAssessment(AbstractBaseModel, FolderMixin):
    """One requirement of an audit. Scoped through its audit; `folder` mirrors the audit's."""

    IAM_SCOPE_FIELD: ClassVar[str] = "compliance_assessment"

    class Status(models.TextChoices):
        TO_DO = "to_do", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"

    class Result(models.TextChoices):
        NOT_ASSESSED = "not_assessed", "Not assessed"
        COMPLIANT = "compliant", "Compliant"
        PARTIALLY_COMPLIANT = "partially_compliant", "Partially compliant"
        NON_COMPLIANT = "non_compliant", "Non compliant"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    class ReviewState(models.TextChoices):
        NONE = "", "None"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        RESUBMITTED = "resubmitted", "Resubmitted"
        ACCEPTED = "accepted", "Accepted"

    compliance_assessment = models.ForeignKey(
        ComplianceAssessment, on_delete=models.CASCADE, related_name="requirement_assessments"
    )
    requirement = models.ForeignKey(
        "library.RequirementNode", on_delete=models.PROTECT, related_name="requirement_assessments"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TO_DO)
    result = models.CharField(max_length=20, choices=Result.choices, default=Result.NOT_ASSESSED)
    score = models.IntegerField(null=True, blank=True)
    is_scored = models.BooleanField(default=False)
    observation = models.TextField(blank=True, default="")
    eta = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    selected = models.BooleanField(default=True)
    review_observation = models.TextField(blank=True, default="")
    review_state = models.CharField(max_length=20, choices=ReviewState.choices, blank=True, default="")
    answers = models.JSONField(null=True, blank=True)
    # R2-4: questions added to this requirement in this audit, after the library's (core.questions).
    local_questions = models.JSONField(null=True, blank=True)
    # R2-5: the requirement left the framework in a library update; kept, out of scope (§ library.update).
    archived = models.BooleanField(default=False)
    # R2-5: the result was inferred from this audit through a mapping set; any manual change clears it.
    inferred_from = models.ForeignKey(
        "core.ComplianceAssessment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # FR-CTL-06: one control may serve many requirements (and risk scenarios).
    applied_controls = models.ManyToManyField(
        "core.AppliedControl", blank=True, related_name="requirement_assessments"
    )
    evidences = models.ManyToManyField("core.Evidence", blank=True, related_name="requirement_assessments")

    class Meta:
        ordering: ClassVar = ["requirement__order_id"]
        constraints: ClassVar = [
            models.UniqueConstraint(
                "compliance_assessment", "requirement", name="core_requirementassessment_unique"
            )
        ]

    def __str__(self) -> str:
        return str(self.requirement)


class Campaign(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    """R2-4: one framework audited over several perimeters, with shared dates (one audit each)."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        DONE = "done", "Done"
        DEPRECATED = "deprecated", "Deprecated"

    framework = models.ForeignKey("library.Framework", on_delete=models.PROTECT, related_name="campaigns")
    perimeters = models.ManyToManyField(Perimeter, related_name="campaigns")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    eta = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint(Lower("name"), "folder", name="core_campaign_unique_name"),
        ]

    def __str__(self) -> str:
        return self.name


class ComplianceAssessmentReview(AbstractBaseModel, FolderMixin):
    """R2-4 (Spec §6.9): one reviewer's verdict on an audit. Editing the audit deprecates it."""

    IAM_SCOPE_FIELD: ClassVar[str] = "compliance_assessment"

    class State(models.TextChoices):
        CREATED = "created", "Created"
        SUBMITTED = "submitted", "Waiting for review"
        VALIDATED = "validated", "Validated"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        DEPRECATED = "deprecated", "Out of date"

    LIVE: ClassVar[tuple[str, ...]] = ("created", "submitted", "validated", "changes_requested")

    compliance_assessment = models.ForeignKey(
        ComplianceAssessment, on_delete=models.CASCADE, related_name="reviews"
    )
    reviewer = models.ForeignKey("iam.User", on_delete=models.CASCADE, related_name="+")
    state = models.CharField(max_length=20, choices=State.choices, default=State.CREATED)
    observation = models.TextField(blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint(
                "compliance_assessment",
                "reviewer",
                condition=~Q(state="deprecated"),
                name="core_review_one_live_per_reviewer",
            )
        ]

    def __str__(self) -> str:
        return f"{self.compliance_assessment} — {self.reviewer}"


class AppliedControl(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """A control the organisation runs or plans (Spec §6.6). Linked from requirements and risks."""

    REF_ID_PREFIX: ClassVar[str] = "AC"

    class Status(models.TextChoices):
        UNDEFINED = "--", "Undefined"
        TO_DO = "to_do", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        ON_HOLD = "on_hold", "On hold"
        ACTIVE = "active", "Active"
        DEGRADED = "degraded", "Degraded"
        DEPRECATED = "deprecated", "Deprecated"

    class Priority(models.IntegerChoices):
        P1 = 1, "P1"
        P2 = 2, "P2"
        P3 = 3, "P3"
        P4 = 4, "P4"

    class Effort(models.TextChoices):
        XS = "XS", "Extra small"
        S = "S", "Small"
        M = "M", "Medium"
        L = "L", "Large"
        XL = "XL", "Extra large"

    class Impact(models.IntegerChoices):
        VERY_LOW = 1, "Very low"
        LOW = 2, "Low"
        MEDIUM = 3, "Medium"
        HIGH = 4, "High"
        VERY_HIGH = 5, "Very high"

    # "Done" statuses (§6.6): never overdue, never upcoming.
    DONE_STATUSES: ClassVar[tuple[str, ...]] = (Status.ACTIVE, Status.DEPRECATED)

    ref_id = models.CharField(max_length=100, blank=True, default="")
    reference_control = models.ForeignKey(
        "library.ReferenceControl", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    category = models.CharField(
        max_length=20, choices=ReferenceControl.Category.choices, blank=True, default=""
    )
    csf_function = models.CharField(
        max_length=20, choices=ReferenceControl.CsfFunction.choices, blank=True, default=""
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNDEFINED)
    priority = models.PositiveSmallIntegerField(choices=Priority.choices, null=True, blank=True)
    effort = models.CharField(max_length=2, choices=Effort.choices, blank=True, default="")
    control_impact = models.PositiveSmallIntegerField(choices=Impact.choices, null=True, blank=True)
    eta = models.DateField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    link = models.URLField(max_length=2048, blank=True, default="")
    cost = models.JSONField(null=True, blank=True)
    progress_field = models.PositiveSmallIntegerField(default=0)
    owner = models.ManyToManyField("iam.User", blank=True, related_name="+")
    # R2-2: a team may own a control; its members then receive the overdue digest.
    owner_teams = models.ManyToManyField("iam.Team", blank=True, related_name="+")
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")
    observation = models.TextField(blank=True, default="")
    evidences = models.ManyToManyField("core.Evidence", blank=True, related_name="applied_controls")

    class Meta:
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="core_appliedcontrol_unique_name_ci")
        ]


class PrivateStorage(FileSystemStorage):
    """Private files (Spec §6.6): ATTACHMENT_ROOT, which no URL serves; downloads go through the API.

    The location is read on each use, so it follows the setting (tests point it at a temp dir).
    """

    @property  # type: ignore[override]
    def base_location(self) -> str:
        return str(settings.ATTACHMENT_ROOT)

    @property  # type: ignore[override]
    def location(self) -> str:
        return os.path.abspath(self.base_location)

    def url(self, name: str | None) -> str:
        raise ValueError("Evidence files have no public URL; use the attachment endpoint.")


def attachment_storage() -> Storage:
    return PrivateStorage()


def attachment_name(instance: Any, filename: str) -> str:
    """A random name, no extension: the original name is kept apart, sanitised, for downloads."""
    return uuid.uuid4().hex


class Evidence(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """Proof that a control or requirement is met (Spec §6.6). Files live in its revisions."""

    REF_ID_PREFIX: ClassVar[str] = "EVD"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        MISSING = "missing", "Missing"
        IN_REVIEW = "in_review", "In review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    expiry_date = models.DateField(null=True, blank=True)
    owner = models.ManyToManyField("iam.User", blank=True, related_name="+")
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        verbose_name_plural = "evidences"
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="core_evidence_unique_name_ci")
        ]


class EvidenceRevision(AbstractBaseModel, FolderMixin):
    """One immutable version of an evidence: a file, a link, or both (FR-EVD-02)."""

    IAM_SCOPE_FIELD: ClassVar[str] = "evidence"

    evidence = models.ForeignKey(Evidence, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    attachment = models.FileField(
        storage=attachment_storage, upload_to=attachment_name, max_length=100, blank=True, default=""
    )
    filename = models.CharField(max_length=150, blank=True, default="")
    link = models.URLField(max_length=2048, blank=True, default="")
    observation = models.TextField(blank=True, default="")
    hash = models.CharField(max_length=64, blank=True, default="")
    size = models.PositiveBigIntegerField(null=True, blank=True)
    content_type = models.CharField(max_length=150, blank=True, default="")
    # R2-6: a revision sent through an evidence request link, by someone without an account.
    request = models.ForeignKey(
        "core.EvidenceRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="revisions"
    )
    submitted_by = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering: ClassVar = ["evidence", "-version"]
        constraints: ClassVar = [
            models.UniqueConstraint("evidence", "version", name="core_evidencerevision_unique_version")
        ]

    def __str__(self) -> str:
        return f"{self.evidence} v{self.version}"


class EvidenceRequest(AbstractBaseModel, FolderMixin):
    """R2-6: a time-limited link through which someone without an account uploads files into one
    evidence. The token is shown once; only its SHA-256 is kept."""

    IAM_SCOPE_FIELD: ClassVar[str] = "evidence"

    evidence = models.ForeignKey(Evidence, on_delete=models.CASCADE, related_name="requests")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    recipient_email = models.EmailField(max_length=254, blank=True, default="")
    note = models.TextField(blank=True, default="", max_length=2000)
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    max_uploads = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1), MaxValueValidator(20)]
    )
    uploads_count = models.PositiveSmallIntegerField(default=0)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return f"Request for {self.evidence}"

    @property
    def state(self) -> str:
        from django.utils import timezone

        if self.revoked_at:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "used" if self.uploads_count >= self.max_uploads else "open"


class RequirementAssignment(AbstractBaseModel, FolderMixin):
    """Delegation of part of an audit to assignees, with a review workflow (Spec §6.5, §7.6)."""

    IAM_SCOPE_FIELD: ClassVar[str] = "compliance_assessment"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In progress"
        SUBMITTED = "submitted", "Submitted"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        CLOSED = "closed", "Closed"

    # LG-04: an assignee may edit its requirements only in these states.
    EDITABLE_STATUSES: ClassVar[tuple[str, ...]] = (Status.IN_PROGRESS, Status.CHANGES_REQUESTED)

    compliance_assessment = models.ForeignKey(
        ComplianceAssessment, on_delete=models.CASCADE, related_name="requirement_assignments"
    )
    assignees = models.ManyToManyField("iam.User", blank=True, related_name="requirement_assignments")
    # R2-2: every member of these teams is an assignee too (effective assignees).
    teams = models.ManyToManyField("iam.Team", blank=True, related_name="requirement_assignments")
    requirement_assessments = models.ManyToManyField(RequirementAssessment, related_name="assignments")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    class Meta:
        ordering: ClassVar = ["-created_at"]
        permissions: ClassVar = [
            ("transition_requirementassignment", "Can start, review, close and reopen assignments")
        ]

    def __str__(self) -> str:
        when = f" · {self.created_at:%Y-%m-%d}" if self.created_at else ""
        return f"{self.compliance_assessment}{when}"

    @staticmethod
    def assigned_to(user: Any) -> Q:
        """Assignments where `user` is an assignee, directly or through a team (R2-2). A subquery,
        so counts and annotations on the outer query see each assignment once."""
        ids = RequirementAssignment.objects.filter(Q(assignees=user) | Q(teams__members=user)).values("pk")
        return Q(pk__in=ids)

    def effective_assignees(self) -> models.QuerySet[Any]:
        from iam.models import User

        return User.objects.filter(
            Q(requirement_assignments=self) | Q(teams__requirement_assignments=self)
        ).distinct()

    def is_assignee(self, user: Any) -> bool:
        return self.effective_assignees().filter(pk=user.pk).exists()


class RequirementAssignmentEvent(models.Model):
    """One transition of an assignment: who moved it to which status, with optional notes (FR-ASG-06)."""

    IAM_SCOPE_FIELD: ClassVar[str] = "assignment"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(RequirementAssignment, on_delete=models.CASCADE, related_name="events")
    event_type = models.CharField(max_length=20, choices=RequirementAssignment.Status.choices)
    event_actor = models.ForeignKey("iam.User", null=True, on_delete=models.SET_NULL, related_name="+")
    event_notes = models.TextField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar = ["created_at"]

    def __str__(self) -> str:
        return f"{self.assignment_id} → {self.event_type}"


class Asset(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """Something of value: primary (business) or supporting (what it runs on) — Spec §6.7, FR-AST-01…05."""

    REF_ID_PREFIX: ClassVar[str] = "AST"

    class Type(models.TextChoices):
        PRIMARY = "PR", "Primary"
        SUPPORTING = "SP", "Supporting"

    class Criticality(models.IntegerChoices):
        LOW = 1, "Low"
        MEDIUM = 2, "Medium"
        HIGH = 3, "High"
        CRITICAL = 4, "Critical"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    type = models.CharField(max_length=2, choices=Type.choices, default=Type.PRIMARY)
    # from_asset = the child, to_asset = its parent (LG-18: no self-link, no cycles, none on primaries).
    parent_assets = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="child_assets")
    business_value = models.TextField(blank=True, default="")
    reference_link = models.URLField(max_length=2048, blank=True, default="")
    # {"objectives": {"confidentiality": {"value": 0-4, "is_enabled": bool}, …}}; primary assets only.
    security_objectives = models.JSONField(default=dict, blank=True)
    # {"objectives": {"rto": {"value": seconds}, "rpo": …, "mtd": …}} (LG-19).
    disaster_recovery_objectives = models.JSONField(default=dict, blank=True)
    criticality = models.PositiveSmallIntegerField(choices=Criticality.choices, null=True, blank=True)
    owner = models.ManyToManyField("iam.User", blank=True, related_name="+")
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="core_asset_unique_name_ci")
        ]


class Vulnerability(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """A weakness affecting assets (Spec §6.7, FR-RSK-07)."""

    REF_ID_PREFIX: ClassVar[str] = "VUL"

    class Status(models.TextChoices):
        UNDEFINED = "--", "Undefined"
        POTENTIAL = "potential", "Potential"
        EXPLOITABLE = "exploitable", "Exploitable"
        MITIGATED = "mitigated", "Mitigated"
        FIXED = "fixed", "Fixed"
        NOT_EXPLOITABLE = "not_exploitable", "Not exploitable"
        UNAFFECTED = "unaffected", "Unaffected"

    class Severity(models.IntegerChoices):
        UNDEFINED = -1, "Undefined"
        LOW = 0, "Low"
        MEDIUM = 1, "Medium"
        HIGH = 2, "High"
        CRITICAL = 3, "Critical"
        INFO = 4, "Info"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNDEFINED)
    severity = models.SmallIntegerField(choices=Severity.choices, default=Severity.UNDEFINED)
    # Release 2 (request 4/7): the CVSS base score and when it was found, for vulnerability aging.
    cvss_score = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
    )
    detected_at = models.DateField(null=True, blank=True)
    # [{"ref_id": "CVE-2026-0001", "reference_link": "https://…", "is_cve": true, "is_kev": false}]
    references = models.JSONField(default=list, blank=True)
    assets = models.ManyToManyField(Asset, blank=True, related_name="vulnerabilities")
    applied_controls = models.ManyToManyField(AppliedControl, blank=True, related_name="vulnerabilities")
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        verbose_name_plural = "vulnerabilities"
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("folder", Lower("name"), name="core_vulnerability_unique_name_ci")
        ]


class RiskAssessment(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """Risk analysis of one perimeter on one risk matrix (Spec §6.7, FR-RSK-01)."""

    REF_ID_PREFIX: ClassVar[str] = "RA"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"
        DEPRECATED = "deprecated", "Deprecated"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    perimeter = models.ForeignKey(Perimeter, on_delete=models.PROTECT, related_name="risk_assessments")
    # Immutable after create; PROTECT blocks unloading a library whose matrix is in use.
    risk_matrix = models.ForeignKey(
        "library.RiskMatrix", on_delete=models.PROTECT, related_name="risk_assessments"
    )
    version = models.CharField(max_length=100, default="1.0")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    eta = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    authors = models.ManyToManyField("iam.User", blank=True, related_name="+")
    reviewers = models.ManyToManyField("iam.User", blank=True, related_name="+")
    observation = models.TextField(blank=True, default="")
    is_locked = models.BooleanField(default=False)
    # Index into the matrix's risk levels: scenarios above it count as high (LG-21).
    risk_tolerance = models.SmallIntegerField(null=True, blank=True)
    filtering_labels = models.ManyToManyField("core.FilteringLabel", blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint("perimeter", "name", "version", name="core_riskassessment_unique")
        ]


class RiskAssessmentReview(AbstractBaseModel, FolderMixin):
    """P1-1 (Spec §6.9): one reviewer's verdict on a risk assessment. Editing it deprecates it."""

    IAM_SCOPE_FIELD: ClassVar[str] = "risk_assessment"

    State = ComplianceAssessmentReview.State
    LIVE: ClassVar[tuple[str, ...]] = ComplianceAssessmentReview.LIVE

    risk_assessment = models.ForeignKey(RiskAssessment, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey("iam.User", on_delete=models.CASCADE, related_name="+")
    state = models.CharField(max_length=20, choices=State.choices, default=State.CREATED)
    observation = models.TextField(blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint(
                "risk_assessment",
                "reviewer",
                condition=~Q(state="deprecated"),
                name="core_risk_review_one_live_per_reviewer",
            )
        ]

    def __str__(self) -> str:
        return f"{self.risk_assessment} — {self.reviewer}"


class RiskScenario(AbstractBaseModel, FolderMixin, NameDescriptionMixin, CustomFieldsMixin):
    """One risk: what could happen to which assets, and its levels before and after controls."""

    IAM_SCOPE_FIELD: ClassVar[str] = "risk_assessment"
    REF_ID_PREFIX: ClassVar[str] = "R"
    NOT_RATED: ClassVar[int] = -1

    class Treatment(models.TextChoices):
        OPEN = "open", "Open"
        MITIGATE = "mitigate", "Mitigate"
        ACCEPT = "accept", "Accept"
        AVOID = "avoid", "Avoid"
        TRANSFER = "transfer", "Transfer"
        CANCELLED = "cancelled", "Cancelled"

    class Knowledge(models.IntegerChoices):
        UNDEFINED = -1, "Undefined"
        LOW = 0, "Low"
        MEDIUM = 1, "Medium"
        HIGH = 2, "High"

    class Qualification(models.TextChoices):
        CONFIDENTIALITY = "confidentiality", "Confidentiality"
        INTEGRITY = "integrity", "Integrity"
        AVAILABILITY = "availability", "Availability"
        PROOF = "proof", "Proof"
        AUTHENTICITY = "authenticity", "Authenticity"
        PRIVACY = "privacy", "Privacy"
        SAFETY = "safety", "Safety"
        REPUTATION = "reputation", "Reputation"
        OPERATIONAL = "operational", "Operational"
        LEGAL = "legal", "Legal"
        FINANCIAL = "financial", "Financial"

    risk_assessment = models.ForeignKey(
        RiskAssessment, on_delete=models.CASCADE, related_name="risk_scenarios"
    )
    ref_id = models.CharField(max_length=100, blank=True, default="")
    assets = models.ManyToManyField(Asset, blank=True, related_name="risk_scenarios")
    threats = models.ManyToManyField("library.Threat", blank=True, related_name="risk_scenarios")
    vulnerabilities = models.ManyToManyField(Vulnerability, blank=True, related_name="risk_scenarios")
    existing_applied_controls = models.ManyToManyField(
        AppliedControl, blank=True, related_name="risk_scenarios_existing"
    )
    applied_controls = models.ManyToManyField(AppliedControl, blank=True, related_name="risk_scenarios")
    inherent_proba = models.SmallIntegerField(default=NOT_RATED)
    inherent_impact = models.SmallIntegerField(default=NOT_RATED)
    current_proba = models.SmallIntegerField(default=NOT_RATED)
    current_impact = models.SmallIntegerField(default=NOT_RATED)
    residual_proba = models.SmallIntegerField(default=NOT_RATED)
    residual_impact = models.SmallIntegerField(default=NOT_RATED)
    # LG-20: computed in save() and in every bulk path (core.risk.recompute); never written by clients.
    inherent_level = models.SmallIntegerField(default=NOT_RATED, editable=False)
    current_level = models.SmallIntegerField(default=NOT_RATED, editable=False)
    residual_level = models.SmallIntegerField(default=NOT_RATED, editable=False)
    treatment = models.CharField(max_length=20, choices=Treatment.choices, default=Treatment.OPEN)
    strength_of_knowledge = models.SmallIntegerField(choices=Knowledge.choices, default=Knowledge.UNDEFINED)
    justification = models.TextField(blank=True, default="")
    owner = models.ManyToManyField("iam.User", blank=True, related_name="+")
    target_treatment_date = models.DateField(null=True, blank=True)
    qualifications = models.JSONField(default=list, blank=True)
    # Release 3: quantitative (FAIR-style) analysis: per stage, the estimates and the simulated
    # annual loss. Written only through risk-scenarios/{id}/fair/ (core.fair).
    fair = models.JSONField(null=True, blank=True, editable=False)

    class Meta:
        ordering: ClassVar = ["created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint("risk_assessment", Lower("name"), name="core_riskscenario_unique_name_ci")
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        from core.risk import apply_levels

        apply_levels(self, self.risk_assessment.risk_matrix.json_definition)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = {*update_fields, "inherent_level", "current_level", "residual_level"}
        super().save(*args, **kwargs)


class RiskSnapshot(models.Model):
    """One day's risk counts in one domain (release 2, request 7), so the dashboard can draw a trend.

    Not a register: no API of its own, no permissions. A row is written for each domain the first
    time analytics is asked for on a day (core.analytics.record_snapshots); the executive view sums
    the rows of the domains where the caller may view risk scenarios. Deleting a domain deletes its
    history.
    """

    date = models.DateField()
    folder = models.ForeignKey("iam.Folder", on_delete=models.CASCADE, related_name="+")
    scenarios = models.PositiveIntegerField(default=0)
    rated = models.PositiveIntegerField(default=0)
    high = models.PositiveIntegerField(default=0)

    class Meta:
        ordering: ClassVar = ["date"]
        constraints: ClassVar = [
            models.UniqueConstraint("date", "folder", name="core_risksnapshot_unique_day_folder")
        ]

    def __str__(self) -> str:
        return f"{self.date} {self.folder_id}"


class AuditShare(AbstractBaseModel, FolderMixin):
    """R3-2: a read-only link to one audit for an external auditor (the pre-read).

    The token is shown once; only its SHA-256 is kept. Every view and download is logged.
    """

    IAM_SCOPE_FIELD: ClassVar[str] = "compliance_assessment"

    compliance_assessment = models.ForeignKey(
        ComplianceAssessment, on_delete=models.CASCADE, related_name="shares"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    recipient_name = models.CharField(max_length=200, blank=True, default="")
    recipient_email = models.EmailField(max_length=254, blank=True, default="")
    note = models.TextField(blank=True, default="", max_length=2000)
    include_evidence = models.BooleanField(default=False)
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return f"Share of {self.compliance_assessment}"

    @property
    def state(self) -> str:
        from django.utils import timezone

        if self.revoked_at:
            return "revoked"
        return "expired" if self.expires_at <= timezone.now() else "open"


class AuditShareAccess(models.Model):
    """One view or download through an audit share (kept with the share)."""

    IAM_SCOPE_FIELD: ClassVar[str] = "share"

    class Kind(models.TextChoices):
        VIEW = "view", "Viewed"
        DOWNLOAD = "download", "Downloaded a file"

    id = models.BigAutoField(primary_key=True)
    share = models.ForeignKey(AuditShare, on_delete=models.CASCADE, related_name="accesses")
    at = models.DateTimeField(auto_now_add=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    address = models.CharField(max_length=64, blank=True, default="")
    detail = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        ordering: ClassVar = ["-at"]

    def __str__(self) -> str:
        return f"{self.kind} {self.at:%Y-%m-%d %H:%M}"
