"""P2-3: what an operator watches — readiness, Prometheus metrics, the worker's heartbeat, request ids.

- `/api/health/` (liveness, unchanged): the API answers and reaches the database.
- `/api/health/ready/`: every part works — the database, every migration applied, the evidence
  volume writable, and the worker alive (its heartbeat less than WORKER_STALE old).
- `/api/health/metrics/`: Prometheus text, for a bearer METRICS_TOKEN; off (404) without one.
- The worker writes its heartbeat at start and every minute, in a file on the jobs volume, which
  the API mounts too.
- Every response carries X-Request-ID, the id the request's log lines carry.
"""

from __future__ import annotations

import hmac
import re
import tempfile
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog
from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, connection, connections
from django.db.migrations.executor import MigrationExecutor
from django.http import Http404, HttpRequest, HttpResponse
from drf_spectacular.utils import extend_schema, inline_serializer
from huey.contrib.djhuey import HUEY
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

log = structlog.get_logger(__name__)

WORKER_STALE = 180  # seconds: three missed beats
REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


# --- The worker's heartbeat ------------------------------------------------------------------------


def heartbeat_path() -> Path:
    return Path(settings.JOBS_ROOT) / "worker.heartbeat"


def beat() -> None:
    try:
        heartbeat_path().write_text(f"{time.time():.0f}\n", encoding="ascii")
    except OSError as exc:  # never stop the worker over its own monitoring
        log.warning("worker_heartbeat_failed", error=str(exc))


def heartbeat_age() -> float | None:
    """Seconds since the worker's last beat; None if it never beat."""
    try:
        return max(0.0, time.time() - float(heartbeat_path().read_text(encoding="ascii").strip()))
    except OSError, ValueError:
        return None


# --- Checks ----------------------------------------------------------------------------------------


def unapplied_migrations() -> int:
    executor = MigrationExecutor(connections[DEFAULT_DB_ALIAS])
    return len(executor.migration_plan(executor.loader.graph.leaf_nodes()))


def _database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return False
    return True


def _evidence_writable() -> bool:
    try:
        root = Path(settings.ATTACHMENT_ROOT)
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=root, prefix=".ready-", delete=True) as f:
            f.write(b"ok")
    except OSError:
        return False
    return True


def readiness() -> dict[str, bool]:
    """Each part's state; a part that doesn't apply (the worker under HUEY immediate) counts as ok."""
    database = _database()
    checks = {
        "database": database,
        "migrations": database and unapplied_migrations() == 0,
        "evidence_storage": _evidence_writable(),
    }
    if not HUEY.immediate:
        age = heartbeat_age()
        checks["worker"] = age is not None and age < WORKER_STALE
    return checks


class ReadyView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        responses={
            200: inline_serializer(
                "Ready",
                {
                    "status": serializers.CharField(),
                    "checks": serializers.DictField(child=serializers.BooleanField()),
                },
            ),
            503: inline_serializer(
                "NotReady",
                {
                    "status": serializers.CharField(),
                    "checks": serializers.DictField(child=serializers.BooleanField()),
                },
            ),
        },
        summary="Readiness: database, migrations, evidence storage and the worker",
    )
    def get(self, request: Request) -> Response:
        checks = readiness()
        ok = all(checks.values())
        return Response(
            {"status": "ok" if ok else "unavailable", "checks": checks}, status=200 if ok else 503
        )


# --- Prometheus ------------------------------------------------------------------------------------


def _label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _records() -> dict[str, int]:
    from core.models import (
        AppliedControl,
        Asset,
        ComplianceAssessment,
        Evidence,
        RiskScenario,
    )
    from governance.models import Incident

    return {
        "audit": ComplianceAssessment.objects.count(),
        "applied_control": AppliedControl.objects.count(),
        "risk_scenario": RiskScenario.objects.count(),
        "evidence": Evidence.objects.count(),
        "asset": Asset.objects.count(),
        "incident": Incident.objects.count(),
    }


def metrics_text() -> str:
    from iam.models import User
    from notifications.models import WebhookDelivery

    lines: list[str] = []

    def metric(name: str, kind: str, help_text: str, samples: list[tuple[str, float]]) -> None:
        lines.append(f"# HELP trioptix_{name} {help_text}")
        lines.append(f"# TYPE trioptix_{name} {kind}")
        lines.extend(f"trioptix_{name}{labels} {value:g}" for labels, value in samples)

    checks = readiness()
    metric(
        "build_info",
        "gauge",
        "The running version.",
        [(f'{{version="{_label(settings.VERSION)}",commit="{_label(settings.BUILD_COMMIT)}"}}', 1)],
    )
    metric("ready", "gauge", "1 if every readiness check passes.", [("", float(all(checks.values())))])
    metric(
        "check",
        "gauge",
        "Each readiness check, 1 when it passes.",
        [(f'{{name="{k}"}}', float(v)) for k, v in checks.items()],
    )
    age = heartbeat_age()
    if age is not None:
        metric(
            "worker_heartbeat_age_seconds",
            "gauge",
            "Seconds since the worker's last heartbeat.",
            [("", round(age))],
        )
    try:
        pending = float(HUEY.pending_count())
    except Exception:  # the job store is unreadable: the readiness check says so
        pending = -1
    metric(
        "jobs_pending", "gauge", "Background jobs waiting for the worker (-1: unreadable).", [("", pending)]
    )
    if checks["database"]:
        metric(
            "unapplied_migrations",
            "gauge",
            "Migrations the code has and the database doesn't.",
            [("", unapplied_migrations())],
        )
        metric(
            "users_active", "gauge", "Active accounts.", [("", User.objects.filter(is_active=True).count())]
        )
        by_status = {
            s: WebhookDelivery.objects.filter(status=s).count() for s in WebhookDelivery.Status.values
        }
        metric(
            "webhook_deliveries",
            "gauge",
            "Webhook deliveries by state.",
            [(f'{{status="{s}"}}', n) for s, n in by_status.items()],
        )
        metric(
            "records", "gauge", "Records by kind.", [(f'{{kind="{k}"}}', n) for k, n in _records().items()]
        )
    return "\n".join(lines) + "\n"


def metrics_view(request: HttpRequest) -> HttpResponse:
    token = settings.METRICS_TOKEN
    if not token:
        raise Http404
    given = request.headers.get("Authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
        return HttpResponse(
            "Unauthorized\n", status=401, content_type="text/plain", headers={"WWW-Authenticate": "Bearer"}
        )
    return HttpResponse(metrics_text(), content_type="text/plain; version=0.0.4; charset=utf-8")


# --- Request ids -----------------------------------------------------------------------------------


class RequestIdMiddleware:
    """Keeps a caller's X-Request-ID only if it looks like an id, else makes one; returns it.

    Placed before django_structlog's middleware, which then binds the same id to every log line.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> Any:
        given = request.META.get("HTTP_X_REQUEST_ID", "")
        request_id = given if REQUEST_ID.fullmatch(given) else str(uuid.uuid4())
        request.META["HTTP_X_REQUEST_ID"] = request_id
        response = self.get_response(request)
        response.headers["X-Request-ID"] = request_id
        return response
