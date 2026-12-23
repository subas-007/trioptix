"""AT-RPT-SCOPED-NUMBERS (FR-RPT-01, Spec §12, LG-21): exact figures for two users with different scopes."""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from django.test import override_settings

from conftest import grant
from core import clock
from core.compliance import create_audit
from core.models import (
    AppliedControl,
    Evidence,
    Perimeter,
    RequirementAssessment,
    RequirementAssignment,
    RiskAssessment,
    RiskScenario,
)
from library import services
from library.models import Framework, RiskMatrix, StoredLibrary

pytestmark = pytest.mark.django_db

URL = "/api/analytics/overview/"
DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
TODAY = datetime.date(2027, 3, 10)
R = RequirementAssessment.Result


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _days(n: int) -> datetime.date:
    return TODAY + datetime.timedelta(days=n)


def _answer(audit: Any, results: list[str]) -> None:
    ras = list(
        audit.requirement_assessments.filter(requirement__assessable=True, selected=True).order_by(
            "requirement__order_id"
        )
    )
    for ra, result in zip(ras, results, strict=False):
        ra.result = result
        ra.observation = "x"
        ra.save()


def _scenario(ra: RiskAssessment, name: str, p: int, i: int, **extra: Any) -> RiskScenario:
    return RiskScenario.objects.create(
        risk_assessment=ra, folder=ra.folder, name=name, current_proba=p, current_impact=i, **extra
    )


@pytest.fixture
def world(make_domain: Any, make_user: Any) -> dict[str, Any]:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    framework, matrix = Framework.objects.get(), RiskMatrix.objects.get()
    corp, cloud = make_domain("Corp"), make_domain("Cloud")
    office = Perimeter.objects.create(name="Office", folder=corp)
    cluster = Perimeter.objects.create(name="Cluster", folder=cloud)

    corp_audit = create_audit({"name": "Corp Q1", "perimeter": office, "framework": framework})
    _answer(corp_audit, [R.COMPLIANT, R.COMPLIANT, R.NON_COMPLIANT, R.NOT_APPLICABLE])
    deprecated = create_audit({"name": "Old", "perimeter": office, "framework": framework})
    deprecated.status = "deprecated"
    deprecated.save()
    _answer(deprecated, [R.NON_COMPLIANT] * 16)  # excluded from results and progress
    cloud_audit = create_audit({"name": "Cloud Q1", "perimeter": cluster, "framework": framework})
    _answer(cloud_audit, [R.PARTIALLY_COMPLIANT] * 8)

    def control(name: str, folder: Any, status: str, eta: datetime.date | None) -> None:
        AppliedControl.objects.create(name=name, folder=folder, status=status, eta=eta, ref_id=f"AC-{name}")

    control("C-late-1", corp, "to_do", _days(-5))
    control("C-late-2", corp, "in_progress", _days(-1))
    control("C-done-late", corp, "active", _days(-9))  # done: never overdue
    control("C-soon", corp, "to_do", _days(10))
    control("C-far", corp, "to_do", _days(60))
    control("K-late", cloud, "on_hold", _days(-3))

    Evidence.objects.create(name="E-old", folder=corp, ref_id="EVD-1", expiry_date=_days(-1))
    Evidence.objects.create(name="E-soon", folder=corp, ref_id="EVD-2", expiry_date=_days(30))
    Evidence.objects.create(name="E-later", folder=corp, ref_id="EVD-3", expiry_date=_days(31))
    Evidence.objects.create(name="K-old", folder=cloud, ref_id="EVD-4", expiry_date=_days(-40))

    corp_risks = RiskAssessment.objects.create(
        name="Corp risks", perimeter=office, folder=corp, risk_matrix=matrix, ref_id="RA-1"
    )
    _scenario(corp_risks, "Critical one", 4, 4, treatment="mitigate")  # level 3 Critical
    _scenario(corp_risks, "High one", 2, 3)  # level 2 High
    _scenario(corp_risks, "Medium one", 1, 2)  # level 1 Medium
    _scenario(corp_risks, "Unrated", -1, 2)
    cloud_risks = RiskAssessment.objects.create(
        name="Cloud risks",
        perimeter=cluster,
        folder=cloud,
        risk_matrix=matrix,
        ref_id="RA-1",
        risk_tolerance=0,
    )
    _scenario(cloud_risks, "Cloud medium", 1, 2, treatment="accept")  # Medium ≥ tolerance+1 → high

    analyst, reader = make_user("analyst@example.test"), make_user("reader@example.test")
    grant(analyst, corp, "Analyst")
    grant(reader, cloud, "Reader")
    assignment = RequirementAssignment.objects.create(
        compliance_assessment=corp_audit, folder=corp, status=RequirementAssignment.Status.IN_PROGRESS
    )
    assignment.assignees.set([analyst])
    RequirementAssignment.objects.create(
        compliance_assessment=corp_audit, folder=corp, status=RequirementAssignment.Status.CLOSED
    ).assignees.set([analyst])
    return {"corp": corp, "cloud": cloud, "analyst": analyst, "reader": reader}


def test_analyst_numbers(world, client_for):
    body = client_for(world["analyst"]).get(URL).json()
    assert body["today"] == "2027-03-10"
    audits = body["audits"]
    assert audits["count"] == 2
    assert audits["by_status"] == {"planned": 1, "deprecated": 1}
    assert audits["avg_progress"] == 33  # 4 of the 12 selected (IG core), the deprecated audit left out
    assert [a["name"] for a in audits["top"]] == ["Corp Q1"]
    assert audits["top"][0]["compliance_percentage"] == 18  # 2 compliant / (12 selected - 1 N/A)

    by_result = body["requirements"]["by_result"]
    assert by_result["compliant"] == 2 and by_result["non_compliant"] == 1
    assert by_result["not_applicable"] == 1 and by_result["not_assessed"] == 8
    assert by_result["partially_compliant"] == 0

    controls = body["controls"]
    assert controls["by_status"] == {"to_do": 3, "in_progress": 1, "active": 1}
    assert controls["overdue"]["count"] == 2
    assert [c["name"] for c in controls["overdue"]["items"]] == ["C-late-1", "C-late-2"]
    assert controls["upcoming"]["count"] == 1 and controls["upcoming"]["items"][0]["name"] == "C-soon"

    risks = body["risks"]
    assert risks["count"] == 4
    (matrix,) = risks["by_current_level"]
    assert {lv["name"]: lv["count"] for lv in matrix["levels"]} == {
        "Low": 0,
        "Medium": 1,
        "High": 1,
        "Critical": 1,
    }
    assert matrix["unrated"] == 1
    assert {(c["probability"], c["impact"]): c["count"] for c in matrix["cells"]} == {
        (4, 4): 1,
        (2, 3): 1,
        (1, 2): 1,
    }
    assert risks["high"]["count"] == 2
    assert [s["name"] for s in risks["high"]["items"]] == ["Critical one", "High one"]
    assert risks["by_treatment"]["mitigate"] == 1 and risks["by_treatment"]["open"] == 3

    assert body["evidences"] == {"expired": 1, "expiring_30d": 1}
    assert body["assignments"]["mine"] == {"count": 1, "by_status": {"in_progress": 1}}


def test_reader_numbers(world, client_for):
    body = client_for(world["reader"]).get(URL).json()
    assert body["audits"]["count"] == 1
    assert body["audits"]["avg_progress"] == 67  # 8 of 12
    assert body["requirements"]["by_result"]["partially_compliant"] == 8
    assert body["requirements"]["by_result"]["compliant"] == 0
    assert body["controls"]["overdue"]["count"] == 1
    assert body["controls"]["by_status"] == {"on_hold": 1}
    assert body["risks"]["count"] == 1
    assert body["risks"]["high"]["count"] == 1  # tolerance 0: Medium and above are high
    assert body["risks"]["by_treatment"]["accept"] == 1
    assert body["evidences"] == {"expired": 1, "expiring_30d": 0}
    assert body["assignments"]["mine"] == {"count": 0, "by_status": {}}


def test_admin_folder_filter(world, admin_client):
    everything = admin_client.get(URL).json()
    assert everything["audits"]["count"] == 3 and everything["risks"]["high"]["count"] == 3
    cloud = admin_client.get(URL, {"folder": str(world["cloud"].pk)}).json()
    assert cloud["folder"]["str"] == "Cloud"
    assert cloud["audits"]["count"] == 1 and cloud["controls"]["overdue"]["count"] == 1


def test_folder_must_be_viewable(world, client_for):
    client = client_for(world["reader"])
    for bad in (str(world["corp"].pk), "not-a-uuid"):
        response = client.get(URL, {"folder": bad})
        assert response.status_code == 400
        assert response.json() == {"folder": ["Object not found or not accessible."]}


def test_drill_down_filters_match_the_cards(world, client_for):
    client = client_for(world["analyst"])
    body = client.get(URL).json()
    high = client.get("/api/risk-scenarios/", {"high": "true"}).json()
    assert high["count"] == body["risks"]["high"]["count"]
    overdue = client.get("/api/applied-controls/", {"overdue": "true"}).json()
    assert overdue["count"] == body["controls"]["overdue"]["count"]
    expiring = client.get("/api/evidences/", {"expiring": "true"}).json()
    assert expiring["count"] == body["evidences"]["expiring_30d"]
    expired = client.get("/api/evidences/", {"expired": "true"}).json()
    assert expired["count"] == body["evidences"]["expired"]


def test_auditee_sees_only_assigned_work(world, make_user, client_for):
    auditee = make_user("au@example.test")
    grant(auditee, world["corp"], "Auditee")
    body = client_for(auditee).get(URL).json()
    assert body["audits"]["count"] == 0 and body["risks"]["count"] == 0
    assert body["controls"]["overdue"]["count"] == 2  # applied controls are V for auditees (§6.2)


# --- ADR-0006 clock --------------------------------------------------------------------------------

CLOCK = "/api/settings/clock/"


def test_clock_is_404_unless_enabled(admin_client):
    assert admin_client.post(CLOCK, {"offset_days": 3}, format="json").status_code == 404


@override_settings(E2E_CLOCK_ENABLED=True)
def test_clock_is_admin_only_and_moves_today(admin_client, make_user, client_for, monkeypatch):
    monkeypatch.undo()  # the real clock, so the offset shows
    user = make_user("u@example.test")
    assert client_for(user).post(CLOCK, {"offset_days": 3}, format="json").status_code == 403
    before = clock.today()
    response = admin_client.post(CLOCK, {"offset_days": 3}, format="json")
    assert response.status_code == 200
    assert response.json()["offset_days"] == 3
    assert clock.today() == before + datetime.timedelta(days=3)
    assert admin_client.post(CLOCK, {"offset_days": "x"}, format="json").status_code == 400
    admin_client.post(CLOCK, {"offset_days": 0}, format="json")
