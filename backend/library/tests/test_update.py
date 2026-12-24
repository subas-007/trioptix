"""R2-5: updating a loaded library keeps every audit result; mapping sets load from libraries."""

from __future__ import annotations

import copy
from typing import Any

import pytest
import yaml

from conftest import grant
from core.compliance import create_audit, metrics
from core.models import AppliedControl, ComplianceAssessment, Perimeter, RequirementAssessment
from library import services
from library.models import (
    Framework,
    LoadedLibrary,
    ReferenceControl,
    RequirementMappingSet,
    RequirementNode,
    StoredLibrary,
)

pytestmark = pytest.mark.django_db

LIB = "urn:t:risk:library:up"
FW = "urn:t:risk:framework:up"
RC = "urn:t:risk:reference_control:up:"
N = "urn:t:risk:req_node:up:"


def _node(key: str, name: str, **extra: Any) -> dict[str, Any]:
    return {
        "urn": N + key,
        "parent_urn": N + "s",
        "assessable": True,
        "ref_id": key.upper(),
        "name": name,
        **extra,
    }


def _doc(
    version: int, nodes: list[dict[str, Any]], controls: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {
        "urn": LIB,
        "locale": "en",
        "ref_id": "UP",
        "name": "Update test",
        "version": version,
        "copyright": "CC0",
        "provider": "Tests",
        "objects": {
            "reference_controls": controls
            if controls is not None
            else [
                {"urn": RC + "a", "ref_id": "A", "name": "Control A"},
                {"urn": RC + "b", "ref_id": "B", "name": "B"},
            ],
            "framework": {
                "urn": FW,
                "name": "Update framework",
                "requirement_nodes": [
                    {"urn": N + "s", "assessable": False, "name": "Section"},
                    *copy.deepcopy(nodes),
                ],
            },
        },
    }


V1_NODES = [_node("r1", "First"), _node("r2", "Second"), _node("r3", "Third", reference_controls=[RC + "a"])]


def _store(doc: dict[str, Any]) -> StoredLibrary:
    return services.store(yaml.safe_dump(doc, sort_keys=False).encode("utf-8"))


@pytest.fixture
def v1(db: Any) -> LoadedLibrary:
    return services.import_library(_store(_doc(1, V1_NODES)))


@pytest.fixture
def audit(v1: LoadedLibrary, make_domain: Any) -> ComplianceAssessment:
    perimeter = Perimeter.objects.create(name="Site", folder=make_domain("Corp"))
    audit = create_audit(
        {"name": "Audit", "perimeter": perimeter, "framework": Framework.objects.get(urn=FW)}
    )
    RequirementAssessment.objects.filter(pk=_ra(audit, "r1").pk).update(result="compliant", observation="ok")
    RequirementAssessment.objects.filter(pk=_ra(audit, "r2").pk).update(
        result="non_compliant", observation="gap"
    )
    return audit


def _ra(audit: ComplianceAssessment, key: str) -> RequirementAssessment:
    return RequirementAssessment.objects.get(compliance_assessment=audit, requirement__urn=N + key)


def _v2_nodes() -> list[dict[str, Any]]:
    nodes = copy.deepcopy(V1_NODES)
    nodes[0]["name"] = "First, reworded"
    del nodes[1]  # r2 removed
    nodes.append(_node("r4", "Fourth"))
    return nodes


def test_preview_equals_outcome_and_results_are_kept(admin_client, audit):
    stored = _store(_doc(2, _v2_nodes()))
    url = f"/api/stored-libraries/{stored.pk}/"
    preview = admin_client.get(url + "update-preview/")
    assert preview.status_code == 200, preview.content
    plan = preview.json()
    assert [r["ref_id"] for r in plan["requirements"]["added"]] == ["R4"]
    assert [r["ref_id"] for r in plan["requirements"]["removed"]] == ["R2"]
    assert [r["ref_id"] for r in plan["requirements"]["changed"]] == ["R1"]
    assert plan["audits"] == [{"id": str(audit.pk), "name": "Audit", "added": 1, "archived": 1, "kept": 3}]
    assert plan["blockers"] == []

    before = metrics(audit)
    done = admin_client.post(url + "update/")
    assert done.status_code == 200, done.content
    assert done.json() == plan  # the preview is the outcome

    # Every result is kept: r1 as it was, r2 archived with its result, r4 new and not assessed.
    r1, r2, r4 = _ra(audit, "r1"), _ra(audit, "r2"), _ra(audit, "r4")
    assert (r1.result, r1.observation, r1.requirement.name) == ("compliant", "ok", "First, reworded")
    assert (r2.result, r2.observation, r2.archived, r2.selected) == ("non_compliant", "gap", True, False)
    assert not r2.requirement.is_published
    assert (r4.result, r4.archived, r4.selected) == ("not_assessed", False, True)
    after = metrics(audit)
    assert after["results"]["compliant"] == before["results"]["compliant"] == 1
    assert after["results"].get("non_compliant", 0) == 0  # the archived one is out of scope

    library = LoadedLibrary.objects.get(urn=LIB)
    assert library.version == 2
    assert set(StoredLibrary.objects.filter(urn=LIB).values_list("version", "is_loaded")) == {
        (1, False),
        (2, True),
    }
    tree = admin_client.get(f"/api/compliance-assessments/{audit.pk}/tree/").json()
    assert [c["ref_id"] for c in tree["children"][0]["children"]] == ["R1", "R3", "R4"]

    # An archived requirement is kept read-only.
    resp = admin_client.patch(
        f"/api/requirement-assessments/{r2.pk}/", {"result": "compliant"}, format="json"
    )
    assert resp.status_code == 400
    # A new audit of the framework does not take the removed requirement.
    perimeter = Perimeter.objects.create(name="Other", folder=audit.folder)
    fresh = create_audit({"name": "Fresh", "perimeter": perimeter, "framework": audit.framework})
    assert not RequirementAssessment.objects.filter(
        compliance_assessment=fresh, requirement__urn=N + "r2"
    ).exists()

    # Version 3 brings r2 back: its assessment returns as it was.
    v3 = _store(_doc(3, [*_v2_nodes(), _node("r2", "Second")]))
    assert admin_client.post(f"/api/stored-libraries/{v3.pk}/update/").status_code == 200
    r2 = _ra(audit, "r2")
    assert (r2.result, r2.archived, r2.selected, r2.requirement.is_published) == (
        "non_compliant",
        False,
        True,
        True,
    )
    assert (
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__urn=N + "r2").count()
        == 1
    )


def test_removed_objects_in_use_stay_unpublished(admin_client, audit):
    control = AppliedControl.objects.create(
        name="Uses A", folder=audit.folder, reference_control=ReferenceControl.objects.get(urn=RC + "a")
    )
    stored = _store(_doc(2, [_node("r1", "First"), _node("r2", "Second"), _node("r3", "Third")], controls=[]))
    plan = admin_client.get(f"/api/stored-libraries/{stored.pk}/update-preview/").json()
    assert plan["reference_controls"] == {"added": 0, "changed": 0, "removed": 2}
    assert admin_client.post(f"/api/stored-libraries/{stored.pk}/update/").status_code == 200
    control.refresh_from_db()
    assert control.reference_control is not None and not control.reference_control.is_published
    assert not ReferenceControl.objects.filter(urn=RC + "b").exists()  # unused: deleted
    assert not RequirementNode.objects.get(urn=N + "r3").reference_controls.exists()


def test_update_refusals(admin_client, analyst_like, v1):
    stored_v1 = StoredLibrary.objects.get(urn=LIB, version=1)
    resp = admin_client.get(f"/api/stored-libraries/{stored_v1.pk}/update-preview/")
    assert resp.status_code == 400 and "not newer" in resp.json()["errors"][0]
    stored = _store(_doc(2, V1_NODES))
    again = admin_client.post(f"/api/stored-libraries/{stored.pk}/import/")
    assert again.status_code == 400 and "update it to this version" in again.json()["errors"][0]
    assert analyst_like.post(f"/api/stored-libraries/{stored.pk}/update/").status_code == 403
    # A framework URN change cannot replace the loaded framework.
    other = _doc(3, V1_NODES)
    other["objects"]["framework"]["urn"] = "urn:t:risk:framework:other"
    for n in other["objects"]["framework"]["requirement_nodes"]:
        n["urn"] = n["urn"].replace(":up:", ":other:")
        if n.get("parent_urn"):
            n["parent_urn"] = n["parent_urn"].replace(":up:", ":other:")
    blocked = _store(other)
    plan = admin_client.get(f"/api/stored-libraries/{blocked.pk}/update-preview/").json()
    assert plan["blockers"]
    assert admin_client.post(f"/api/stored-libraries/{blocked.pk}/update/").status_code == 400
    assert LoadedLibrary.objects.get(urn=LIB).version == 1


@pytest.fixture
def analyst_like(make_user, make_domain, client_for):
    user = make_user()
    grant(user, make_domain("Elsewhere"), "Analyst")
    return client_for(user)


def _mapping_doc(rules: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "urn": "urn:t:risk:library:map",
        "locale": "en",
        "ref_id": "MAP",
        "name": "Mapping",
        "version": 1,
        "copyright": "CC0",
        "provider": "Tests",
        "dependencies": [LIB],
        "objects": {
            "requirement_mapping_sets": [
                {
                    "urn": "urn:t:risk:req_mapping_set:up-self",
                    "name": "Up to up",
                    "source_framework_urn": FW,
                    "target_framework_urn": FW,
                    "mapping_rules": rules,
                }
            ]
        },
    }


def test_mapping_sets_load_and_check_their_rules(admin_client, v1):
    bad = _store(
        _mapping_doc(
            [
                {
                    "source_requirement_urn": N + "r1",
                    "target_requirement_urn": N + "zz",
                    "relationship": "equal",
                }
            ]
        )
    )
    with pytest.raises(services.LibraryError) as err:
        services.import_library(bad)
    assert "unknown requirement" in err.value.errors[0]
    StoredLibrary.objects.filter(pk=bad.pk).delete()
    good = _store(
        _mapping_doc(
            [
                {
                    "source_requirement_urn": N + "r1",
                    "target_requirement_urn": N + "r3",
                    "relationship": "subset",
                }
            ]
        )
    )
    services.import_library(good)
    ms = RequirementMappingSet.objects.get()
    assert ms.mapping_rules[0]["relationship"] == "subset"
    body = admin_client.get("/api/requirement-mapping-sets/").json()
    assert body["results"][0]["rules_count"] == 1
    assert admin_client.post("/api/requirement-mapping-sets/", {}, format="json").status_code == 403
