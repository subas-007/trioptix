"""R3-2: what every link for people without an account shares (questionnaires, audit shares).

The token is shown once; only its SHA-256 is kept. It travels in the request body, never the URL
query, so server logs don't keep it. Public calls are throttled per client address and link.
"""

from __future__ import annotations

import hashlib
import secrets

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import Throttled
from rest_framework.request import Request

from iam.auth_views import _client_ip

TOO_MANY = "Too many requests from here. Try again later."


def new_token() -> tuple[str, str]:
    """(token, digest)."""
    token = secrets.token_urlsafe(32)
    return token, digest(token)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_url(path: str) -> str:
    return f"{settings.APP_URL.rstrip('/')}{path}"


def throttle(request: Request, kind: str, token: str) -> None:
    key = f"link:{kind}:" + hashlib.sha256(f"{_client_ip(request)}|{digest(token)}".encode()).hexdigest()
    if not cache.add(key, 1, timeout=3600):
        try:
            count = cache.incr(key)
        except ValueError:  # expired between add and incr
            cache.add(key, 1, timeout=3600)
            count = 1
        if count > settings.SHARED_LINK_CALLS_PER_HOUR:
            raise Throttled(detail=TOO_MANY)


def who(user: object) -> str:
    if user is None:
        return ""
    name = f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip()
    return name or str(getattr(user, "email", ""))
