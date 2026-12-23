"""AT-CTL-* (FR-CTL-01…06; Spec §6.6, §7.9, §7.12; LG-14, LG-15)."""

from __future__ import annotations

import datetime
from typing import Any

import pytest

from conftest import grant
from core import clock, controls
from core.compliance import create_audit
from core.models import AppliedControl, Perimeter, RequirementAssessment
from library import services
from library.models import Framework, ReferenceControl, StoredLibrary

pytestmark = pytest.mark.django_db

URL = "/api/applied-controls/"
DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
TODAY = datetime.date(2027, 3, 10)


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def other(make_domain: Any) -> Any:
    return make_domain("Other")


def _create(client: Any, folder: Any, **extra: Any) -> Any:
    return client.post(URL, {"name": "MFA", "folder": str(folder.pk), **extra}, format="json")


# --- LG-14 quadrant: 25 cells + 2 null cases ------------------------------------------------------

QUADRANT_TABLE = {
    1: ["fill_in", "fill_in", "fill_in", "questionable", "questionable"],
    2: ["fill_in", "fill_in", "fill_in", "questionable", "questionable"],
    3: ["quick_win", "quick_win", "major_project", "major_project", "major_project"],
    4: ["quick_win", "quick_win", "major_project", "major_project", "major_project"],
    5: ["quick_win", "quick_win", "major_project", "major_project", "major_project"],
}
EFFORTS = ["XS", "S", "M", "L", "XL"]


@pytest.mark.parametrize(
    ("impact", "effort", "expected"),
    [(i, e, QUADRANT_TABLE[i][n]) for i in QUADRANT_TABLE for n, e in enumerate(EFFORTS)]
    + [(None, "M", None), (3, "", None)],
)
def test_quadrant_truth_table(impact, effort, expected, corp):
    assert controls.quadrant(effort, impact) == expected
    # The SQL expression used by the list filter agrees with the Python rule.
    obj = AppliedControl.objects.create(name="Q", folder=corp, effort=effort, control_impact=impact)
    annotated = AppliedControl.objects.annotate(q=controls.quadrant_expression()).get(pk=obj.pk)
    assert annotated.q == expected


# --- LG-15 overdue -------------------------------------------------------------------------------

YESTERDAY = TODAY - datetime.timedelta(days=1)


@pytest.mark.parametrize(
    ("eta", "status", "overdue"),
    [
        (None, "to_do", False),
        (YESTERDAY, "to_do", True),
        (YESTERDAY, "active", False),
        (YESTERDAY, "deprecated", False),
        (TODAY, "in_progress", False),
        (YESTERDAY, "degraded", True),
    ],
)
def test_overdue_truth_table(eta, status, overdue, admin_client, corp):
    assert controls.is_overdue(eta, status) is overdue
    obj = AppliedControl.objects.create(name="O", folder=corp, eta=eta, status=status)
    assert admin_client.get(f"{URL}{obj.pk}/").json()["is_overdue"] is overdue
    listed = {r["id"] for r in admin_client.get(f"{URL}?overdue=true").json()["results"]}
    assert (str(obj.pk) in listed) is overdue


# --- FR-CTL-01/02/04 create and validation ---------------------------------------------------------


def test_create_ref_ids_and_unique_names(admin_client, corp, other):
    first = _create(admin_client, corp)
    assert first.status_code == 201, first.content
    body = first.json()
    assert body["ref_id"] == "AC-1" and body["status"] == "--" and body["quadrant"] is None
    assert body["progress_field"] == 0 and body["requirements_count"] == 0
    assert _create(admin_client, corp, name="Backups").json()["ref_id"] == "AC-2"
    dup = _create(admin_client, corp, name="mfa")
    assert dup.status_code == 400
    assert dup.json()["name"] == ["An applied control with this name already exists in this domain."]
    # The same name in another domain is fine, and ref_ids count per domain.
    elsewhere = _create(admin_client, other)
    assert elsewhere.status_code == 201 and elsewhere.json()["ref_id"] == "AC-1"


def test_folder_must_be_a_domain(admin_client, root):
    resp = _create(admin_client, root)
    assert resp.status_code == 400 and "folder" in resp.json()


def test_prefill_from_reference_control(admin_client, corp, root):
    ref = ReferenceControl.objects.create(
        name="Multi-factor authentication",
        folder=root,
        category="technical",
        csf_function="protect",
        urn="urn:t:risk:reference_control:mfa",
    )
    resp = admin_client.post(URL, {"folder": str(corp.pk), "reference_control": str(ref.pk)}, format="json")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["name"] == "Multi-factor authentication"
    assert (body["category"], body["csf_function"]) == ("technical", "protect")
    assert body["reference_control"]["id"] == str(ref.pk)
    typed = admin_client.post(
        URL,
        {"folder": str(corp.pk), "reference_control": str(ref.pk), "name": "Our MFA", "category": "process"},
        format="json",
    ).json()
    assert (typed["name"], typed["category"], typed["csf_function"]) == ("Our MFA", "process", "protect")


def test_name_required_without_reference(admin_client, corp):
    resp = admin_client.post(URL, {"folder": str(corp.pk)}, format="json")
    assert resp.status_code == 400
    assert resp.json()["name"] == ["Give a name or choose a reference control."]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("link", "javascript:alert(1)"),
        ("link", "ftp://example.test/file"),
        ("cost", {"build": -1, "run": 0}),
        ("cost", {"build": "a lot"}),
        ("cost", {"build": 1, "other": 2}),
        ("progress_field", 101),
        ("progress_field", -1),
        ("priority", 5),
        ("control_impact", 6),
        ("effort", "XXL"),
        ("status", "done"),
    ],
)
def test_field_validation(field, value, admin_client, corp):
    resp = _create(admin_client, corp, **{field: value})
    assert resp.status_code == 400 and field in resp.json(), resp.content


def test_valid_fields_and_computed_values(admin_client, corp):
    resp = _create(
        admin_client,
        corp,
        link="https://wiki.example.test/mfa",
        cost={"build": 1200.5, "run": 30},
        progress_field=40,
        priority=1,
        effort="S",
        control_impact=4,
        eta="2027-03-01",
        status="in_progress",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["quadrant"] == "quick_win" and body["is_overdue"] is True
    assert body["cost"] == {"build": 1200.5, "run": 30}
    filtered = admin_client.get(f"{URL}?quadrant=quick_win").json()["results"]
    assert [r["id"] for r in filtered] == [body["id"]]
    assert admin_client.get(f"{URL}?quadrant=fill_in").json()["count"] == 0


def test_choice_endpoints(admin_client):
    statuses = [c["value"] for c in admin_client.get("/api/applied-controls/status/").json()]
    assert statuses == ["--", "to_do", "in_progress", "on_hold", "active", "degraded", "deprecated"]
    assert [c["value"] for c in admin_client.get("/api/applied-controls/priority/").json()] == [1, 2, 3, 4]
    assert [c["value"] for c in admin_client.get("/api/applied-controls/effort/").json()] == EFFORTS


# --- FR-CTL-05 todo and duplicate ------------------------------------------------------------------


def test_todo_lists_overdue_and_upcoming(admin_client, corp, make_user, client_for, other):
    day = datetime.timedelta(days=1)
    late = AppliedControl.objects.create(name="Late", folder=corp, eta=TODAY - 3 * day, status="to_do")
    later = AppliedControl.objects.create(name="Later", folder=corp, eta=TODAY - day, status="degraded")
    AppliedControl.objects.create(name="Done late", folder=corp, eta=TODAY - day, status="active")
    soon = AppliedControl.objects.create(name="Soon", folder=corp, eta=TODAY, status="to_do")
    edge = AppliedControl.objects.create(name="Edge", folder=corp, eta=TODAY + 30 * day)
    AppliedControl.objects.create(name="Far", folder=corp, eta=TODAY + 31 * day)
    AppliedControl.objects.create(name="Hidden", folder=other, eta=TODAY - day)
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    body = client_for(analyst).get(f"{URL}todo/").json()
    assert body["today"] == TODAY.isoformat()
    assert [r["id"] for r in body["overdue"]] == [str(late.pk), str(later.pk)]
    assert [r["id"] for r in body["upcoming"]] == [str(soon.pk), str(edge.pk)]
    assert admin_client.get(f"{URL}?upcoming=true").json()["count"] == 2


def test_duplicate(admin_client, corp, other, make_user, client_for, admin_user):
    source = _create(admin_client, corp, owner=[str(admin_user.pk)], effort="L", control_impact=2).json()
    copy = admin_client.post(f"{URL}{source['id']}/duplicate/")
    assert copy.status_code == 201, copy.content
    body = copy.json()
    assert body["name"] == "MFA (copy)" and body["ref_id"] == "AC-2"
    assert body["owner"] == source["owner"] and body["quadrant"] == "questionable"
    again = admin_client.post(f"{URL}{source['id']}/duplicate/").json()
    assert again["name"] == "MFA (copy 2)"
    reader = make_user()
    grant(reader, corp, "Reader")
    assert client_for(reader).post(f"{URL}{source['id']}/duplicate/").status_code == 403
    stranger = make_user()
    grant(stranger, other, "Analyst")
    assert client_for(stranger).post(f"{URL}{source['id']}/duplicate/").status_code == 404


# --- FR-CTL-06 links from requirements, baseline ---------------------------------------------------


@pytest.fixture
def audit(corp: Any) -> Any:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1", "perimeter": perimeter, "framework": Framework.objects.get()})


def test_requirements_link_controls(admin_client, audit, corp, other, make_user, client_for):
    control = AppliedControl.objects.create(name="MFA", folder=corp)
    foreign = AppliedControl.objects.create(name="Secret", folder=other)
    ras = list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)
    )
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    client = client_for(analyst)
    for ra in ras[:2]:
        resp = client.patch(
            f"/api/requirement-assessments/{ra.pk}/", {"applied_controls": [str(control.pk)]}, format="json"
        )
        assert resp.status_code == 200, resp.content
        assert resp.json()["applied_controls"] == [{"id": str(control.pk), "str": "MFA"}]
    denied = client.patch(
        f"/api/requirement-assessments/{ras[2].pk}/", {"applied_controls": [str(foreign.pk)]}, format="json"
    )
    assert denied.status_code == 400
    assert denied.json()["applied_controls"] == ["Object not found or not accessible."]
    assert client.get(f"{URL}{control.pk}/").json()["requirements_count"] == 2
    ordered = client.get(f"{URL}?ordering=-requirements_count").json()["results"]
    assert ordered[0]["id"] == str(control.pk)


def test_baseline_copies_controls(admin_client, audit, corp):
    control = AppliedControl.objects.create(name="MFA", folder=corp)
    ra = RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__assessable=True
    ).first()
    assert ra is not None
    ra.applied_controls.add(control)
    second = admin_client.post(
        "/api/compliance-assessments/",
        {
            "name": "Q2",
            "perimeter": str(audit.perimeter_id),
            "framework": str(audit.framework_id),
            "baseline": str(audit.pk),
        },
        format="json",
    )
    assert second.status_code == 201, second.content
    copied = RequirementAssessment.objects.get(
        compliance_assessment_id=second.json()["id"], requirement=ra.requirement
    )
    assert list(copied.applied_controls.all()) == [control]


def test_quadrant_choices_and_rights(admin_client, corp, make_user, client_for):
    values = [c["value"] for c in admin_client.get("/api/applied-controls/quadrant/").json()]
    assert values == ["quick_win", "major_project", "fill_in", "questionable"]
    control = AppliedControl.objects.create(name="X", folder=corp)
    assert admin_client.get(f"{URL}{control.pk}/").json()["permissions"]["duplicate"] is True
    reader = make_user()
    grant(reader, corp, "Reader")
    rights = client_for(reader).get(f"{URL}{control.pk}/").json()["permissions"]
    assert rights == {"change": False, "delete": False, "duplicate": False}


def test_create_with_links_as_the_form_sends_them(admin_client, corp, admin_user):
    """Regression: the UI sends every many-to-many field, empty or not, on create."""
    from core.models import Evidence

    proof = Evidence.objects.create(name="Proof", folder=corp)
    resp = _create(
        admin_client, corp, owner=[str(admin_user.pk)], filtering_labels=[], evidences=[str(proof.pk)]
    )
    assert resp.status_code == 201, resp.content
    assert [e["id"] for e in resp.json()["evidences"]] == [str(proof.pk)]
    copy = admin_client.post(f"{URL}{resp.json()['id']}/duplicate/").json()
    assert [e["id"] for e in copy["evidences"]] == [str(proof.pk)]
    assert _create(admin_client, corp, name="Bare", evidences=[]).status_code == 201


def test_search_matches_the_reference_control(admin_client, corp, root):
    """UAT-UI-06 (dry run D-09): "MFA" finds the control made from RC-MFA."""
    ref = ReferenceControl.objects.create(
        name="Multi-factor authentication",
        ref_id="RC-MFA",
        folder=root,
        category="technical",
        urn="urn:t:risk:reference_control:mfa2",
    )
    made = admin_client.post(URL, {"folder": str(corp.pk), "reference_control": str(ref.pk)}, format="json")
    assert made.status_code == 201, made.content
    admin_client.post(URL, {"folder": str(corp.pk), "name": "Unrelated"}, format="json")
    found = admin_client.get(f"{URL}?search=MFA").json()["results"]
    assert [r["id"] for r in found] == [made.json()["id"]]
