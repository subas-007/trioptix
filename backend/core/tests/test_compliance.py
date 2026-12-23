"""AT-CMP-CREATE / AT-CMP-IG / AT-CMP-BASELINE (FR-CMP-01…04, 07; Spec §6.5, §7.5)."""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from django.utils import timezone

from conftest import grant
from core.models import ComplianceAssessment, Perimeter, RequirementAssessment
from library import services
from library.models import Framework, StoredLibrary

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
URL = "/api/compliance-assessments/"


@pytest.fixture
def framework(root: Any) -> Framework:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    return Framework.objects.get()


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def perimeter(corp: Any) -> Perimeter:
    return Perimeter.objects.create(name="Office", folder=corp)


def _create(client: Any, perimeter: Perimeter, framework: Framework, **extra: Any) -> Any:
    body = {"name": "ISO audit", "perimeter": str(perimeter.pk), "framework": str(framework.pk), **extra}
    return client.post(URL, body, format="json")


# --- AT-CMP-CREATE (FR-CMP-01, 02, 07) -------------------------------------------------------


def test_create_generates_one_assessment_per_node(admin_client, perimeter, framework):
    resp = _create(admin_client, perimeter, framework)
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["ref_id"] == "CA-1"
    assert body["folder"]["id"] == str(perimeter.folder_id)
    assert body["status"] == "planned" and body["version"] == "1.0"
    assert (body["min_score"], body["max_score"]) == (framework.min_score, framework.max_score)
    assert body["scores_definition"] == framework.scores_definition
    audit = ComplianceAssessment.objects.get(pk=body["id"])
    ras = RequirementAssessment.objects.filter(compliance_assessment=audit)
    # Every node, assessable or not (4 sections + 16 requirements), all in the audit's folder.
    assert ras.count() == framework.requirement_nodes.count() == 20
    assert set(ras.values_list("folder_id", flat=True)) == {perimeter.folder_id}
    assert body["requirements_count"] == 16
    assert {ra.result for ra in ras} == {"not_assessed"}
    second = _create(admin_client, perimeter, framework, name="Second")
    assert second.json()["ref_id"] == "CA-2"


def test_framework_is_immutable(admin_client, perimeter, framework, root):
    audit = _create(admin_client, perimeter, framework).json()
    other = Framework.objects.create(name="Other", folder=root, urn="urn:t:risk:framework:other")
    resp = admin_client.patch(f"{URL}{audit['id']}/", {"framework": str(other.pk)}, format="json")
    assert resp.status_code == 400
    assert resp.json()["framework"] == ["The framework of an audit cannot be changed."]
    same = admin_client.patch(f"{URL}{audit['id']}/", {"framework": str(framework.pk)}, format="json")
    assert same.status_code == 200


def test_name_and_version_unique_per_perimeter(admin_client, perimeter, framework, corp):
    assert _create(admin_client, perimeter, framework).status_code == 201
    dup = _create(admin_client, perimeter, framework)
    assert dup.status_code == 400 and "name" in dup.json()
    assert _create(admin_client, perimeter, framework, version="2.0").status_code == 201
    elsewhere = Perimeter.objects.create(name="Plant", folder=corp)
    assert _create(admin_client, elsewhere, framework).status_code == 201


def test_due_date_rules(admin_client, perimeter, framework):
    yesterday = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()
    refused = _create(admin_client, perimeter, framework, due_date=yesterday)
    assert refused.status_code == 400
    assert refused.json()["due_date"] == ["The due date cannot be in the past."]
    today = timezone.localdate().isoformat()
    audit = _create(admin_client, perimeter, framework, due_date=today).json()
    assert "warnings" not in admin_client.patch(f"{URL}{audit['id']}/", {}, format="json").json()
    updated = admin_client.patch(f"{URL}{audit['id']}/", {"due_date": yesterday}, format="json")
    assert updated.status_code == 200
    assert updated.json()["warnings"] == ["The due date is in the past."]


def test_server_owned_fields_are_read_only(admin_client, perimeter, framework):
    body = _create(admin_client, perimeter, framework, min_score=5, is_locked=True).json()
    assert body["min_score"] == framework.min_score and body["is_locked"] is False


def test_moving_perimeter_moves_audit_and_assessments(admin_client, perimeter, framework, make_domain):
    audit = _create(admin_client, perimeter, framework).json()
    plant = Perimeter.objects.create(name="Plant", folder=make_domain("Other"))
    resp = admin_client.patch(f"{URL}{audit['id']}/", {"perimeter": str(plant.pk)}, format="json")
    assert resp.status_code == 200 and resp.json()["folder"]["id"] == str(plant.folder_id)
    folders = RequirementAssessment.objects.filter(compliance_assessment_id=audit["id"])
    assert set(folders.values_list("folder_id", flat=True)) == {plant.folder_id}


def test_scoping(perimeter, framework, make_user, make_domain, client_for):
    analyst, reader = make_user(), make_user()
    grant(analyst, perimeter.folder, "Analyst")
    grant(reader, perimeter.folder, "Reader")
    outside = Perimeter.objects.create(name="Away", folder=make_domain("Other"))
    a = client_for(analyst)
    assert _create(a, perimeter, framework).status_code == 201
    # A perimeter the caller cannot see is the link gate's 400, never a hint it exists.
    assert _create(a, outside, framework).status_code == 400
    assert _create(client_for(reader), perimeter, framework).status_code == 403
    assert len(client_for(reader).get(URL).json()["results"]) == 1


def test_unload_blocked_while_an_audit_uses_the_framework(admin_client, perimeter, framework):
    _create(admin_client, perimeter, framework)
    library = framework.library
    with pytest.raises(services.LibraryError) as err:
        services.unload(library)
    assert any("Audit" in e and "ISO audit" in e and "uses it" in e for e in err.value.errors)
    assert Framework.objects.filter(pk=framework.pk).exists()


# --- AT-CMP-IG (FR-CMP-03, §7.5) -------------------------------------------------------------


def _selected(audit_id: str) -> set[str]:
    return set(
        RequirementAssessment.objects.filter(
            compliance_assessment_id=audit_id, selected=True, requirement__assessable=True
        ).values_list("requirement__ref_id", flat=True)
    )


def _expected(framework: Framework, groups: set[str] | None) -> set[str]:
    return {
        n.ref_id
        for n in framework.requirement_nodes.filter(assessable=True)
        if not n.implementation_groups or groups is None or set(n.implementation_groups) & groups
    }


def test_default_groups_and_recompute_keeps_data(admin_client, perimeter, framework):
    body = _create(admin_client, perimeter, framework).json()
    assert body["selected_implementation_groups"] == ["core"]  # the default_selected groups
    assert _selected(body["id"]) == _expected(framework, {"core"})
    assert body["selected_count"] == len(_expected(framework, {"core"})) < 16

    # Assess a core-only requirement, then deselect "core": the answer survives untouched.
    core_only = RequirementAssessment.objects.filter(
        compliance_assessment_id=body["id"], requirement__implementation_groups=["core"]
    ).first()
    assert core_only is not None
    core_only.result, core_only.observation = "compliant", "Seen"
    core_only.save()
    resp = admin_client.patch(
        f"{URL}{body['id']}/", {"selected_implementation_groups": ["advanced"]}, format="json"
    )
    assert resp.status_code == 200
    assert _selected(body["id"]) == _expected(framework, {"advanced"})
    core_only.refresh_from_db()
    assert (core_only.selected, core_only.result, core_only.observation) == (False, "compliant", "Seen")
    assert RequirementAssessment.objects.filter(compliance_assessment_id=body["id"]).count() == 20

    everything = admin_client.patch(
        f"{URL}{body['id']}/", {"selected_implementation_groups": None}, format="json"
    )
    assert everything.json()["selected_count"] == 16


def test_groups_given_on_create_and_unknown_refused(admin_client, perimeter, framework):
    both = _create(admin_client, perimeter, framework, selected_implementation_groups=["core", "advanced"])
    assert both.status_code == 201 and both.json()["selected_count"] == 16
    bad = _create(admin_client, perimeter, framework, name="Bad", selected_implementation_groups=["gold"])
    assert bad.status_code == 400
    assert bad.json()["selected_implementation_groups"] == ["Unknown implementation group: gold."]


# --- AT-CMP-BASELINE (FR-CMP-04) -------------------------------------------------------------


def test_baseline_copies_answers(admin_client, perimeter, framework):
    base = _create(admin_client, perimeter, framework, name="2025").json()
    ra = RequirementAssessment.objects.filter(
        compliance_assessment_id=base["id"], requirement__assessable=True
    ).first()
    assert ra is not None
    ra.result, ra.status, ra.score, ra.is_scored, ra.observation = "non_compliant", "done", 2, True, "Gap"
    ra.save()
    resp = _create(admin_client, perimeter, framework, name="2026", baseline=base["id"])
    assert resp.status_code == 201, resp.content
    assert "baseline" not in resp.json()
    copy = RequirementAssessment.objects.get(
        compliance_assessment_id=resp.json()["id"], requirement=ra.requirement
    )
    assert (copy.result, copy.status, copy.score, copy.is_scored, copy.observation) == (
        "non_compliant",
        "done",
        2,
        True,
        "Gap",
    )
    untouched = RequirementAssessment.objects.filter(compliance_assessment_id=resp.json()["id"]).exclude(
        requirement=ra.requirement
    )
    assert {r.result for r in untouched} == {"not_assessed"}


def test_baseline_must_share_framework_and_be_viewable(
    admin_client, perimeter, framework, root, make_user, make_domain, client_for
):
    other_fw = Framework.objects.create(name="Other", folder=root, urn="urn:t:risk:framework:other")
    foreign = _create(admin_client, perimeter, other_fw, name="Other audit").json()
    resp = _create(admin_client, perimeter, framework, baseline=foreign["id"])
    assert resp.status_code == 400
    assert resp.json()["baseline"] == ["The baseline must be an audit of the same framework."]

    hidden_perimeter = Perimeter.objects.create(name="Secret", folder=make_domain("Secret"))
    hidden = _create(admin_client, hidden_perimeter, framework, name="Hidden").json()
    analyst = make_user()
    grant(analyst, perimeter.folder, "Analyst")
    refused = _create(client_for(analyst), perimeter, framework, baseline=hidden["id"])
    assert refused.status_code == 400 and "baseline" in refused.json()

    audit = _create(admin_client, perimeter, framework, name="Later").json()
    late = admin_client.patch(f"{URL}{audit['id']}/", {"baseline": audit["id"]}, format="json")
    assert late.status_code == 400
