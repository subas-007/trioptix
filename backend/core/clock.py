"""The single clock (ADR-0006, §7.12). Business code asks here for "today" and "now".

When `E2E_CLOCK_ENABLED` is set (never in production images), an administrator may shift the clock
by a number of days through `POST /api/settings/clock/`; the offset lives in the shared cache so every
worker sees it.
"""

from __future__ import annotations

import datetime

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

OFFSET_KEY = "trioptix:clock:offset_days"


def offset_days() -> int:
    if not getattr(settings, "E2E_CLOCK_ENABLED", False):
        return 0
    return int(cache.get(OFFSET_KEY, 0) or 0)


def set_offset_days(days: int) -> None:
    cache.set(OFFSET_KEY, int(days), timeout=None)


def now() -> datetime.datetime:
    return timezone.now() + datetime.timedelta(days=offset_days())


def today() -> datetime.date:
    return timezone.localdate(now())
