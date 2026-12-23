"""AT-CMP-EXPORT (FR-CMP-11, UAT-CMP-10): one row per requirement, scoped, spreadsheet-safe."""

from __future__ import annotations

import csv
import io
from typing import Any

import pytest

from conftest import grant
from core.compliance import AUDIT_CSV_HEADER, create_audit
from core.models import AppliedControl, Perimeter, RequirementAssessment, RequirementAssignment
from library import services
from library.models import Framework, StoredLibrary

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def audit(corp: Any) -> Any:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1 audit", "perimeter": perimeter, "framework": Framework.objects.get()})


def _rows(resp: Any) -> list[dict[str, str]]:
    text = b"".join(resp.streaming_content).decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


def _url(audit: Any) -> str:
    return f"/api/compliance-assessments/{audit.pk}/export/csv/"


def test_export_one_row_per_assessable_requirement(admin_client, audit, corp):
    items = list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)
        .select_related("requirement")
        .order_by("requirement__order_id")
    )
    first = items[0]
    first.result, first.observation, first.is_scored, first.score = "compliant", "=HYPERLINK(x)", True, 3
    first.save()
    first.applied_controls.add(AppliedControl.objects.create(name="MFA", folder=corp))
    resp = admin_client.get(_url(audit))
    assert resp.status_code == 200
    assert resp["Content-Type"].startswith("text/csv")
    assert resp["Content-Disposition"].startswith('attachment; filename="audit-q1-audit-')
    rows = _rows(resp)
    assert list(rows[0].keys()) == list(AUDIT_CSV_HEADER)
    assert [r["ref_id"] for r in rows] == [ra.requirement.ref_id for ra in items]
    assert (
        rows[0]["result"] == "compliant" and rows[0]["score"] == "3" and rows[0]["applied_controls"] == "MFA"
    )
    assert rows[0]["observation"] == "'=HYPERLINK(x)"  # OWASP CSV injection neutralised
    assert rows[0]["section"] and rows[1]["score"] == ""


def test_export_scope(audit, corp, make_user, client_for):
    reader = make_user()
    grant(reader, corp, "Reader")
    assert client_for(reader).get(_url(audit)).status_code == 200
    outsider = make_user()
    assert client_for(outsider).get(_url(audit)).status_code == 404
    auditee = make_user()
    grant(auditee, corp, "Auditee")
    assert client_for(auditee).get(_url(audit)).status_code == 404
    ra = RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__assessable=True
    ).first()
    assignment = RequirementAssignment.objects.create(
        compliance_assessment=audit, folder=audit.folder, status="in_progress"
    )
    assignment.assignees.set([auditee])
    assignment.requirement_assessments.set([ra])
    rows = _rows(client_for(auditee).get(_url(audit)))
    assert [r["ref_id"] for r in rows] == [ra.requirement.ref_id]
