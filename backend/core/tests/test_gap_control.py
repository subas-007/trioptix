"""AT-CMP-GAP2CTL (FR-CMP-13, Spec §7.10)."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from core.compliance import create_audit
from core.models import AppliedControl, Perimeter, RequirementAssessment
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
    return create_audit({"name": "Q1", "perimeter": perimeter, "framework": Framework.objects.get()})


def _ra(audit: Any, assessable: bool = True) -> RequirementAssessment:
    ra = RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__assessable=assessable
    ).first()
    assert ra is not None
    return ra


def _url(ra: RequirementAssessment) -> str:
    return f"/api/requirement-assessments/{ra.pk}/create-applied-control/"


def test_gap_creates_linked_todo_control(audit, corp, make_user, client_for):
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    ra = _ra(audit)
    resp = client_for(analyst).post(
        _url(ra),
        {"name": "Write the policy", "owner": [str(analyst.pk)], "eta": "2027-06-30", "priority": 2},
        format="json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["status"] == "to_do" and body["ref_id"] == "AC-1"
    assert body["folder"]["id"] == str(corp.pk) and body["eta"] == "2027-06-30" and body["priority"] == 2
    assert body["owner"][0]["id"] == str(analyst.pk) and body["requirements_count"] == 1
    assert list(ra.applied_controls.values_list("pk", flat=True)) == [AppliedControl.objects.get().pk]


def test_gap_validation_and_atomicity(admin_client, audit, corp):
    ra = _ra(audit)
    assert admin_client.post(_url(ra), {}, format="json").status_code == 400
    AppliedControl.objects.create(name="Taken", folder=corp)
    dup = admin_client.post(_url(ra), {"name": "taken"}, format="json")
    assert dup.status_code == 400 and "name" in dup.json()
    assert admin_client.post(_url(ra), {"name": "X", "priority": 9}, format="json").status_code == 400
    assert ra.applied_controls.count() == 0 and AppliedControl.objects.count() == 1
    section = admin_client.post(_url(_ra(audit, assessable=False)), {"name": "Y"}, format="json")
    assert section.status_code == 400


def test_gap_permissions_and_lock(audit, corp, make_user, client_for, admin_client):
    ra = _ra(audit)
    reader = make_user()
    grant(reader, corp, "Reader")
    assert client_for(reader).post(_url(ra), {"name": "X"}, format="json").status_code == 403
    outsider = make_user()
    assert client_for(outsider).post(_url(ra), {"name": "X"}, format="json").status_code == 404
    audit.is_locked = True
    audit.save()
    locked = admin_client.post(_url(ra), {"name": "X"}, format="json")
    assert locked.status_code == 403 and locked.json()["detail"] == "Audit is locked."
    assert AppliedControl.objects.count() == 0


def test_requirement_assessments_cannot_be_created(admin_client, audit):
    resp = admin_client.post("/api/requirement-assessments/", {}, format="json")
    assert resp.status_code == 405


def test_create_control_right(audit, corp, make_user, client_for, admin_client):
    ra = _ra(audit)
    assert admin_client.get(f"/api/requirement-assessments/{ra.pk}/").json()["permissions"]["create_control"]
    reader = make_user()
    grant(reader, corp, "Reader")
    rights = client_for(reader).get(f"/api/requirement-assessments/{ra.pk}/").json()["permissions"]
    assert rights["create_control"] is False
