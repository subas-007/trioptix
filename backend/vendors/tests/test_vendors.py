"""Release 2, request 6: vendors, the review workflow, findings, KPIs and alerts."""

from __future__ import annotations

import datetime
from typing import Any

import pytest

from conftest import grant
from core import clock
from core.models import RiskAssessment, RiskScenario
from global_settings.models import FeatureFlags
from vendors.models import VendorReview

pytestmark = pytest.mark.django_db


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


def _vendor(client: Any, folder: Any, **extra: Any) -> dict[str, Any]:
    res = client.post(
        "/api/vendors/",
        {"name": "Acme Cloud", "folder": str(folder.pk), "criticality": "high", **extra},
        format="json",
    )
    assert res.status_code == 201, res.json()
    return res.json()  # type: ignore[no-any-return]


def _review(client: Any, vendor: dict[str, Any], **extra: Any) -> dict[str, Any]:
    res = client.post(
        "/api/vendor-reviews/", {"name": "2026 annual review", "vendor": vendor["id"], **extra}, format="json"
    )
    assert res.status_code == 201, res.json()
    return res.json()  # type: ignore[no-any-return]


def test_vendor_register(admin_client, corp):
    v = _vendor(
        admin_client,
        corp,
        category="saas",
        data_classification="restricted",
        contract_start="2026-01-01",
        contract_end="2027-01-01",
        risk_score=40,
    )
    assert v["ref_id"] == "VEN-1" and v["high_risk"] is True
    assert v["review_overdue"] is True and v["last_review_date"] is None  # active, never reviewed
    assert v["next_review_due"] == clock.today().isoformat()
    clash = admin_client.post("/api/vendors/", {"name": "acme cloud", "folder": str(corp.pk)}, format="json")
    assert clash.status_code == 400 and "name" in clash.json()
    bad = admin_client.patch(f"/api/vendors/{v['id']}/", {"contract_end": "2025-01-01"}, format="json")
    assert bad.status_code == 400 and "contract_end" in bad.json()
    score = admin_client.patch(f"/api/vendors/{v['id']}/", {"risk_score": 101}, format="json")
    assert score.status_code == 400


def test_review_workflow(admin_client, corp):
    v = _vendor(admin_client, corp)
    r = _review(admin_client, v)
    assert r["status"] == "not_started" and r["folder"]["id"] == str(corp.pk)
    assert r["next_statuses"] == ["questionnaire_sent", "under_review"]
    url = f"/api/vendor-reviews/{r['id']}/"
    skip = admin_client.patch(url, {"status": "approved"}, format="json")
    assert skip.status_code == 400 and "status" in skip.json()
    for status in ("questionnaire_sent", "under_review", "remediation_required", "under_review"):
        assert admin_client.patch(url, {"status": status}, format="json").status_code == 200
    # Approving needs the evidence reviewed.
    no_evidence = admin_client.patch(url, {"status": "approved"}, format="json")
    assert no_evidence.status_code == 400 and "evidence_refs" in no_evidence.json()
    refs = [
        {"kind": "soc2", "reference": "SOC 2 Type II 2026", "valid_until": "2027-03-31"},
        {"kind": "dpa", "reference": "DPA signed 2026-02-01"},
    ]
    bad_kind = admin_client.patch(url, {"evidence_refs": [{"kind": "x"}]}, format="json")
    assert bad_kind.status_code == 400
    ok = admin_client.patch(url, {"status": "approved", "evidence_refs": refs}, format="json")
    assert ok.status_code == 200, ok.json()
    assert ok.json()["completed_date"] == clock.today().isoformat() and ok.json()["next_statuses"] == []
    closed = admin_client.patch(url, {"status": "under_review"}, format="json")
    assert closed.status_code == 400
    vendor = admin_client.get(f"/api/vendors/{v['id']}/").json()
    assert vendor["review_overdue"] is False
    assert vendor["next_review_due"] == (clock.today() + datetime.timedelta(days=365)).isoformat()
    semi = admin_client.patch(f"/api/vendors/{v['id']}/", {"review_frequency": "semi_annual"}, format="json")
    assert semi.json()["next_review_due"] == (clock.today() + datetime.timedelta(days=182)).isoformat()


def test_findings_link_risks(admin_client, corp, make_domain):
    v = _vendor(admin_client, corp)
    r = _review(admin_client, v)
    other = _review(admin_client, _vendor(admin_client, corp, name="Other Co"))
    assessment = RiskAssessment.objects.filter(folder=corp).first()
    scenario = None
    if assessment is not None:
        scenario = RiskScenario.objects.filter(risk_assessment=assessment).first()
    payload: dict[str, Any] = {
        "name": "No MFA for admin console",
        "vendor": v["id"],
        "review": r["id"],
        "severity": 2,
        "due_date": (clock.today() - datetime.timedelta(days=3)).isoformat(),
    }
    if scenario is not None:
        payload["risk_scenarios"] = [str(scenario.pk)]
    f = admin_client.post("/api/vendor-findings/", payload, format="json")
    assert f.status_code == 201, f.json()
    assert f.json()["ref_id"] == "VF-1" and f.json()["overdue"] is True
    wrong = admin_client.post(
        "/api/vendor-findings/", {**payload, "name": "x", "review": other["id"]}, format="json"
    )
    assert wrong.status_code == 400 and "review" in wrong.json()
    listed = admin_client.get(f"/api/vendor-findings/?vendor={v['id']}&open=true").json()
    assert listed["count"] == 1


def test_overview_kpis_and_alerts(admin_client, corp):
    today = clock.today()
    a = _vendor(admin_client, corp, name="Critical Pay", criticality="critical")
    b = _vendor(
        admin_client,
        corp,
        name="Low Print",
        criticality="low",
        contract_end=(today + datetime.timedelta(days=20)).isoformat(),
    )
    _vendor(admin_client, corp, name="Gone", criticality="critical", status="offboarded")
    # b was reviewed a year and a bit ago: overdue.
    review = VendorReview.objects.get(pk=_review(admin_client, b)["id"])
    review.status = VendorReview.Status.APPROVED
    review.completed_date = today - datetime.timedelta(days=400)
    review.save()
    admin_client.post(
        "/api/vendor-findings/",
        {"name": "Weak TLS", "vendor": a["id"], "severity": 3, "due_date": "2020-01-01"},
        format="json",
    )
    body = admin_client.get("/api/third-party/overview/").json()
    assert body["kpis"] == {
        "total_vendors": 2,
        "overdue_reviews": 2,
        "high_risk_vendors": 1,
        "open_findings": 1,
    }
    assert {t["tier"]: t["count"] for t in body["tiers"]} == {"critical": 1, "high": 0, "medium": 0, "low": 1}
    kinds = [x["kind"] for x in body["alerts"]]
    assert kinds.count("review_overdue") == 2 and "renewal" in kinds and "finding_overdue" in kinds
    overdue = admin_client.get("/api/vendors/?overdue=true").json()["results"]
    assert sorted(v["name"] for v in overdue) == ["Critical Pay", "Low Print"]
    high = admin_client.get("/api/vendors/?high_risk=true&status=active").json()["results"]
    assert [v["name"] for v in high] == ["Critical Pay"]
    scoped = admin_client.get(f"/api/third-party/overview/?folder={corp.pk}").json()
    assert scoped["kpis"]["total_vendors"] == 2
    assert admin_client.get("/api/third-party/overview/?folder=nope").status_code == 400


def test_scoping_and_flag(admin_client, corp, make_domain, make_user, client_for):
    other = make_domain("Other")
    _vendor(admin_client, other, name="Hidden")
    _vendor(admin_client, corp, name="Seen")
    reader = make_user()
    grant(reader, corp, "Reader")
    as_reader = client_for(reader)
    names = [v["name"] for v in as_reader.get("/api/vendors/").json()["results"]]
    assert names == ["Seen"]
    assert as_reader.get("/api/third-party/overview/").json()["kpis"]["total_vendors"] == 1
    denied = as_reader.post("/api/vendors/", {"name": "X", "folder": str(corp.pk)}, format="json")
    assert denied.status_code == 403
    flags = FeatureFlags.load()
    flags.value = {**flags.value, "third_party": False}
    flags.save()
    assert admin_client.get("/api/vendors/").status_code == 403
    assert admin_client.get("/api/third-party/overview/").status_code == 403
