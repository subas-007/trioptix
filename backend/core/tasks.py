"""P2-3: the worker's heartbeat, read by /api/health/ready/ and the worker's own health check."""

from __future__ import annotations

from huey import crontab
from huey.contrib.djhuey import HUEY, periodic_task

from core.monitoring import beat


@HUEY.on_startup()
def heartbeat_at_start() -> None:
    beat()


@periodic_task(crontab())
def heartbeat() -> None:
    beat()
