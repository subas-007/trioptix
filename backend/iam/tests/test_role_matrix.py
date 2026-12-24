"""AT-IAM-ROLEMATRIX (Spec §6.2, §8.4): generated from iam.builtins.MATRIX.

For each builtin domain role × Phase 1 model × verb × {in scope, out of scope}, the expected
HTTP status is derived from the matrix alone:

* not viewable                       → 404 for GET/PATCH/DELETE (never 403: no existence leak)
* viewable, verb not held            → 403
* viewable, verb held                → 200 / 204
* create without A anywhere           → 403 (checked before validation)
* create in own domain               → 201
* create in a domain the user can't see → 400 "Object not found or not accessible." (link gate)
"""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from core.models import Perimeter
from iam.builtins import DOMAIN_GROUP_ROLES, MATRIX
from iam.models import Folder, RoleAssignment, UserGroup

pytestmark = pytest.mark.django_db

SCOPES = ("in", "out")


def _expected(role: str, model: str, verb: str, scope: str) -> int:
    role_letters = MATRIX[model].get(role, "")
    letters = role_letters if scope == "in" else ""
    viewable = "V" in letters
    if verb == "create":
        if "A" not in role_letters:
            return 403  # cannot create this kind of object anywhere
        return 201 if scope == "in" else 400
    if not viewable:
        return 404
    held = {"get": "V", "patch": "C", "delete": "D"}[verb] in letters
    return {"get": 200, "patch": 200, "delete": 204}[verb] if held else 403


@pytest.fixture
def world(make_domain: Any, make_user: Any) -> dict[str, Any]:
    corp, other = make_domain("Corp"), make_domain("Other")
    return {"corp": corp, "other": other}


def _perimeter_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    folder = world["corp"] if scope == "in" else world["other"]
    obj = Perimeter.objects.create(name=f"P-{scope}", folder=folder)
    return {
        "detail": f"/api/perimeters/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/perimeters/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _group_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    folder = world["corp"] if scope == "in" else world["other"]
    obj = UserGroup.objects.create(name=f"G-{scope}", folder=folder)
    return {
        "detail": f"/api/user-groups/{obj.pk}/",
        "patch": {"name": f"G-{scope}-renamed"},
        "list": "/api/user-groups/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _folder_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    # A sub-domain of the scoped domain; its IAM folder is itself (covered by the recursive grant).
    parent = world["corp"] if scope == "in" else world["other"]
    obj = Folder.objects.create(name=f"Sub-{scope}", parent_folder=parent)
    return {
        "detail": f"/api/folders/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/folders/",
        "create": {"name": f"New-{scope}", "parent_folder": str(parent.pk)},
    }


def _ra_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    folder = world["corp"] if scope == "in" else world["other"]
    group = UserGroup.objects.create(name=f"RA-{scope}", folder=folder)
    from iam.models import Role

    obj = RoleAssignment.objects.create(user_group=group, role=Role.objects.get(name="Reader"), folder=folder)
    obj.perimeter_folders.set([folder])
    return {
        "detail": f"/api/role-assignments/{obj.pk}/",
        "patch": {"is_recursive": True},
        "list": "/api/role-assignments/",
        "create": {
            "user_group": str(group.pk),
            "role": str(Role.objects.get(name="Reader").pk),
            "perimeter_folders": [str(folder.pk)],
            "folder": str(folder.pk),
        },
    }


def _audit_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.compliance import create_audit
    from library.models import Framework

    folder = world["corp"] if scope == "in" else world["other"]
    framework = Framework.objects.create(
        name=f"F-{scope}", folder=Folder.get_root_folder(), urn=f"urn:t:risk:framework:{scope}"
    )
    perimeter = Perimeter.objects.create(name=f"AP-{scope}", folder=folder)
    obj = create_audit({"name": f"A-{scope}", "perimeter": perimeter, "framework": framework})
    return {
        "detail": f"/api/compliance-assessments/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/compliance-assessments/",
        "create": {"name": f"New-{scope}", "perimeter": str(perimeter.pk), "framework": str(framework.pk)},
    }


def _control_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.models import AppliedControl

    folder = world["corp"] if scope == "in" else world["other"]
    obj = AppliedControl.objects.create(name=f"C-{scope}", folder=folder, ref_id=f"AC-{scope}")
    return {
        "detail": f"/api/applied-controls/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/applied-controls/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _evidence_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.models import Evidence

    folder = world["corp"] if scope == "in" else world["other"]
    obj = Evidence.objects.create(name=f"E-{scope}", folder=folder, ref_id=f"EVD-{scope}")
    return {
        "detail": f"/api/evidences/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/evidences/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _assignment_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.compliance import create_audit
    from core.models import RequirementAssignment
    from iam.models import User
    from library import services
    from library.models import Framework, StoredLibrary

    urn = "urn:demo:risk:library:demo-security-baseline"
    if not Framework.objects.filter(library__urn=urn).exists():
        services.import_library(StoredLibrary.objects.get(urn=urn))
    framework = Framework.objects.get(library__urn=urn)
    folder = world["corp"] if scope == "in" else world["other"]
    perimeter = Perimeter.objects.create(name=f"WP-{scope}", folder=folder)
    audit = create_audit({"name": f"W-{scope}", "perimeter": perimeter, "framework": framework})
    items = list(audit.requirement_assessments.filter(requirement__assessable=True)[:3])
    assignee = User.objects.create_user(email=f"assignee-{scope}@w.test", password=None)
    obj = RequirementAssignment.objects.create(compliance_assessment=audit, folder=folder)
    obj.assignees.set([assignee])
    obj.requirement_assessments.set(items[:1])
    return {
        "detail": f"/api/requirement-assignments/{obj.pk}/",
        "patch": {"requirement_assessments": [str(items[1].pk)]},
        "list": "/api/requirement-assignments/",
        "create": {
            "compliance_assessment": str(audit.pk),
            "assignees": [str(assignee.pk)],
            "requirement_assessments": [str(items[2].pk)],
        },
    }


def _asset_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.models import Asset

    folder = world["corp"] if scope == "in" else world["other"]
    obj = Asset.objects.create(name=f"AS-{scope}", folder=folder, ref_id=f"AST-{scope}")
    return {
        "detail": f"/api/assets/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/assets/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _risk_world(world: dict[str, Any], scope: str) -> Any:
    from core.models import RiskAssessment
    from library import services
    from library.models import RiskMatrix, StoredLibrary

    urn = "urn:demo:risk:library:demo-security-baseline"
    if not RiskMatrix.objects.exists():
        services.import_library(StoredLibrary.objects.get(urn=urn))
    folder = world["corp"] if scope == "in" else world["other"]
    perimeter = Perimeter.objects.create(name=f"RP-{scope}", folder=folder)
    return RiskAssessment.objects.create(
        name=f"RA-{scope}",
        perimeter=perimeter,
        folder=folder,
        risk_matrix=RiskMatrix.objects.get(),
        ref_id="RA-1",
    )


def _risk_assessment_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    obj = _risk_world(world, scope)
    return {
        "detail": f"/api/risk-assessments/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/risk-assessments/",
        "create": {
            "name": f"New-{scope}",
            "perimeter": str(obj.perimeter_id),
            "risk_matrix": str(obj.risk_matrix_id),
        },
    }


def _risk_scenario_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.models import RiskScenario

    assessment = _risk_world(world, scope)
    obj = RiskScenario.objects.create(name=f"S-{scope}", risk_assessment=assessment, folder=assessment.folder)
    return {
        "detail": f"/api/risk-scenarios/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/risk-scenarios/",
        "create": {"name": f"New-{scope}", "risk_assessment": str(assessment.pk)},
    }


def _vulnerability_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.models import Vulnerability

    folder = world["corp"] if scope == "in" else world["other"]
    obj = Vulnerability.objects.create(name=f"V-{scope}", folder=folder, ref_id=f"VUL-{scope}")
    return {
        "detail": f"/api/vulnerabilities/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/vulnerabilities/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _team_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    """R2-2: teams follow user groups."""
    from iam.models import Team

    folder = world["corp"] if scope == "in" else world["other"]
    obj = Team.objects.create(name=f"T-{scope}", folder=folder)
    return {
        "detail": f"/api/teams/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/teams/",
        "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
    }


def _domain_case(model_path: str, endpoint: str, extra: dict[str, Any] | None = None) -> Any:
    """R2-3 objects that sit straight in a domain."""

    def case(world: dict[str, Any], scope: str) -> dict[str, Any]:
        from django.apps import apps

        model = apps.get_model(model_path)
        folder = world["corp"] if scope == "in" else world["other"]
        obj = model.objects.create(name=f"G-{scope}", folder=folder, **(extra or {}))
        return {
            "detail": f"/api/{endpoint}/{obj.pk}/",
            "patch": {"description": "x"},
            "list": f"/api/{endpoint}/",
            "create": {"name": f"New-{scope}", "folder": str(folder.pk)},
        }

    return case


def _finding_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from governance.models import Finding, FindingsAssessment

    folder = world["corp"] if scope == "in" else world["other"]
    parent = FindingsAssessment.objects.create(name=f"FA-{scope}", folder=folder)
    obj = Finding.objects.create(name=f"F-{scope}", findings_assessment=parent, folder=folder)
    return {
        "detail": f"/api/findings/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/findings/",
        "create": {"name": f"New-{scope}", "findings_assessment": str(parent.pk)},
    }


def _acceptance_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    from core.models import RiskScenario
    from governance.models import RiskAcceptance

    assessment = _risk_world(world, scope)
    scenario = RiskScenario.objects.create(
        name=f"AS-{scope}", risk_assessment=assessment, folder=assessment.folder
    )
    obj = RiskAcceptance.objects.create(name=f"ACC-{scope}", folder=assessment.folder)
    obj.risk_scenarios.set([scenario])
    return {
        "detail": f"/api/risk-acceptances/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/risk-acceptances/",
        "create": {
            "name": f"New-{scope}",
            "folder": str(assessment.folder_id),
            "risk_scenarios": [str(scenario.pk)],
        },
    }


def _campaign_case(world: dict[str, Any], scope: str) -> dict[str, Any]:
    """R2-4: a campaign creates one audit per perimeter, so it follows audits."""
    from core.models import Campaign
    from library.models import Framework

    folder = world["corp"] if scope == "in" else world["other"]
    framework = Framework.objects.create(
        name=f"CF-{scope}", folder=Folder.get_root_folder(), urn=f"urn:t:risk:framework:c-{scope}"
    )
    perimeter = Perimeter.objects.create(name=f"CP-{scope}", folder=folder)
    obj = Campaign.objects.create(name=f"CA-{scope}", folder=folder, framework=framework)
    obj.perimeters.set([perimeter])
    return {
        "detail": f"/api/campaigns/{obj.pk}/",
        "patch": {"description": "x"},
        "list": "/api/campaigns/",
        "create": {
            "name": f"New-{scope}",
            "folder": str(folder.pk),
            "framework": str(framework.pk),
            "perimeters": [str(perimeter.pk)],
        },
    }


CASES = {
    "perimeter": _perimeter_case,
    "usergroup": _group_case,
    "folder": _folder_case,
    "roleassignment": _ra_case,
    "complianceassessment": _audit_case,
    "appliedcontrol": _control_case,
    "evidence": _evidence_case,
    "requirementassignment": _assignment_case,
    "asset": _asset_case,
    "riskassessment": _risk_assessment_case,
    "riskscenario": _risk_scenario_case,
    "vulnerability": _vulnerability_case,
    "team": _team_case,
    "riskacceptance": _acceptance_case,
    "securityexception": _domain_case("governance.SecurityException", "security-exceptions"),
    "incident": _domain_case("governance.Incident", "incidents"),
    "findingsassessment": _domain_case("governance.FindingsAssessment", "findings-assessments"),
    "finding": _finding_case,
    "campaign": _campaign_case,
}


@pytest.mark.parametrize("role", DOMAIN_GROUP_ROLES)
@pytest.mark.parametrize("model", list(CASES))
@pytest.mark.parametrize("scope", SCOPES)
def test_role_matrix(role, model, scope, world, make_user, client_for):
    user = make_user()
    grant(user, world["corp"], role)
    client = client_for(user)
    case = CASES[model](world, scope)

    # Out-of-scope subdomain create is special for folders: creating a domain needs add_folder on the
    # parent; nobody but admins has add_folder (OQ-15), so in-scope create is 403 for every domain role.
    expected_create = _expected(role, model, "create", scope)
    # LG-06 order (UAT-RBAC-05): when the payload names the folder, the create gate answers first,
    # 403 for a folder out of scope. A folder derived from an out-of-scope parent stays a link 400.
    if expected_create == 400 and "folder" in case["create"]:
        expected_create = 403
    resp = client.post(case["list"], case["create"], format="json")
    assert resp.status_code == expected_create, (role, model, scope, "create", resp.content)

    get = client.get(case["detail"])
    assert get.status_code == _expected(role, model, "get", scope), (role, model, scope, "get")
    listed = {r["id"] for r in client.get(case["list"] + "?limit=500").json()["results"]}
    assert (case["detail"].rstrip("/").rsplit("/", 1)[1] in listed) == (get.status_code == 200)

    patch = client.patch(case["detail"], case["patch"], format="json")
    assert patch.status_code == _expected(role, model, "patch", scope), (
        role,
        model,
        scope,
        "patch",
        patch.content,
    )
    delete = client.delete(case["detail"])
    assert delete.status_code == _expected(role, model, "delete", scope), (role, model, scope, "delete")


@pytest.mark.parametrize("model", list(CASES))
def test_administrator_has_full_access(model, world, admin_client):
    case = CASES[model](world, "out")
    assert admin_client.get(case["detail"]).status_code == 200
    assert admin_client.patch(case["detail"], case["patch"], format="json").status_code == 200
    assert admin_client.delete(case["detail"]).status_code == 204


def test_reader_patch_returns_403(world, make_user, client_for):
    """Phase 1 exit gate: a reader's PATCH returns 403."""
    reader = make_user()
    grant(reader, world["corp"], "Reader")
    p = Perimeter.objects.create(name="Office", folder=world["corp"])
    resp = client_for(reader).patch(f"/api/perimeters/{p.pk}/", {"name": "Hacked"}, format="json")
    assert resp.status_code == 403


def test_local_referential_objects_oq21():
    """OQ-21 (PO 2026-12-22): Domain managers and Analysts manage local reference controls and
    threats; other referential objects stay view-only. Domain grants keep it out of root."""
    from iam.builtins import ANALYST, APPROVER, AUDITEE, DOMAIN_MANAGER, READER, expected_codenames

    for role in (DOMAIN_MANAGER, ANALYST):
        codes = expected_codenames(role)
        for model in ("referencecontrol", "threat"):
            assert {f"{v}_{model}" for v in ("view", "add", "change", "delete")} <= codes
        assert "add_framework" not in codes and "add_riskmatrix" not in codes
    for role in (APPROVER, READER, AUDITEE):
        codes = expected_codenames(role)
        assert "view_threat" in codes and "add_threat" not in codes and "add_referencecontrol" not in codes
