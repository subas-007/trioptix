"""R2-3 (docs/13 exit gate): risk acceptances, security exceptions, incidents, findings."""

from __future__ import annotations

import datetime
from typing import Any

import pytest

from conftest import grant
from core import clock
from core.models import AppliedControl, Perimeter, RiskAssessment, RiskScenario
from governance.models import Finding, FindingsAssessment, Incident, RiskAcceptance, SecurityException
from governance.views import expire_exceptions
from library import services
from library.models import RiskMatrix, StoredLibrary
from notifications.models import Notification

pytestmark = pytest.mark.django_db

URN = "urn:demo:risk:library:demo-security-baseline"
RA = "/api/risk-acceptances/"
SE = "/api/security-exceptions/"
FUTURE = (datetime.date.today() + datetime.timedelta(days=90)).isoformat()


@pytest.fixture
def world(make_domain: Any, make_user: Any, client_for: Any) -> dict[str, Any]:
    services.import_library(StoredLibrary.objects.get(urn=URN))
    corp, other = make_domain("Corp"), make_domain("Other")
    people = {
        "analyst": make_user(),
        "approver": make_user(),
        "approver2": make_user(),
        "outsider_approver": make_user(),
        "reader": make_user(),
    }
    grant(people["analyst"], corp, "Analyst")
    grant(people["approver"], corp, "Approver")
    grant(people["approver2"], corp, "Approver")
    grant(people["outsider_approver"], other, "Approver")
    grant(people["reader"], corp, "Reader")

    def scenario(folder: Any, name: str) -> RiskScenario:
        perimeter = Perimeter.objects.create(name=f"P {name}", folder=folder)
        ra = RiskAssessment.objects.create(
            name=f"RA {name}", perimeter=perimeter, folder=folder, risk_matrix=RiskMatrix.objects.get()
        )
        return RiskScenario.objects.create(name=name, risk_assessment=ra, folder=folder)

    return {
        "corp": corp,
        "other": other,
        **people,
        "scenario": scenario(corp, "Ransomware"),
        "other_scenario": scenario(other, "Flood"),
        "c": {k: client_for(v) for k, v in people.items()},
    }


def _draft(world: dict[str, Any], **extra: Any) -> dict[str, Any]:
    body = {
        "name": "Accept legacy VPN",
        "folder": str(world["corp"].pk),
        "risk_scenarios": [str(world["scenario"].pk)],
        "approver": str(world["approver"].pk),
        "expiry_date": FUTURE,
        **extra,
    }
    res = world["c"]["analyst"].post(RA, body, format="json")
    assert res.status_code == 201, res.content
    return res.json()  # type: ignore[no-any-return]


# --- risk acceptances --------------------------------------------------------------------------------


def test_request_then_approve(world: dict[str, Any], django_capture_on_commit_callbacks: Any) -> None:
    acc = _draft(world)
    assert acc["state"] == "created" and acc["requested_by"]["id"] == str(world["analyst"].pk)
    with django_capture_on_commit_callbacks(execute=True):
        sub = world["c"]["analyst"].post(f"{RA}{acc['id']}/submit/")
    assert sub.status_code == 200 and sub.json()["state"] == "submitted"
    assert Notification.objects.filter(user=world["approver"], kind="risk_acceptance.submitted").exists()

    detail = world["c"]["approver"].get(f"{RA}{acc['id']}/").json()
    assert detail["permissions"]["actions"] == ["accept", "reject"]
    assert world["c"]["approver"].post(f"{RA}{acc['id']}/accept/", {}, format="json").status_code == 400
    with django_capture_on_commit_callbacks(execute=True):
        ok = world["c"]["approver"].post(
            f"{RA}{acc['id']}/accept/", {"justification": "Replaced in Q3"}, format="json"
        )
    assert ok.status_code == 200, ok.content
    assert ok.json()["state"] == "accepted" and ok.json()["justification"] == "Replaced in Q3"
    assert Notification.objects.filter(user=world["analyst"], kind="risk_acceptance.accepted").exists()

    # The scenario shows it; its risk assessment is locked (Spec §6.9).
    scen = world["c"]["analyst"].get(f"/api/risk-scenarios/{world['scenario'].pk}/").json()
    assert scen["acceptance"]["id"] == acc["id"] and scen["acceptance"]["expired"] is False
    assert RiskAssessment.objects.get(pk=world["scenario"].risk_assessment_id).is_locked

    # Decided: no edits, no second decision; the approver may revoke.
    assert world["c"]["analyst"].patch(f"{RA}{acc['id']}/", {"name": "x"}, format="json").status_code == 409
    again = world["c"]["approver"].post(f"{RA}{acc['id']}/reject/", {"justification": "no"}, format="json")
    assert again.status_code == 409
    assert world["c"]["approver"].post(f"{RA}{acc['id']}/revoke/").json()["state"] == "revoked"
    assert (
        world["c"]["analyst"].get(f"/api/risk-scenarios/{world['scenario'].pk}/").json()["acceptance"] is None
    )


def test_only_the_named_approver_in_their_domain(world: dict[str, Any]) -> None:
    # An approver of another domain cannot be named, and cannot see the acceptance.
    res = world["c"]["analyst"].post(
        RA,
        {
            "name": "X",
            "folder": str(world["corp"].pk),
            "risk_scenarios": [str(world["scenario"].pk)],
            "approver": str(world["outsider_approver"].pk),
        },
        format="json",
    )
    assert res.status_code == 400 and "approver" in res.json()
    # An analyst is no approver either.
    res = world["c"]["analyst"].post(
        RA,
        {
            "name": "Y",
            "folder": str(world["corp"].pk),
            "risk_scenarios": [str(world["scenario"].pk)],
            "approver": str(world["analyst"].pk),
        },
        format="json",
    )
    assert res.status_code == 400
    # Another domain's scenario cannot be covered.
    res = world["c"]["analyst"].post(
        RA,
        {"name": "Z", "folder": str(world["corp"].pk), "risk_scenarios": [str(world["other_scenario"].pk)]},
        format="json",
    )
    assert res.status_code == 400

    acc = _draft(world)
    world["c"]["analyst"].post(f"{RA}{acc['id']}/submit/")
    body = {"justification": "ok"}
    assert (
        world["c"]["outsider_approver"].post(f"{RA}{acc['id']}/accept/", body, format="json").status_code
        == 404
    )
    assert world["c"]["approver2"].post(f"{RA}{acc['id']}/accept/", body, format="json").status_code == 403
    assert world["c"]["analyst"].post(f"{RA}{acc['id']}/accept/", body, format="json").status_code == 403
    assert world["c"]["reader"].post(f"{RA}{acc['id']}/submit/").status_code == 403


def test_submit_needs_approver_scenarios_and_future_expiry(world: dict[str, Any]) -> None:
    acc = _draft(world, approver=None, expiry_date=None)
    res = world["c"]["analyst"].post(f"{RA}{acc['id']}/submit/")
    assert res.status_code == 400 and {"approver", "expiry_date"} <= set(res.json())
    # Justification is the approver's: a PATCH cannot set it.
    world["c"]["analyst"].patch(f"{RA}{acc['id']}/", {"justification": "mine"}, format="json")
    assert RiskAcceptance.objects.get(pk=acc["id"]).justification == ""


def test_expired_acceptance_shows_expired(world: dict[str, Any]) -> None:
    acc = _draft(world)
    world["c"]["analyst"].post(f"{RA}{acc['id']}/submit/")
    world["c"]["approver"].post(f"{RA}{acc['id']}/accept/", {"justification": "ok"}, format="json")
    RiskAcceptance.objects.filter(pk=acc["id"]).update(expiry_date=clock.today() - datetime.timedelta(days=1))
    detail = world["c"]["analyst"].get(f"{RA}{acc['id']}/").json()
    assert detail["state"] == "accepted" and detail["effective_state"] == "expired" and detail["expired"]
    assert [r["id"] for r in world["c"]["analyst"].get(f"{RA}?expired=true").json()["results"]] == [acc["id"]]
    scen = world["c"]["analyst"].get(f"/api/risk-scenarios/{world['scenario'].pk}/").json()
    assert scen["acceptance"]["expired"] is True


# --- security exceptions -----------------------------------------------------------------------------


def test_exception_approval_and_expiry(world: dict[str, Any]) -> None:
    control = AppliedControl.objects.create(name="MFA", folder=world["corp"])
    res = world["c"]["analyst"].post(
        SE,
        {
            "name": "No MFA on kiosk",
            "folder": str(world["corp"].pk),
            "approver": str(world["approver"].pk),
            "applied_controls": [str(control.pk)],
            "expiration_date": FUTURE,
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    se = res.json()
    assert se["ref_id"] == "SE-1" and se["status"] == "draft"
    url = f"{SE}{se['id']}/"
    assert world["c"]["analyst"].patch(url, {"status": "approved"}, format="json").status_code == 400
    assert world["c"]["analyst"].patch(url, {"status": "in_review"}, format="json").status_code == 200
    assert world["c"]["analyst"].patch(url, {"status": "approved"}, format="json").status_code == 400
    assert "approved" not in world["c"]["analyst"].get(url).json()["next_statuses"]
    # Approving is the named approver's action; Approvers only view otherwise.
    assert world["c"]["approver"].patch(url, {"name": "x"}, format="json").status_code == 403
    assert world["c"]["analyst"].post(f"{url}approve/").status_code == 403
    assert world["c"]["approver2"].post(f"{url}approve/").status_code == 403
    assert world["c"]["outsider_approver"].post(f"{url}approve/").status_code == 404
    assert world["c"]["approver"].get(url).json()["permissions"]["actions"] == ["approve"]
    ok = world["c"]["approver"].post(f"{url}approve/")
    assert ok.status_code == 200 and ok.json()["status"] == "approved", ok.content
    assert world["c"]["approver"].post(f"{url}approve/").status_code == 409


def test_exception_approved_by_named_admin_then_expires(
    world: dict[str, Any], admin_user: Any, admin_client: Any
) -> None:
    obj = SecurityException.objects.create(
        name="Legacy TLS",
        folder=world["corp"],
        approver=admin_user,
        status="in_review",
        expiration_date=clock.today() + datetime.timedelta(days=10),
    )
    res = admin_client.post(f"{SE}{obj.pk}/approve/")
    assert res.status_code == 200, res.content
    assert res.json()["approved_at"]
    bad = admin_client.patch(f"{SE}{obj.pk}/", {"severity": 3}, format="json")
    assert bad.status_code == 400
    assert expire_exceptions(clock.today() + datetime.timedelta(days=11)) == 1
    assert SecurityException.objects.get(pk=obj.pk).status == "expired"


# --- incidents ---------------------------------------------------------------------------------------


def test_incident_timeline(world: dict[str, Any]) -> None:
    c = world["c"]["analyst"]
    res = c.post(
        "/api/incidents/",
        {
            "name": "Phishing wave",
            "folder": str(world["corp"].pk),
            "severity": 3,
            "qualifications": ["integrity", "confidentiality"],
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    inc = res.json()
    assert inc["ref_id"] == "INC-1" and inc["qualifications"] == ["confidentiality", "integrity"]
    url = f"/api/incidents/{inc['id']}/"
    assert [e["entry_type"] for e in c.get(f"{url}timeline/").json()] == ["detection"]

    c.patch(url, {"status": "ongoing", "severity": 2}, format="json")
    types = [e["entry_type"] for e in c.get(f"{url}timeline/").json()]
    assert set(types) == {"detection", "status_changed", "severity_changed"}

    past = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=3)).isoformat()
    ok = c.post(
        f"{url}timeline/",
        {"entry": "Blocked sender domain", "entry_type": "mitigation", "timestamp": past},
        format="json",
    )
    assert ok.status_code == 201 and ok.json()["author"]["id"] == str(world["analyst"].pk)
    auto = c.post(f"{url}timeline/", {"entry": "x", "entry_type": "status_changed"}, format="json")
    assert auto.status_code == 400
    future = (datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=1)).isoformat()
    assert c.post(f"{url}timeline/", {"entry": "x", "timestamp": future}, format="json").status_code == 400

    reader = world["c"]["reader"]
    assert len(reader.get(f"{url}timeline/").json()) == 4
    assert reader.post(f"{url}timeline/", {"entry": "x"}, format="json").status_code == 403
    assert world["c"]["outsider_approver"].get(f"{url}timeline/").status_code == 404
    assert Incident.objects.get().timeline.count() == 4


# --- findings ----------------------------------------------------------------------------------------


def test_findings_under_their_assessment(world: dict[str, Any]) -> None:
    c = world["c"]["analyst"]
    fa = c.post(
        "/api/findings-assessments/",
        {"name": "Pentest 2026", "folder": str(world["corp"].pk), "category": "pentest"},
        format="json",
    )
    assert fa.status_code == 201, fa.content
    fid = fa.json()["id"]
    for name, status in (("SQLi", "identified"), ("XSS", "resolved")):
        res = c.post(
            "/api/findings/",
            {
                "name": name,
                "findings_assessment": fid,
                "severity": 3,
                "status": status,
                "due_date": "2020-01-01",
            },
            format="json",
        )
        assert res.status_code == 201, res.content
    first = Finding.objects.get(name="SQLi")
    assert first.folder_id == world["corp"].pk and first.ref_id == "FND-1"
    detail = c.get(f"/api/findings-assessments/{fid}/").json()
    assert detail["findings_count"] == 2 and detail["open_findings"] == 1
    open_rows = c.get(f"/api/findings/?findings_assessment={fid}&open=true").json()["results"]
    assert [r["name"] for r in open_rows] == ["SQLi"] and open_rows[0]["overdue"] is True
    other = FindingsAssessment.objects.create(name="Other audit", folder=world["other"])
    moved = c.patch(f"/api/findings/{first.pk}/", {"findings_assessment": str(other.pk)}, format="json")
    assert moved.status_code == 400
