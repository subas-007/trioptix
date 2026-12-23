"""API exception handling: DRF's, plus a 409 for a database conflict that validation did not catch.

Validation should catch every uniqueness rule with a field message. This is the safety net: a
unique constraint raced past `validate()`, or a rule nobody wrote a check for, answers `409` with a
plain message instead of a `500` (UAT dry run D-02).
"""

from __future__ import annotations

from typing import Any

import structlog
from django.db import IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

log = structlog.get_logger(__name__)

CONFLICT = "This conflicts with an existing object. Change the name or the values that must be unique."


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = drf_exception_handler(exc, context)
    if response is None and isinstance(exc, IntegrityError):
        log.warning("integrity_conflict", error=str(exc).splitlines()[0])
        return Response({"detail": CONFLICT}, status=status.HTTP_409_CONFLICT)
    return response
