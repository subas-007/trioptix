"""R2-7: the audit report (sections, gaps with their controls) and the X-ray quality checks."""

from __future__ import annotations

import datetime
import io
from typing import Any

import pytest
from rest_framework.test import APIClient

from conftest import grant
from core import audit_export
from core.compliance import create_audit
from core.models import (
    AppliedControl,
    ComplianceAssessment,
    Evidence,
    Perimeter,
    RequirementAssessment,
    RiskAssessment,
    RiskScenario,
)
from global_settings.models import FeatureFlags
from library import services
from library.models import Framework, RiskMatrix, StoredLibrary

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
R = RequirementAssessment.Result


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def demo(db: Any) -> None:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))


@pytest.fixture
def audit(corp: Any, demo: None) -> ComplianceAssessment:
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1 audit", "perimeter": perimeter, "framework": Framework.objects.get()})


def _items(audit: ComplianceAssessment) -> list[RequirementAssessment]:
    return list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)
        .select_related("requirement")
        .order_by("requirement__order_id")
    )


# --- the report ---------------------------------------------------------------------------------


def test_report_numbers_equal_the_dashboard(admin_client, admin_user, audit, corp):
    from openpyxl import load_workbook

    items = _items(audit)
    for ra, result in zip(
        items,
        [R.COMPLIANT, R.COMPLIANT, R.NON_COMPLIANT, R.PARTIALLY_COMPLIANT, R.NOT_APPLICABLE],
        strict=False,
    ):
        ra.result = result
        ra.save()
    items[5].selected = False  # out of scope: neither counted nor a gap
    items[5].result = R.NON_COMPLIANT
    items[5].save()
    control = AppliedControl.objects.create(
        name="Patch servers", folder=corp, status="in_progress", eta=datetime.date(2027, 6, 1)
    )
    control.owner.add(admin_user)
    items[2].applied_controls.add(control)

    figures = admin_client.get(f"/api/compliance-assessments/{audit.pk}/metrics/").json()
    dashboard = admin_client.get("/api/analytics/overview/").json()
    tile = next(a for a in dashboard["audits"]["top"] if a["id"] == str(audit.pk))
    assert tile["progress"] == figures["progress"]
    assert tile["compliance_percentage"] == figures["compliance_percentage"]

    resp = admin_client.get(f"/api/compliance-assessments/{audit.pk}/export/xlsx/")
    assert resp.status_code == 200
    book = load_workbook(io.BytesIO(resp.content))
    assert book.sheetnames == ["Summary", "Sections", "Gaps", "Requirements"]
    summary = {row[0].value: row[1].value for row in book["Summary"].iter_rows()}
    assert summary["Progress"] == f"{tile['progress']}%"
    assert summary["Compliance"] == f"{tile['compliance_percentage']}%"
    assert summary["Requirements in scope"] == str(figures["assessable_count"])

    header, *sections = list(book["Sections"].iter_rows(values_only=True))
    assert sum(s[1] for s in sections) == figures["assessable_count"]
    for key, count in figures["results"].items():
        col = header.index(audit_export.RESULT_LABELS[key])
        assert sum(s[col] for s in sections) == count, key

    _, *gaps = list(book["Gaps"].iter_rows(values_only=True))
    assert len(gaps) == figures["results"]["non_compliant"] + figures["results"]["partially_compliant"] == 2
    gap = next(g for g in gaps if g[0] == items[2].requirement.ref_id)
    assert "Patch servers" in gap[5] and "In progress" in gap[5] and "ETA 2027-06-01" in gap[5]
    assert str(admin_user) in gap[5]
    other = next(g for g in gaps if g[0] == items[3].requirement.ref_id)
    assert other[5] == "No control"

    pdf = admin_client.get(f"/api/compliance-assessments/{audit.pk}/export/pdf/")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_report_sections_follow_what_the_caller_sees(audit, corp, make_user, client_for, make_domain):
    outsider = make_user()
    grant(outsider, make_domain("Elsewhere"), "Reader")
    assert client_for(outsider).get(f"/api/compliance-assessments/{audit.pk}/export/xlsx/").status_code == 404


# --- X-ray --------------------------------------------------------------------------------------


@pytest.fixture
def risks(corp: Any, demo: None) -> RiskAssessment:
    perimeter = Perimeter.objects.create(name="Lab", folder=corp)
    return RiskAssessment.objects.create(
        name="Lab risks", perimeter=perimeter, folder=corp, risk_matrix=RiskMatrix.objects.get()
    )


def _found(client: APIClient, query: str = "") -> dict[str, dict[str, Any]]:
    resp = client.get(f"/api/xray/{query}")
    assert resp.status_code == 200, resp.content
    return {c["key"]: c for c in resp.json()}


def _names(check: dict[str, Any]) -> set[str]:
    return {i["name"] for i in check["items"]}


def test_xray_finds_each_gap_and_links_to_it(admin_client, admin_user, audit, risks, corp):
    items = _items(audit)
    bare, with_evidence, via_control, unanswered = items[0], items[1], items[2], items[3]
    for ra in (bare, with_evidence, via_control):
        ra.result = R.COMPLIANT
        ra.save()
    proof = Evidence.objects.create(name="Proof", folder=corp)
    with_evidence.evidences.add(proof)
    backed = AppliedControl.objects.create(name="Backed", folder=corp, status="active")
    backed.evidences.add(proof)
    backed.owner.add(admin_user)
    via_control.applied_controls.add(backed)

    no_owner = AppliedControl.objects.create(name="Nobody", folder=corp, status="active")
    no_eta = AppliedControl.objects.create(name="Someday", folder=corp, status="to_do")
    no_eta.owner.add(admin_user)
    planned = AppliedControl.objects.create(
        name="Planned", folder=corp, status="to_do", eta=datetime.date(2027, 1, 1)
    )
    planned.owner.add(admin_user)
    AppliedControl.objects.create(name="Retired", folder=corp, status="deprecated")

    def scenario(name: str, treatment: str) -> RiskScenario:
        return RiskScenario.objects.create(risk_assessment=risks, folder=corp, name=name, treatment=treatment)

    scenario("Still open", "open")
    scenario("Mitigate, no control", "mitigate")
    scenario("Mitigated", "mitigate").applied_controls.add(planned)
    scenario("Accepted", "accept")

    found = _found(admin_client)
    assert list(found) == [
        "requirements_without_evidence",
        "controls_without_owner",
        "controls_without_eta",
        "scenarios_without_treatment",
    ]
    req = found["requirements_without_evidence"]
    assert req["count"] == 1 and req["items"][0]["id"] == str(bare.pk)
    assert req["items"][0]["model"] == "requirement-assessments" and req["items"][0]["context"] == "Q1 audit"
    assert unanswered.pk not in {i["id"] for i in req["items"]}
    assert "Nobody" in _names(found["controls_without_owner"])
    assert {"Backed", "Someday", "Planned", "Retired"}.isdisjoint(_names(found["controls_without_owner"]))
    assert _names(found["controls_without_eta"]) == {"Someday"}
    eta_item = found["controls_without_eta"]["items"][0]
    assert eta_item == {
        "model": "applied-controls",
        "id": str(no_eta.pk),
        "ref_id": no_eta.ref_id,
        "name": "Someday",
        "context": "",
    }
    assert _names(found["scenarios_without_treatment"]) == {"Still open", "Mitigate, no control"}
    # Every finding opens: the link it gives is the object's own detail endpoint.
    for check in found.values():
        for item in check["items"]:
            assert admin_client.get(f"/api/{item['model']}/{item['id']}/").status_code == 200

    # Fixing a finding removes it.
    no_owner.owner.add(admin_user)
    assert "Nobody" not in _names(_found(admin_client)["controls_without_owner"])

    # A deprecated audit is nobody's work.
    audit.status = "deprecated"
    audit.save()
    assert _found(admin_client)["requirements_without_evidence"]["count"] == 0


def test_xray_scope_folder_and_modules(audit, risks, corp, make_domain, make_user, client_for, admin_client):
    AppliedControl.objects.create(name="Corp control", folder=corp, status="to_do")
    other = make_domain("Other")
    AppliedControl.objects.create(name="Other control", folder=other, status="to_do")

    reader = make_user()
    grant(reader, other, "Reader")
    seen = _found(client_for(reader))
    assert _names(seen["controls_without_eta"]) == {"Other control"}
    assert seen["requirements_without_evidence"]["count"] == 0

    only_other = _found(admin_client, f"?folder={other.pk}")
    assert _names(only_other["controls_without_eta"]) == {"Other control"}
    assert admin_client.get(f"/api/xray/?folder={corp.pk}x").status_code == 400
    assert client_for(reader).get(f"/api/xray/?folder={corp.pk}").status_code == 400

    flags = FeatureFlags.load()
    flags.value = {**(flags.value or {}), "risk": False, "compliance": False}
    flags.save()
    assert list(_found(admin_client)) == ["controls_without_owner", "controls_without_eta"]
