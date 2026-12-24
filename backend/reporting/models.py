"""R3-5 custom metrics.

A metric counts, sums or averages one of a fixed list of objects (`reporting.sources`), with
filters taken from that object's own list, so a metric equals the list's count with the same
filters. It is computed for whoever reads it, in their scope. A daily snapshot keeps the history,
computed over the metric's domain.
"""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin, NameDescriptionMixin


class Metric(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    REF_ID_PREFIX: ClassVar[str] = "MET"

    class Aggregate(models.TextChoices):
        COUNT = "count", "Count"
        SUM = "sum", "Sum"
        AVG = "avg", "Average"

    class Direction(models.TextChoices):
        HIGHER = "higher", "Higher is better"
        LOWER = "lower", "Lower is better"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    source = models.CharField(max_length=40)
    aggregate = models.CharField(max_length=10, choices=Aggregate.choices, default=Aggregate.COUNT)
    #: The numeric field summed or averaged; empty for a count.
    field = models.CharField(max_length=80, blank=True, default="")
    #: The list's own query parameters: {"status": "active"} or {"status": ["active", "deprecated"]}.
    filters = models.JSONField(default=dict, blank=True)
    target = models.FloatField(null=True, blank=True)
    direction = models.CharField(max_length=10, choices=Direction.choices, default=Direction.HIGHER)
    unit = models.CharField(max_length=20, blank=True, default="")
    on_dashboard = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering: ClassVar = ["name"]

    def __str__(self) -> str:
        return self.name


class MetricSnapshot(AbstractBaseModel):
    """One day's value over the metric's domain (null when its module was off)."""

    IAM_SCOPE_FIELD: ClassVar[str] = "metric"

    metric = models.ForeignKey(Metric, on_delete=models.CASCADE, related_name="snapshots")
    date = models.DateField()
    value = models.FloatField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["metric", "date"]
        constraints: ClassVar = [
            models.UniqueConstraint(fields=["metric", "date"], name="metric_snapshot_once_a_day")
        ]

    def __str__(self) -> str:
        return f"{self.metric} {self.date}"
