"""AT-SEED-IDEMPOTENT (FR-PLT-10, Spec §13): seed twice → same counts; non-demo data untouched."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from core import controls, demo
from core.models import (
    AppliedControl,
    Asset,
    Evidence,
    EvidenceRevision,
    Perimeter,
    RequirementAssignment,
    RiskAssessment,
    RiskScenario,
)
from iam import rbac
from iam.models import User

pytestmark = pytest.mark.django_db

PASSWORD = "Demo-Pass-2026!"
URL = "/api/settings/demo-data/"


@pytest.fixture(autouse=True)
def _demo_settings(settings: Any, tmp_path: Any) -> None:
    settings.DEMO_PASSWORD = PASSWORD
    settings.ATTACHMENT_ROOT = str(tmp_path)


EXPECTED = {
    "domains": 2,
    "users": 5,
    "audits": 2,
    "assignments": 2,
    "applied_controls": 12,
    "evidences": 8,
    "assets": 8,
    "vulnerabilities": 6,
    "patches": 6,
    "threat_indicators": 4,
    "vendors": 6,
    "vendor_findings": 3,
    "risk_assessments": 1,
    "risk_scenarios": 8,
    "risk_snapshot_days": 365,
    "fair_scenarios": 3,
}


def test_seed_matches_the_spec(root, django_capture_on_commit_callbacks):
    counts = demo.seed()
    assert counts == EXPECTED
    assert AppliedControl.objects.filter(controls.overdue_q()).count() == 3
    from core import clock

    assert Evidence.objects.filter(expiry_date__lt=clock.today()).count() == 2
    assert EvidenceRevision.objects.exclude(attachment="").count() == 8
    assert Asset.objects.filter(type="PR").count() == 3
    assert {a.status for a in RequirementAssignment.objects.all()} == {"submitted", "in_progress"}
    current = sorted(RiskScenario.objects.values_list("current_level", flat=True))
    assert current.count(3) == 1 and current.count(2) == 2  # 1 Critical, 2 High (§13)
    assert Perimeter.objects.filter(name__in=["Office network", "Production cluster"]).count() == 2


def test_demo_users_and_roles(root, client_for):
    demo.seed()
    analyst = User.objects.get(email="analyst@demo.local")
    assert analyst.check_password(PASSWORD)
    assert rbac.is_admin(User.objects.get(email="admin@demo.local"))
    reader = User.objects.get(email="reader@demo.local")
    reader_view = client_for(reader).get("/api/compliance-assessments/").json()
    assert [a["name"] for a in reader_view["results"]] == ["Demo – Cloud audit"]
    auditee = User.objects.get(email="auditee@demo.local")
    mine = client_for(auditee).get("/api/requirement-assignments/mine/").json()
    assert [a["status"] for a in mine] == ["in_progress", "submitted"]


def test_seed_twice_and_reset_keep_counts_and_leave_other_data(
    root, make_domain, django_capture_on_commit_callbacks
):
    mine = make_domain("Production")
    Perimeter.objects.create(name="Keep me", folder=mine)
    AppliedControl.objects.create(name="Keep me too", folder=mine, ref_id="AC-1")
    first = demo.seed()
    assert demo.seed() == first  # no reset: nothing happens
    with django_capture_on_commit_callbacks(execute=True):
        again = demo.seed(reset_first=True)
    assert again == first == EXPECTED
    assert Perimeter.objects.filter(name="Keep me").exists()
    assert AppliedControl.objects.filter(name="Keep me too").exists()
    assert User.objects.filter(email__endswith="@demo.local").count() == 5


def test_reset_alone_removes_everything_demo(root):
    demo.seed()
    demo.reset()
    assert demo.summary() == dict.fromkeys(EXPECTED, 0)
    assert not demo.present()


def test_reset_removes_studies_and_analyses_added_in_a_demo_domain(root):
    """Someone trying the demo adds a BIA or an EBIOS study: they hold a demo perimeter (PROTECT)."""
    from ebios.models import EbiosStudy
    from resilience.models import BusinessImpactAnalysis

    demo.seed()
    perimeter = Perimeter.objects.filter(folder__name__startswith=demo.DEMO_PREFIX).first()
    matrix = RiskAssessment.objects.filter(folder__name__startswith=demo.DEMO_PREFIX).first().risk_matrix
    BusinessImpactAnalysis.objects.create(
        name="Added BIA", folder=perimeter.folder, perimeter=perimeter, risk_matrix=matrix
    )
    EbiosStudy.objects.create(
        name="Added study", folder=perimeter.folder, perimeter=perimeter, risk_matrix=matrix
    )
    demo.reset()
    assert not demo.present()
    assert not BusinessImpactAnalysis.objects.filter(name="Added BIA").exists()
    assert not EbiosStudy.objects.filter(name="Added study").exists()


def test_a_demo_administrator_can_reload_the_demo(root, client_for, settings):
    """Signed in as admin@demo.local, reloading used to delete the requester: a 409."""
    settings.DEMO_DATA_ENABLED = True
    demo.seed()
    admin = User.objects.get(email="admin@demo.local")
    response = client_for(admin).post("/api/settings/demo-data/")
    assert response.status_code == 201, response.content
    assert User.objects.filter(pk=admin.pk).exists()
    assert User.objects.filter(email__endswith="@demo.local").count() == 5


def test_command(root, capsys):
    call_command("seed_demo")
    assert "Demo data loaded" in capsys.readouterr().out
    call_command("seed_demo")
    assert "already loaded" in capsys.readouterr().out
    call_command("seed_demo", "--reset")
    assert demo.summary() == EXPECTED


def test_command_needs_a_password(root, settings):
    settings.DEMO_PASSWORD = ""
    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("seed_demo")


@override_settings(DEMO_DATA_ENABLED=True)
def test_endpoint_is_admin_only(root, admin_client, make_user, client_for):
    user = make_user("u@example.test")
    assert client_for(user).post(URL).status_code == 403
    assert client_for(user).get(URL).status_code == 403
    assert admin_client.get(URL).json() == {"enabled": True, "loaded": False}
    response = admin_client.post(URL)
    assert response.status_code == 201 and response.json() == EXPECTED
    assert admin_client.get(URL).json()["loaded"] is True


@override_settings(DEMO_DATA_ENABLED=False)
def test_endpoint_refuses_when_disabled(root, admin_client):
    assert admin_client.get(URL).json() == {"enabled": False, "loaded": False}
    response = admin_client.post(URL)
    assert response.status_code == 403
    assert "DEMO_DATA_ENABLED" in response.json()["detail"]
