"""AT-CMP-METRICS / DONE / LOCK and requirement validation (FR-CMP-05, 06, 08, 09, 10, 12; LG-09…12)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from conftest import grant
from core import compliance
from core.models import ComplianceAssessment, Perimeter, RequirementAssessment
from library import services
from library.models import Framework, StoredLibrary

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
URL = "/api/compliance-assessments/"
RA_URL = "/api/requirement-assessments/"


@pytest.fixture
def framework(root: Any) -> Framework:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    return Framework.objects.get()


@pytest.fixture
def perimeter(make_domain: Any) -> Perimeter:
    return Perimeter.objects.create(name="Office", folder=make_domain("Corp"))


@pytest.fixture
def audit(perimeter: Perimeter, framework: Framework) -> ComplianceAssessment:
    # Every group selected, so A = the 16 assessable requirements.
    return compliance.create_audit(
        {
            "name": "Audit",
            "perimeter": perimeter,
            "framework": framework,
            "selected_implementation_groups": None,
        }
    )


def _assessable(audit: ComplianceAssessment) -> list[RequirementAssessment]:
    return list(
        audit.requirement_assessments.filter(requirement__assessable=True).order_by("requirement__order_id")
    )


def _set(ra: RequirementAssessment, **values: Any) -> None:
    for k, v in values.items():
        setattr(ra, k, v)
    ra.save()


# --- AT-CMP-METRICS (LG-09, worked example metrics_case_1) ----------------------------------


def test_metrics_case_1(admin_client, audit):
    ras = _assessable(audit)
    # |A| = 10: deselect six requirements (data kept, just outside A).
    for ra in ras[10:]:
        _set(ra, selected=False, result="compliant")
    a = ras[:10]
    for ra, score in zip(a[:3], (80, 60, 40), strict=True):
        _set(ra, result="compliant", is_scored=True, score=score)
    _set(a[3], result="compliant")
    _set(a[4], result="partially_compliant")
    _set(a[5], result="partially_compliant")
    _set(a[6], result="non_compliant")
    _set(a[7], result="not_applicable", observation="Out of scope", is_scored=True, score=0)
    body = admin_client.get(f"{URL}{audit.pk}/metrics/").json()
    assert body["assessable_count"] == 10
    assert body["progress"] == 80
    assert body["compliance_percentage"] == 44  # round(100 × 4 / 9)
    assert body["score"] == 60.0  # the not-applicable score is left out
    assert body["results"] == {
        "not_assessed": 2,
        "compliant": 4,
        "partially_compliant": 2,
        "non_compliant": 1,
        "not_applicable": 1,
    }
    assert sum(body["statuses"].values()) == 10
    detail = admin_client.get(f"{URL}{audit.pk}/").json()
    listed = admin_client.get(URL).json()["results"][0]
    for row in (detail, listed):
        assert (row["progress"], row["compliance_percentage"], row["score"]) == (80, 44, 60.0)


def test_empty_and_weighted_metrics(admin_client, audit):
    body = admin_client.get(f"{URL}{audit.pk}/metrics/").json()
    assert (body["progress"], body["compliance_percentage"], body["score"]) == (0, 0, None)
    ras = _assessable(audit)
    for ra in ras:
        _set(ra, result="not_applicable", observation="n/a")
    body = admin_client.get(f"{URL}{audit.pk}/metrics/").json()
    assert body["progress"] == 100 and body["compliance_percentage"] is None
    # Weighted mean: (10×1 + 40×3) / 4 = 32.5
    first, second = ras[0], ras[1]
    second.requirement.weight = 3
    second.requirement.save()
    _set(first, result="compliant", is_scored=True, score=10)
    _set(second, result="compliant", is_scored=True, score=40)
    assert admin_client.get(f"{URL}{audit.pk}/metrics/").json()["score"] == 32.5


def test_rounding_is_half_up():
    assert compliance.round_half_up(2.5) == Decimal(3)
    assert compliance.round_half_up(0.125, 2) == Decimal("0.13")
    assert compliance.progress(8, 1) == 13  # 12.5 → 13, not banker's 12
    assert compliance.average_score(5, 4) == 1.3  # 1.25 → 1.3


# --- AT-CMP-DONE (LG-10) ----------------------------------------------------------------------


def test_done_needs_full_progress_or_force(admin_client, audit):
    blocked = admin_client.patch(f"{URL}{audit.pk}/", {"status": "done"}, format="json")
    assert blocked.status_code == 400
    assert blocked.json()["status"] == [
        "An audit can be done only when every requirement is assessed (progress 0%)."
    ]
    forced = admin_client.patch(f"{URL}{audit.pk}/", {"status": "done", "force": True}, format="json")
    assert forced.status_code == 200 and forced.json()["status"] == "done"
    assert "force" not in forced.json()


def test_done_allowed_at_full_progress(admin_client, audit):
    for ra in _assessable(audit):
        _set(ra, result="compliant")
    resp = admin_client.patch(f"{URL}{audit.pk}/", {"status": "done"}, format="json")
    assert resp.status_code == 200


def test_done_on_create_needs_force(admin_client, perimeter, framework):
    body = {"name": "New", "perimeter": str(perimeter.pk), "framework": str(framework.pk), "status": "done"}
    assert admin_client.post(URL, body, format="json").status_code == 400


# --- AT-CMP-LOCK (LG-11, OQ-04) ---------------------------------------------------------------


def test_lock_blocks_everyone_until_unlocked(admin_client, audit):
    ra = _assessable(audit)[0]
    resp = admin_client.post(f"{URL}{audit.pk}/lock/")
    assert resp.status_code == 200 and resp.json()["is_locked"] is True
    detail = admin_client.get(f"{URL}{audit.pk}/").json()
    assert detail["permissions"] == {"change": False, "delete": False, "lock": False, "unlock": True}

    for method, url, payload in (
        ("patch", f"{RA_URL}{ra.pk}/", {"result": "compliant"}),
        ("patch", f"{RA_URL}{ra.pk}/", {"result": "not_applicable"}),  # invalid too: lock wins
        ("patch", f"{URL}{audit.pk}/", {"name": "Renamed"}),
        ("delete", f"{URL}{audit.pk}/", None),
    ):
        resp = getattr(admin_client, method)(url, payload, format="json")
        assert resp.status_code == 403, (method, url)
        assert resp.json() == {"detail": "Audit is locked."}
    assert admin_client.get(f"{RA_URL}{ra.pk}/").json()["permissions"]["change"] is False

    assert admin_client.post(f"{URL}{audit.pk}/lock/").status_code == 409
    assert admin_client.post(f"{URL}{audit.pk}/unlock/").status_code == 200
    assert admin_client.post(f"{URL}{audit.pk}/unlock/").status_code == 409
    assert admin_client.patch(f"{RA_URL}{ra.pk}/", {"result": "compliant"}, format="json").status_code == 200


def test_lock_needs_change_permission(audit, make_user, client_for):
    reader, analyst = make_user(), make_user()
    grant(reader, audit.folder, "Reader")
    grant(analyst, audit.folder, "Analyst")
    assert client_for(reader).post(f"{URL}{audit.pk}/lock/").status_code == 403
    assert client_for(analyst).post(f"{URL}{audit.pk}/lock/").status_code == 200
    assert client_for(reader).post(f"{URL}{audit.pk}/unlock/").status_code == 403
    outsider = make_user()
    assert client_for(outsider).post(f"{URL}{audit.pk}/unlock/").status_code == 404


# --- requirement assessments (LG-12, FR-CMP-05, FR-CMP-12) -------------------------------------


def test_requirement_validation(admin_client, audit):
    ra = _assessable(audit)[0]
    url = f"{RA_URL}{ra.pk}/"
    na = admin_client.patch(url, {"result": "not_applicable", "observation": "  "}, format="json")
    assert na.status_code == 400
    assert na.json() == {"observation": ["A justification is required for Not applicable."]}
    ok = admin_client.patch(url, {"result": "not_applicable", "observation": "No cloud"}, format="json")
    assert ok.status_code == 200
    # Clearing the justification later is refused too.
    assert admin_client.patch(url, {"observation": ""}, format="json").status_code == 400

    low, high = audit.min_score, audit.max_score
    out = admin_client.patch(url, {"is_scored": True, "score": high + 1}, format="json")
    assert out.status_code == 400
    assert out.json()["score"] == [f"The score must be between {low} and {high}."]
    assert admin_client.patch(url, {"is_scored": True}, format="json").status_code == 400  # no score
    assert admin_client.patch(url, {"is_scored": True, "score": high}, format="json").status_code == 200

    review = admin_client.patch(
        url, {"review_state": "changes_requested", "review_observation": "Add proof"}, format="json"
    )
    assert review.status_code == 200 and review.json()["review_state"] == "changes_requested"


def test_sections_cannot_be_updated(admin_client, audit):
    section = audit.requirement_assessments.filter(requirement__assessable=False).first()
    assert section is not None
    resp = admin_client.patch(f"{RA_URL}{section.pk}/", {"result": "compliant"}, format="json")
    assert resp.status_code == 400
    assert resp.json() == {"non_field_errors": ["This requirement is a section and cannot be assessed."]}


def test_requirement_scope_and_methods(audit, make_user, client_for, admin_client):
    ra = _assessable(audit)[0]
    reader, outsider = make_user(), make_user()
    grant(reader, audit.folder, "Reader")
    r = client_for(reader)
    assert r.get(f"{RA_URL}?compliance_assessment={audit.pk}").json()["count"] == 20
    assert r.patch(f"{RA_URL}{ra.pk}/", {"result": "compliant"}, format="json").status_code == 403
    assert client_for(outsider).get(f"{RA_URL}{ra.pk}/").status_code == 404
    assert client_for(outsider).get(RA_URL).json()["count"] == 0
    # Generated with the audit, deleted with it: no create or delete of their own.
    assert admin_client.post(RA_URL, {}, format="json").status_code == 405
    assert admin_client.delete(f"{RA_URL}{ra.pk}/").status_code == 405
    filtered = admin_client.get(f"{RA_URL}?compliance_assessment={audit.pk}&result=not_assessed")
    assert filtered.json()["count"] == 20


# --- tree (FR-CMP-10) ---------------------------------------------------------------------------


def test_audit_tree(admin_client, audit):
    ra = _assessable(audit)[0]
    _set(ra, result="compliant")
    body = admin_client.get(f"{URL}{audit.pk}/tree/").json()
    assert body["id"] == str(audit.pk)
    sections = body["children"]
    assert [s["ref_id"] for s in sections] == ["GOV", "ACC", "OPS", "RES"]
    leaves = [c for s in sections for c in s["children"]]
    assert sum(1 for _ in leaves) + sum(len(c["children"]) for c in leaves) >= 16
    first = sections[0]["children"][0]
    assert first["assessment"]["id"] == str(ra.pk) and first["assessment"]["result"] == "compliant"
    assert sections[0]["assessment"]["selected"] is True
