"""Environment readers. Secrets come from the environment only (Spec §8.9)."""

from __future__ import annotations

import os

from django.core.exceptions import ImproperlyConfigured

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}


def env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean, got {raw!r}")


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be an integer, got {raw!r}") from exc


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


INSECURE_DEV_KEY = "insecure-dev-only-key-never-use-in-production"


def resolve_secret_key(debug: bool) -> str:
    """NFR-SEC-04: startup fails without DJANGO_SECRET_KEY when DEBUG is off."""
    key = os.environ.get("DJANGO_SECRET_KEY", "").strip()
    if key:
        if not debug and key in {"change-me", INSECURE_DEV_KEY}:
            raise ImproperlyConfigured("DJANGO_SECRET_KEY is a placeholder; set a real secret.")
        return key
    if debug:
        return INSECURE_DEV_KEY
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required when DJANGO_DEBUG=False.")
