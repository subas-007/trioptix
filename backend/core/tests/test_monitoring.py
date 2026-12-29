"""P2-3: readiness, Prometheus metrics, the worker's heartbeat and request ids."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from django.test import override_settings
from huey.contrib.djhuey import HUEY
from rest_framework.test import APIClient

from core import monitoring, tasks

pytestmark = pytest.mark.django_db

READY = "/api/health/ready/"
METRICS = "/api/health/metrics/"


@pytest.fixture
def jobs(tmp_path: Path, settings) -> Path:  # type: ignore[no-untyped-def]
    settings.JOBS_ROOT = tmp_path
    settings.ATTACHMENT_ROOT = tmp_path / "attachments"
    return tmp_path


@pytest.fixture
def with_worker():  # type: ignore[no-untyped-def]
    """The stack's mode: a separate worker, so its heartbeat counts."""
    HUEY.immediate = False
    yield
    HUEY.immediate = True


def test_ready_when_every_part_works(jobs: Path) -> None:
    body = APIClient().get(READY).json()
    assert body == {
        "status": "ok",
        "checks": {"database": True, "migrations": True, "evidence_storage": True},
    }


def test_the_heartbeat_task_makes_the_worker_ready(jobs: Path, with_worker: None) -> None:
    response = APIClient().get(READY)
    assert response.status_code == 503
    assert response.json()["checks"]["worker"] is False
    tasks.heartbeat.call_local()
    assert APIClient().get(READY).json() == {
        "status": "ok",
        "checks": {"database": True, "migrations": True, "evidence_storage": True, "worker": True},
    }


def test_a_stale_heartbeat_is_not_ready(jobs: Path, with_worker: None) -> None:
    (jobs / "worker.heartbeat").write_text(f"{time.time() - monitoring.WORKER_STALE - 5:.0f}\n")
    response = APIClient().get(READY)
    assert response.status_code == 503
    assert response.json()["checks"]["worker"] is False


def test_unwritable_evidence_storage_is_not_ready(jobs: Path, settings) -> None:  # type: ignore[no-untyped-def]
    blocker = jobs / "file"
    blocker.write_text("x")
    settings.ATTACHMENT_ROOT = blocker / "below-a-file"
    response = APIClient().get(READY)
    assert response.status_code == 503
    assert response.json()["checks"]["evidence_storage"] is False


def test_unapplied_migrations_are_not_ready(jobs: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(monitoring, "unapplied_migrations", lambda: 2)
    response = APIClient().get(READY)
    assert response.status_code == 503
    assert response.json()["checks"]["migrations"] is False


def test_metrics_are_off_without_a_token(jobs: Path) -> None:
    assert APIClient().get(METRICS).status_code == 404


@override_settings(METRICS_TOKEN="m" * 32)
def test_metrics_need_the_token(jobs: Path) -> None:
    assert APIClient().get(METRICS).status_code == 401
    assert APIClient().get(METRICS, HTTP_AUTHORIZATION="Bearer wrong").status_code == 401
    assert APIClient().get(METRICS, HTTP_AUTHORIZATION=f"Token {'m' * 32}").status_code == 401


@override_settings(METRICS_TOKEN="m" * 32, VERSION="1.2.3", BUILD_COMMIT='ab"c')
def test_metrics_in_prometheus_text(jobs: Path, with_worker: None) -> None:
    monitoring.beat()
    response = APIClient().get(METRICS, HTTP_AUTHORIZATION=f"Bearer {'m' * 32}")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain; version=0.0.4")
    text = response.content.decode()
    assert 'trioptix_build_info{version="1.2.3",commit="ab\\"c"} 1' in text
    assert "trioptix_ready 1" in text
    assert 'trioptix_check{name="worker"} 1' in text
    assert "trioptix_unapplied_migrations 0" in text
    assert 'trioptix_webhook_deliveries{status="failed"} 0' in text
    assert 'trioptix_records{kind="audit"} 0' in text
    assert "# TYPE trioptix_jobs_pending gauge" in text
    for line in text.splitlines():  # every sample line is "name{labels} number"
        if line and not line.startswith("#"):
            float(line.rsplit(" ", 1)[1])


def test_every_response_carries_a_request_id() -> None:
    client = APIClient()
    made = client.get("/api/health/")["X-Request-ID"]
    assert len(made) == 36
    assert client.get("/api/health/", HTTP_X_REQUEST_ID="lb-1234.abc")["X-Request-ID"] == "lb-1234.abc"
    forged = client.get("/api/health/", HTTP_X_REQUEST_ID="x\nfake log line")["X-Request-ID"]
    assert forged != "x\nfake log line"
    assert len(forged) == 36
