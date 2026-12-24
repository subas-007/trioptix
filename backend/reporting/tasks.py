"""R3-5: each metric's value over its domain, once a day."""

from __future__ import annotations

from huey import crontab
from huey.contrib.djhuey import db_periodic_task

from reporting.snapshots import take_snapshots


@db_periodic_task(crontab(hour="1", minute="15"))
def snapshot_metrics() -> int:
    return take_snapshots()
