"""R3-3 business impact analysis (BIA).

An analysis covers one perimeter and rates, for each primary asset, the impact of an outage at
fixed points in time on a risk matrix's impact scale. The maximum tolerable downtime follows
from the ratings and the analysis's tolerance; `resilience.bia` computes it and the gaps against
each asset's recovery objectives. Everything lives in the perimeter's domain.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import models
from django.db.models.functions import Lower

from core.base_models import AbstractBaseModel, FolderMixin, NameDescriptionMixin

HOUR = 3600
DAY = 24 * HOUR
#: 1 h, 4 h, 1 day, 3 days, 1 week, 1 month (30 days).
DEFAULT_TIME_POINTS: tuple[int, ...] = (HOUR, 4 * HOUR, DAY, 3 * DAY, 7 * DAY, 30 * DAY)


def default_time_points() -> list[int]:
    return list(DEFAULT_TIME_POINTS)


class BusinessImpactAnalysis(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    REF_ID_PREFIX: ClassVar[str] = "BIA"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    perimeter = models.ForeignKey("core.Perimeter", on_delete=models.PROTECT, related_name="impact_analyses")
    risk_matrix = models.ForeignKey(
        "library.RiskMatrix", on_delete=models.PROTECT, related_name="impact_analyses"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    due_date = models.DateField(null=True, blank=True)
    authors = models.ManyToManyField("iam.User", blank=True, related_name="+")
    reviewers = models.ManyToManyField("iam.User", blank=True, related_name="+")
    #: Seconds after an outage starts at which the impact is rated, ascending.
    time_points = models.JSONField(default=default_time_points)
    #: An index into the matrix's impact scale: an impact at or above it is not tolerable.
    tolerance = models.SmallIntegerField(null=True, blank=True)
    observation = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "business impact analysis"
        verbose_name_plural = "business impact analyses"
        ordering: ClassVar = ["-created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint("perimeter", Lower("name"), name="resilience_bia_unique_name_ci")
        ]


class AssetAssessment(AbstractBaseModel, FolderMixin):
    """One primary asset in an analysis: its impact over time and what it depends on."""

    NOT_RATED: ClassVar[int] = -1

    bia = models.ForeignKey(
        BusinessImpactAnalysis, on_delete=models.CASCADE, related_name="asset_assessments"
    )
    asset = models.ForeignKey("core.Asset", on_delete=models.CASCADE, related_name="impact_assessments")
    #: {"<seconds>": impact index}; a missing point is not rated.
    impacts = models.JSONField(default=dict, blank=True)
    dependencies = models.ManyToManyField("core.Asset", blank=True, related_name="+")
    observation = models.TextField(blank=True, default="")

    class Meta:
        ordering: ClassVar = ["created_at"]
        constraints: ClassVar = [
            models.UniqueConstraint("bia", "asset", name="resilience_assetassessment_unique_asset")
        ]

    def __str__(self) -> str:
        return str(self.asset)
