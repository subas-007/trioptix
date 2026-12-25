"""R3-5: the daily snapshot. Over the metric's domain and the domains under it, whoever reads it."""

from __future__ import annotations

import datetime
import logging

from django.utils import timezone

from iam.models import User
from reporting import sources
from reporting.models import Metric, MetricSnapshot

log = logging.getLogger(__name__)


def take_snapshots(day: datetime.date | None = None) -> int:
    day = day or timezone.localdate()
    fallback = User.objects.filter(is_superuser=True, is_active=True).order_by("date_joined").first()
    done = 0
    for metric in Metric.objects.select_related("folder", "created_by"):
        source = sources.SOURCES.get(metric.source)
        # The view needs someone to run as; the scope is the metric's domain either way.
        user = metric.created_by if metric.created_by and metric.created_by.is_active else fallback
        if source is None or user is None:
            continue
        try:
            value = sources.compute(
                source,
                metric.aggregate,
                metric.field,
                metric.filters or {},
                user,
                scope_ids=sources.domain_ids(source, metric.folder),
            )
        except Exception:
            log.exception("metric snapshot failed: %s", metric.pk)
            continue
        MetricSnapshot.objects.update_or_create(metric=metric, date=day, defaults={"value": value})
        done += 1
    return done
