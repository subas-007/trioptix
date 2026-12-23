"""Connection secrets at rest: Fernet (AES-128-CBC + HMAC-SHA256) under INTEGRATIONS_KEY."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet() -> Fernet:
    key = settings.INTEGRATIONS_KEY.strip()
    if not key:
        # Derived, so a fresh install works; documented: set INTEGRATIONS_KEY to decouple it.
        digest = hashlib.sha256(f"trioptix-integrations:{settings.SECRET_KEY}".encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode())


def seal(secrets: dict[str, str]) -> str:
    clean = {k: v for k, v in secrets.items() if isinstance(v, str) and v}
    return _fernet().encrypt(json.dumps(clean).encode()).decode() if clean else ""


def unseal(blob: str) -> dict[str, Any]:
    """The stored secrets; {} when there are none or the key changed (they must be entered again)."""
    if not blob:
        return {}
    try:
        value = json.loads(_fernet().decrypt(blob.encode()))
    except InvalidToken, ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def mask(value: str) -> str:
    """For display: the last 4 characters at most, never the whole secret."""
    if not value:
        return ""
    return "••••" + (value[-4:] if len(value) >= 12 else "")
