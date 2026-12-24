"""R3-6 (docs/14 exit gate): a published draft equals the same library uploaded as YAML; an
invalid draft can't be published and says why; a new version keeps the results of its audits."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from conftest import grant
from core.models import RequirementAssessment
from library import services
from library.models import LibraryDraft, LoadedLibrary, StoredLibrary

# The audit on a loaded v1 of R2-5's update tests (fixtures are found by import).
from library.tests.test_update import LIB, N, _node, _ra, audit, v1  # noqa: F401

pytestmark = pytest.mark.django_db

URL = "/api/library-drafts/"


def _blank(client: Any, name: str = "Supplier baseline") -> dict[str, Any]:
    resp = client.post(URL, {"name": name, "provider": "Acme"}, format="json")
    assert resp.status_code == 201, resp.json()
    return dict(resp.json())


def test_a_published_draft_equals_the_same_upload(admin_client: Any) -> None:
    draft = _blank(admin_client)
    assert draft["errors"] and draft["next_version"] == 1  # no requirement yet
    content = draft["content"]
    content["objects"]["framework"]["requirement_nodes"] = [
        {"urn": "urn:custom:risk:req_node:supplier-baseline:s1", "assessable": False, "name": "Access"},
        {
            "urn": "urn:custom:risk:req_node:supplier-baseline:s1.1",
            "parent_urn": "urn:custom:risk:req_node:supplier-baseline:s1",
            "assessable": True,
            "ref_id": "1.1",
            "name": "Use MFA",
            "reference_controls": ["urn:custom:risk:reference_control:supplier-baseline:mfa"],
        },
    ]
    content["objects"]["reference_controls"] = [
        {"urn": "urn:custom:risk:reference_control:supplier-baseline:mfa", "ref_id": "MFA", "name": "MFA"}
    ]
    saved = admin_client.patch(f"{URL}{draft['id']}/", {"content": content}, format="json").json()
    assert saved["errors"] == []
    exported = admin_client.get(f"{URL}{draft['id']}/export/yaml/")
    assert exported["Content-Type"].startswith("application/yaml")
    published = admin_client.post(f"{URL}{draft['id']}/publish/")
    assert published.status_code == 201, published.json()
    assert published.json() == {
        "stored_library": published.json()["stored_library"],
        "version": 1,
        "loaded": False,
    }
    stored = StoredLibrary.objects.get(pk=published.json()["stored_library"])
    # The same file uploaded: same document, same checks, same counts.
    assert yaml.safe_load(stored.content) == yaml.safe_load(exported.content)
    assert stored.objects_meta == {
        "frameworks": 1,
        "requirement_nodes": 2,
        "requirements": 1,
        "reference_controls": 1,
    }
    stored.delete()
    again = services.store(exported.content)
    assert again.content == stored.content
    # Depth comes from the tree, and the version moves on for the next publication.
    nodes = yaml.safe_load(again.content)["objects"]["framework"]["requirement_nodes"]
    assert [n["depth"] for n in nodes] == [1, 2]
    assert admin_client.get(f"{URL}{draft['id']}/").json()["next_version"] == 2


def test_an_invalid_draft_says_why(admin_client: Any) -> None:
    draft = _blank(admin_client)
    content = draft["content"]
    content["objects"]["framework"]["requirement_nodes"] = [
        {
            "urn": "urn:custom:risk:req_node:x:2",
            "parent_urn": "urn:custom:risk:req_node:x:1",
            "assessable": True,
        },
        {"urn": "urn:custom:risk:req_node:x:1", "assessable": False},
    ]
    admin_client.patch(f"{URL}{draft['id']}/", {"content": content}, format="json")
    resp = admin_client.post(f"{URL}{draft['id']}/publish/")
    assert resp.status_code == 400
    assert any("must be a requirement node listed before it" in e for e in resp.json()["errors"])
    assert not StoredLibrary.objects.filter(urn=content["urn"]).exists()


def test_a_new_version_keeps_audit_results(admin_client: Any, audit: Any) -> None:  # noqa: F811
    stored_v1 = StoredLibrary.objects.get(urn=LIB, version=1)
    draft = admin_client.post(
        URL, {"name": "Update test", "library": str(stored_v1.pk)}, format="json"
    ).json()
    assert draft["based_on"]["id"] == str(stored_v1.pk) and draft["next_version"] == 2
    content = draft["content"]
    nodes = content["objects"]["framework"]["requirement_nodes"]
    nodes[1]["name"] = "First, reworded"
    nodes.append(_node("r4", "Fourth"))
    admin_client.patch(f"{URL}{draft['id']}/", {"content": content}, format="json")
    published = admin_client.post(f"{URL}{draft['id']}/publish/").json()
    assert published["version"] == 2 and published["loaded"] is True
    # The update of R2-5, offered for the new version, keeps every result.
    updated = admin_client.post(f"/api/stored-libraries/{published['stored_library']}/update/")
    assert updated.status_code == 200, updated.json()
    assert _ra(audit, "r1").result == "compliant" and _ra(audit, "r1").requirement.name == "First, reworded"
    assert _ra(audit, "r2").result == "non_compliant"
    assert RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__urn=N + "r4"
    ).exists()
    assert LoadedLibrary.objects.get(urn=LIB).version == 2


def test_a_copy_as_a_new_library_gets_its_own_urn(admin_client: Any, v1: Any) -> None:  # noqa: F811
    stored = StoredLibrary.objects.get(urn=LIB, version=1)
    draft = admin_client.post(
        URL, {"name": "Our variant", "library": str(stored.pk), "as_new": True}, format="json"
    ).json()
    assert draft["content"]["urn"] == "urn:custom:risk:library:our-variant"
    assert draft["content"]["objects"]["framework"]["urn"] == "urn:custom:risk:framework:our-variant"
    assert draft["based_on"] is None and draft["next_version"] == 1
    nodes = draft["content"]["objects"]["framework"]["requirement_nodes"]
    assert nodes and all(":our-variant:" in n["urn"] for n in nodes)
    assert all(":our-variant:" in n["parent_urn"] for n in nodes if n.get("parent_urn"))
    published = admin_client.post(f"{URL}{draft['id']}/publish/")
    assert published.status_code == 201, published.json()


def test_only_administrators_write_libraries(
    admin_client: Any, make_user: Any, make_domain: Any, client_for: Any
) -> None:
    draft = _blank(admin_client)
    manager = make_user()
    grant(manager, make_domain("Corp"), "Domain manager")
    as_manager = client_for(manager)
    assert as_manager.post(URL, {"name": "Mine"}, format="json").status_code == 403
    assert as_manager.get(f"{URL}{draft['id']}/").status_code == 404
    assert LibraryDraft.objects.count() == 1
