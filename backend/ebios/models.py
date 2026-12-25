"""R3-3 EBIOS Risk Manager studies.

The study follows the method's public structure in five workshops (ANSSI publishes the method
under an open licence; no guide text is copied here):

1. scope and security baseline: business values (primary assets), supporting assets, feared
   events with their severity, and the audits that make up the baseline;
2. risk origins and their target objectives, rated and selected;
3. the ecosystem's stakeholders, with a threat level from dependency, penetration, maturity and
   trust, and the strategic scenarios built on them;
4. operational scenarios with their likelihood;
5. treatment: the study creates a risk assessment with one risk scenario per selected
   operational scenario, linked back (`ebios.treatment`).

Every part lives in the study's domain, which is its perimeter's.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import ClassVar

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from core.base_models import AbstractBaseModel, FolderMixin, NameDescriptionMixin

NOT_RATED = -1


class Level(models.IntegerChoices):
    """A four-step rating (motivation, resources, dependency…)."""

    LOW = 1, "Low"
    MODERATE = 2, "Moderate"
    HIGH = 3, "High"
    VERY_HIGH = 4, "Very high"


def _level() -> models.PositiveSmallIntegerField:
    return models.PositiveSmallIntegerField(
        choices=Level.choices, default=Level.LOW, validators=[MinValueValidator(1), MaxValueValidator(4)]
    )


class EbiosStudy(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    REF_ID_PREFIX: ClassVar[str] = "EBS"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    perimeter = models.ForeignKey("core.Perimeter", on_delete=models.PROTECT, related_name="ebios_studies")
    risk_matrix = models.ForeignKey(
        "library.RiskMatrix", on_delete=models.PROTECT, related_name="ebios_studies"
    )
    version = models.CharField(max_length=100, default="1.0")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    due_date = models.DateField(null=True, blank=True)
    authors = models.ManyToManyField("iam.User", blank=True, related_name="+")
    reviewers = models.ManyToManyField("iam.User", blank=True, related_name="+")
    observation = models.TextField(blank=True, default="")
    # Workshop 1: business values (primary assets) and supporting assets; the security baseline.
    assets = models.ManyToManyField("core.Asset", blank=True, related_name="ebios_studies")
    compliance_assessments = models.ManyToManyField(
        "core.ComplianceAssessment", blank=True, related_name="ebios_studies"
    )
    baseline_notes = models.TextField(blank=True, default="")
    # Workshop 5: the risk assessment the study created.
    risk_assessment = models.ForeignKey(
        "core.RiskAssessment", null=True, blank=True, on_delete=models.SET_NULL, related_name="ebios_studies"
    )

    class Meta:
        verbose_name = "EBIOS RM study"
        verbose_name_plural = "EBIOS RM studies"
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint("perimeter", Lower("name"), "version", name="ebios_study_unique_name_ci")
        ]


class _StudyPart(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    ref_id = models.CharField(max_length=100, blank=True, default="")
    is_selected = models.BooleanField(default=True)
    justification = models.TextField(blank=True, default="")

    class Meta:
        abstract = True


class FearedEvent(_StudyPart):
    """Workshop 1: what the organisation fears for a business value, and how bad it would be."""

    REF_ID_PREFIX: ClassVar[str] = "FE"

    study = models.ForeignKey(EbiosStudy, on_delete=models.CASCADE, related_name="feared_events")
    assets = models.ManyToManyField("core.Asset", blank=True, related_name="+")
    qualifications = models.JSONField(default=list, blank=True)
    #: An index into the study matrix's impact scale.
    gravity = models.SmallIntegerField(default=NOT_RATED)

    class Meta:
        ordering: ClassVar = ["ref_id"]
        constraints: ClassVar = [
            models.UniqueConstraint("study", Lower("name"), name="ebios_fearedevent_unique_name_ci")
        ]


class RoTo(_StudyPart):
    """Workshop 2: a risk origin and the target objective it pursues (`name`)."""

    REF_ID_PREFIX: ClassVar[str] = "RO"

    class Origin(models.TextChoices):
        STATE = "state", "State-related"
        ORGANISED_CRIME = "organised_crime", "Organised crime"
        TERRORIST = "terrorist", "Terrorist"
        ACTIVIST = "activist", "Activist"
        COMPETITOR = "competitor", "Competitor"
        AMATEUR = "amateur", "Amateur"
        AVENGER = "avenger", "Avenger"
        PATHOLOGICAL = "pathological", "Pathological attacker"
        INSIDER = "insider", "Insider"
        OTHER = "other", "Other"

    study = models.ForeignKey(EbiosStudy, on_delete=models.CASCADE, related_name="ro_to")
    risk_origin = models.CharField(max_length=20, choices=Origin.choices)
    motivation = _level()
    resources = _level()
    activity = _level()
    feared_events = models.ManyToManyField(FearedEvent, blank=True, related_name="ro_to")

    class Meta:
        verbose_name = "risk origin and target objective"
        verbose_name_plural = "risk origins and target objectives"
        ordering: ClassVar = ["ref_id"]

    @property
    def pertinence(self) -> int:
        """The rounded-up average of motivation, resources and activity (1-4)."""
        total = self.motivation + self.resources + self.activity
        return -(-total // 3)


class Stakeholder(_StudyPart):
    """Workshop 3: a party of the ecosystem an attack could go through."""

    REF_ID_PREFIX: ClassVar[str] = "SH"

    class Category(models.TextChoices):
        CLIENT = "client", "Client"
        PARTNER = "partner", "Partner"
        PROVIDER = "provider", "Provider"
        OTHER = "other", "Other"

    study = models.ForeignKey(EbiosStudy, on_delete=models.CASCADE, related_name="stakeholders")
    category = models.CharField(max_length=10, choices=Category.choices, default=Category.PROVIDER)
    vendor = models.ForeignKey(
        "vendors.Vendor", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    dependency = _level()
    penetration = _level()
    maturity = _level()
    trust = _level()
    applied_controls = models.ManyToManyField("core.AppliedControl", blank=True, related_name="+")

    class Meta:
        ordering: ClassVar = ["ref_id"]

    @property
    def threat_level(self) -> Decimal:
        """Exposure over cyber reliability: (dependency × penetration) / (maturity × trust)."""
        value = Decimal(self.dependency * self.penetration) / Decimal(self.maturity * self.trust)
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class StrategicScenario(_StudyPart):
    """Workshop 3: how a risk origin reaches its target objective, through the ecosystem."""

    REF_ID_PREFIX: ClassVar[str] = "SS"

    study = models.ForeignKey(EbiosStudy, on_delete=models.CASCADE, related_name="strategic_scenarios")
    ro_to = models.ForeignKey(RoTo, on_delete=models.CASCADE, related_name="strategic_scenarios")
    feared_events = models.ManyToManyField(FearedEvent, blank=True, related_name="strategic_scenarios")
    stakeholders = models.ManyToManyField(Stakeholder, blank=True, related_name="strategic_scenarios")

    class Meta:
        ordering: ClassVar = ["ref_id"]

    @property
    def gravity(self) -> int:
        """The severity of its worst selected feared event, or −1."""
        values = [fe.gravity for fe in self.feared_events.all() if fe.is_selected and fe.gravity >= 0]
        return max(values, default=NOT_RATED)


class OperationalScenario(_StudyPart):
    """Workshop 4: the technical steps of a strategic scenario, with its likelihood."""

    REF_ID_PREFIX: ClassVar[str] = "OS"

    study = models.ForeignKey(EbiosStudy, on_delete=models.CASCADE, related_name="operational_scenarios")
    strategic_scenario = models.ForeignKey(
        StrategicScenario, on_delete=models.CASCADE, related_name="operational_scenarios"
    )
    threats = models.ManyToManyField("library.Threat", blank=True, related_name="+")
    assets = models.ManyToManyField("core.Asset", blank=True, related_name="+")
    applied_controls = models.ManyToManyField("core.AppliedControl", blank=True, related_name="+")
    #: An index into the study matrix's probability scale.
    likelihood = models.SmallIntegerField(default=NOT_RATED)
    #: Workshop 5: the risk scenario made from it.
    risk_scenario = models.OneToOneField(
        "core.RiskScenario",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ebios_operational_scenario",
    )

    class Meta:
        ordering: ClassVar = ["ref_id"]
