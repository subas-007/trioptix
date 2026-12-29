"""P2-2: the production check — settings that are fine on a laptop and wrong on a server.

Run by `manage.py check --deploy`, which the API container does at start when DJANGO_DEBUG is
off (startup.sh). Each finding is a warning in the log: the stack still starts.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.core import checks

MIN_SECRET = 50


@checks.register(checks.Tags.security, deploy=True)
def production_settings(app_configs: Any = None, **_: Any) -> list[checks.CheckMessage]:
    found: list[checks.CheckMessage] = []

    def warn(n: int, msg: str, hint: str) -> None:
        found.append(checks.Warning(msg, hint=hint, id=f"trioptix.W{n:03d}"))

    if settings.DEMO_DATA_ENABLED:
        warn(
            1, "Demo data is on.", "Set DEMO_DATA_ENABLED=False: anyone with the demo password could sign in."
        )
    if settings.E2E_CLOCK_ENABLED:
        warn(2, "The test clock is on.", "Set E2E_CLOCK_ENABLED=False: it lets a caller move the app's date.")
    if len(settings.SECRET_KEY) < MIN_SECRET or len(set(settings.SECRET_KEY)) < 10:
        warn(
            3,
            "DJANGO_SECRET_KEY is short or simple.",
            f"Use a random value of at least {MIN_SECRET} characters.",
        )
    if not settings.INTEGRATIONS_KEY:
        warn(
            4,
            "INTEGRATIONS_KEY is empty: stored secrets are sealed with a key derived from DJANGO_SECRET_KEY.",
            "Set INTEGRATIONS_KEY (see .env.example), so changing the secret key doesn't lose them.",
        )
    if not settings.MAIL_ENABLED:
        warn(
            5,
            "Mail is off (EMAIL_HOST is empty).",
            "Set EMAIL_HOST and the EMAIL_* settings: password resets need it.",
        )
    if urlparse(settings.APP_URL).scheme != "https":
        warn(6, f"APP_URL ({settings.APP_URL}) is not on HTTPS.", "Serve Trioptix over HTTPS only.")
    if "*" in settings.ALLOWED_HOSTS:
        warn(7, "ALLOWED_HOSTS accepts any host name.", "List the host names Trioptix is served on.")
    return found
