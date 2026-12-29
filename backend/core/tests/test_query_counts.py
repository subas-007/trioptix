"""P2-4: list pages cost the same number of queries for 5 rows as for 25 (no query per row)."""

from __future__ import annotations

import pytest
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from core import load
from core.models import ComplianceAssessment

pytestmark = pytest.mark.django_db

LISTS = [
    "/api/applied-controls/",
    "/api/assets/",
    "/api/evidences/",
    "/api/compliance-assessments/",
    "/api/risk-scenarios/",
    "/api/risk-assessments/",
    "/api/users/",
]


@pytest.fixture
def data() -> None:
    with override_settings(DEMO_DATA_ENABLED=True, DEMO_PASSWORD="Demo-Pass-2026-x"):
        load.seed(0.05)  # 500 controls, 100 assets, 3 audits, 50 scenarios, 10 users


def queries(client: APIClient, path: str) -> int:
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(path)
    assert response.status_code == 200, response.content[:300]
    return len(ctx.captured_queries)


@pytest.mark.parametrize("path", LISTS)
def test_a_list_costs_the_same_for_more_rows(data: None, admin_client: APIClient, path: str) -> None:
    queries(admin_client, f"{path}?limit=1")  # warm the per-request caches the same way
    few, many = queries(admin_client, f"{path}?limit=5"), queries(admin_client, f"{path}?limit=25")
    assert many == few, f"{path}: {few} queries for 5 rows, {many} for 25"


def test_an_audits_requirements_cost_the_same_for_more_rows(data: None, admin_client: APIClient) -> None:
    audit = ComplianceAssessment.objects.filter(name__startswith="Audit").first()
    assert audit is not None
    path = f"/api/requirement-assessments/?compliance_assessment={audit.pk}"
    queries(admin_client, f"{path}&limit=1")
    few, many = queries(admin_client, f"{path}&limit=5"), queries(admin_client, f"{path}&limit=50")
    assert many == few, f"{few} queries for 5 rows, {many} for 50"


EXPORTS = ["/api/applied-controls/", "/api/evidences/", "/api/assets/", "/api/risk-scenarios/"]


@pytest.mark.parametrize("path", EXPORTS)
def test_an_export_makes_no_query_per_row(data: None, admin_client: APIClient, path: str) -> None:
    with CaptureQueriesContext(connection) as ctx:
        response = admin_client.get(f"{path}export/csv/")
        assert response.status_code == 200
        lines = b"".join(response.streaming_content).count(b"\n")
    count = len(ctx.captured_queries)
    # One chunk of 500 rows or fewer here: a few queries per chunk, never one per row.
    assert lines > 40, f"{path}: only {lines} lines"
    assert count < 30, f"{path}: {count} queries for {lines - 1} rows"
