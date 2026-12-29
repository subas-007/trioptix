"""AT-LIB-* (FR-LIB-01…12, LG-07): acceptance, import, read-only, unload, local objects."""

from __future__ import annotations

import copy
from typing import Any

import pytest
import yaml
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import grant
from library import services
from library.models import (
    Framework,
    LoadedLibrary,
    ReferenceControl,
    RequirementNode,
    RiskMatrix,
    StoredLibrary,
    Threat,
)

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"


def _lib(
    urn_id: str = "test", *, version: int = 1, deps: list[str] | None = None, **objects: Any
) -> dict[str, Any]:
    if not objects:
        objects = {
            "reference_controls": [
                {"urn": f"urn:t:risk:reference_control:{urn_id}:rc1", "ref_id": "RC1", "name": "Control"}
            ],
            "threats": [{"urn": f"urn:t:risk:threat:{urn_id}:th1", "name": "Threat"}],
            "framework": {
                "urn": f"urn:t:risk:framework:{urn_id}",
                "name": "Framework",
                "requirement_nodes": [
                    {"urn": f"urn:t:risk:req_node:{urn_id}:s", "assessable": False, "name": "Section"},
                    {
                        "urn": f"urn:t:risk:req_node:{urn_id}:r1",
                        "parent_urn": f"urn:t:risk:req_node:{urn_id}:s",
                        "assessable": True,
                        "name": "Req",
                        "reference_controls": [f"urn:t:risk:reference_control:{urn_id}:rc1"],
                    },
                ],
            },
        }
    return {
        "urn": f"urn:t:risk:library:{urn_id}",
        "locale": "en",
        "ref_id": urn_id.upper(),
        "name": f"Library {urn_id}",
        "version": version,
        "copyright": "CC0",
        "provider": "Tests",
        "dependencies": deps or [],
        "objects": objects,
    }


def _file(doc: dict[str, Any] | str, name: str = "lib.yaml") -> SimpleUploadedFile:
    text = doc if isinstance(doc, str) else yaml.safe_dump(doc, sort_keys=False)
    return SimpleUploadedFile(name, text.encode("utf-8"), content_type="application/x-yaml")


def _upload(client: Any, doc: dict[str, Any] | str) -> Any:
    return client.post("/api/stored-libraries/upload/", {"file": _file(doc)}, format="multipart")


def _errors(resp: Any) -> list[str]:
    assert resp.status_code == 400, resp.content
    return resp.json()["errors"]


def _demo() -> StoredLibrary:
    return StoredLibrary.objects.get(urn=DEMO_URN)


# --- the bundled demo library (FR-LIB-11) ---------------------------------------------------


def test_demo_library_is_bundled_and_loads(admin_client):
    stored = _demo()
    assert stored.builtin and not stored.is_loaded
    assert stored.copyright and stored.provider  # FR-LIB-12
    resp = admin_client.post(f"/api/stored-libraries/{stored.pk}/import/")
    assert resp.status_code == 201, resp.content
    library = LoadedLibrary.objects.get(urn=DEMO_URN)
    framework = Framework.objects.get(library=library)
    nodes = RequirementNode.objects.filter(framework=framework)
    assert nodes.filter(assessable=True).count() == 16
    assert nodes.filter(assessable=False, depth=1).count() == 4
    assert ReferenceControl.objects.filter(library=library).count() == 10
    assert Threat.objects.filter(library=library).count() == 6
    matrix = RiskMatrix.objects.get(library=library)
    assert len(matrix.json_definition["grid"]) == 5
    assert stored.objects_meta == {
        "frameworks": 1,
        "requirement_nodes": 20,
        "requirements": 16,
        "reference_controls": 10,
        "threats": 6,
        "risk_matrices": 1,
    }
    stored.refresh_from_db()
    assert stored.is_loaded
    mfa = nodes.get(ref_id="ACC-1").reference_controls.get()
    assert mfa.ref_id == "RC-MFA"


def test_framework_tree_keeps_file_order(admin_client, make_user, client_for, make_domain):
    services.import_library(_demo())
    reader = make_user()
    grant(reader, make_domain("Acme"), "Reader")
    client = client_for(reader)  # the catalog is readable by everyone (UAT-RBAC-07)
    framework = Framework.objects.get(urn="urn:demo:risk:framework:demo-security-baseline")
    tree = client.get(f"/api/frameworks/{framework.pk}/tree/").json()
    assert [s["ref_id"] for s in tree["children"]] == ["GOV", "ACC", "OPS", "RES"]
    assert [r["ref_id"] for r in tree["children"][0]["children"]] == ["GOV-1", "GOV-2", "GOV-3", "GOV-4"]
    assert sum(len(s["children"]) for s in tree["children"]) == 16
    assert tree["children"][0]["children"][0]["implementation_groups"] == ["core"]
    listed = client.get(f"/api/frameworks/{framework.pk}/").json()
    assert listed["requirements_count"] == 16 and listed["permissions"] == {"change": False, "delete": False}


# --- acceptance (LG-07 table) -----------------------------------------------------------------


def test_upload_and_import_a_valid_library(admin_client):
    resp = _upload(admin_client, _lib())
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["is_loaded"] is False and body["objects_meta"]["requirements"] == 1
    imported = admin_client.post(f"/api/stored-libraries/{body['id']}/import/")
    assert imported.status_code == 201, imported.content
    node = RequirementNode.objects.get(urn="urn:t:risk:req_node:test:r1")
    assert node.depth == 2 and node.parent_urn == "urn:t:risk:req_node:test:s"
    assert node.reference_controls.get().urn == "urn:t:risk:reference_control:test:rc1"
    assert (
        admin_client.post(f"/api/stored-libraries/{body['id']}/import/").status_code == 400
    )  # already loaded


def test_duplicate_and_lower_versions_are_refused(admin_client):
    assert _upload(admin_client, _lib(version=2)).status_code == 201
    assert "already stored" in _errors(_upload(admin_client, _lib(version=2)))[0]
    assert "newer version (2)" in _errors(_upload(admin_client, _lib(version=1)))[0]
    assert _upload(admin_client, _lib(version=3)).status_code == 201
    demo = (services.DEMO_DIR / "demo-security-baseline.yaml").read_text(encoding="utf-8")
    assert "already stored" in _errors(_upload(admin_client, demo))[0]  # it is bundled


def test_unknown_top_level_key_is_refused(admin_client):
    doc = _lib()
    doc["foo"] = 1
    assert _errors(_upload(admin_client, doc)) == ["(top level): unknown key(s) foo"]
    assert not StoredLibrary.objects.filter(urn=doc["urn"]).exists()


def test_unknown_object_key_and_bad_urn_are_listed(admin_client):
    doc = _lib()
    doc["objects"]["threats"][0]["colour"] = "red"
    doc["objects"]["reference_controls"][0]["urn"] = "urn:t:risk:reference_control:Test:RC1"
    errors = _errors(_upload(admin_client, doc))
    assert "objects/threats/0: unknown key(s) colour" in errors
    assert any("not a valid lowercase URN" in e for e in errors)


def test_python_tags_are_refused_without_running(admin_client, tmp_path):
    marker = tmp_path / "ran"
    evil = f"!!python/object/apply:os.system ['echo x > {marker}']\n"
    assert "could not be read" in _errors(_upload(admin_client, evil))[0]
    assert not marker.exists()


def test_yaml_aliases_are_refused(admin_client):
    bomb = "a: &a [x, x]\nb: &b [*a, *a]\nc: [*b, *b]\n"
    assert "aliases" in _errors(_upload(admin_client, bomb))[0]


def test_oversize_and_not_utf8_are_refused(admin_client):
    big = SimpleUploadedFile("big.yaml", b"a" * (services.MAX_UPLOAD_BYTES + 1))
    resp = admin_client.post("/api/stored-libraries/upload/", {"file": big}, format="multipart")
    assert _errors(resp) == ["The file is larger than 10 MB."]
    latin = SimpleUploadedFile("l.yaml", "name: caf\xe9".encode("latin-1"))
    resp = admin_client.post("/api/stored-libraries/upload/", {"file": latin}, format="multipart")
    assert _errors(resp) == ["The file is not UTF-8 text."]
    assert _errors(admin_client.post("/api/stored-libraries/upload/", {}, format="multipart"))


def test_matrix_grid_must_match_its_scales(admin_client):
    scale = [{"id": i, "name": f"S{i}"} for i in range(5)]
    matrix = {
        "urn": "urn:t:risk:matrix:m",
        "name": "M",
        "probability": scale,
        "impact": copy.deepcopy(scale),
        "risk": [{"id": 0, "name": "Low"}, {"id": 1, "name": "High"}],
        "grid": [[0, 0, 0, 1] for _ in range(5)],  # 5×4 for 5×5 scales
    }
    errors = _errors(_upload(admin_client, _lib("m", risk_matrix=[matrix])))
    assert any("grid row 0 has 4 cells" in e for e in errors)
    matrix = copy.deepcopy(matrix)
    matrix["grid"] = [[0, 0, 0, 0, 7] for _ in range(5)]
    assert any(
        "unknown risk id(s) [7]" in e for e in _errors(_upload(admin_client, _lib("m", risk_matrix=[matrix])))
    )


def test_tree_and_group_references_are_checked(admin_client):
    doc = _lib()
    nodes = doc["objects"]["framework"]["requirement_nodes"]
    nodes[1]["parent_urn"] = "urn:t:risk:req_node:test:nowhere"
    nodes[1]["implementation_groups"] = ["gold"]
    errors = _errors(_upload(admin_client, doc))
    assert any("must be a requirement node listed before it" in e for e in errors)
    assert any("unknown implementation group(s) gold" in e for e in errors)


# --- dependencies (FR-LIB-03) -----------------------------------------------------------------


def test_missing_dependency_leaves_nothing_behind(admin_client):
    doc = _lib("b", deps=["urn:t:risk:library:absent"])
    stored_id = _upload(admin_client, doc).json()["id"]
    errors = _errors(admin_client.post(f"/api/stored-libraries/{stored_id}/import/"))
    assert errors == ["Missing dependency: urn:t:risk:library:absent"]
    assert not LoadedLibrary.objects.filter(urn=doc["urn"]).exists()
    assert not Threat.objects.filter(urn__startswith="urn:t:risk:threat:b").exists()


def test_dependencies_load_first_and_links_reach_them(admin_client):
    base = _lib("a")
    _upload(admin_client, base)
    child = _lib("c", deps=[base["urn"]])
    child["objects"]["framework"]["requirement_nodes"][1]["reference_controls"] = [
        "urn:t:risk:reference_control:a:rc1"
    ]
    child_id = _upload(admin_client, child).json()["id"]
    assert admin_client.post(f"/api/stored-libraries/{child_id}/import/").status_code == 201
    loaded = LoadedLibrary.objects.get(urn=child["urn"])
    assert list(loaded.dependencies.values_list("urn", flat=True)) == [base["urn"]]
    node = RequirementNode.objects.get(urn="urn:t:risk:req_node:c:r1")
    assert node.reference_controls.get().library.urn == base["urn"]
    # the base library cannot be unloaded while the child depends on it
    base_loaded = LoadedLibrary.objects.get(urn=base["urn"])
    assert _errors(admin_client.delete(f"/api/loaded-libraries/{base_loaded.pk}/")) == [
        "Library Library c depends on it"
    ]


def test_links_to_objects_outside_the_library_are_refused(admin_client):
    services.import_library(_demo())
    doc = _lib("x")
    doc["objects"]["framework"]["requirement_nodes"][1]["reference_controls"] = [
        "urn:demo:risk:reference_control:demo:mfa"  # loaded, but not a declared dependency
    ]
    stored_id = _upload(admin_client, doc).json()["id"]
    errors = _errors(admin_client.post(f"/api/stored-libraries/{stored_id}/import/"))
    assert errors == ["Requirement links to an unknown object: urn:demo:risk:reference_control:demo:mfa"]
    assert not Framework.objects.filter(urn="urn:t:risk:framework:x").exists()


# --- read-only and unload (FR-LIB-04, 05) -------------------------------------------------------


def test_library_objects_are_read_only(admin_client):
    services.import_library(_demo())
    rc = ReferenceControl.objects.get(ref_id="RC-MFA")
    framework = Framework.objects.get()
    matrix = RiskMatrix.objects.get()
    node = RequirementNode.objects.filter(framework=framework).first()
    for url in (
        f"/api/reference-controls/{rc.pk}/",
        f"/api/threats/{Threat.objects.first().pk}/",
        f"/api/frameworks/{framework.pk}/",
        f"/api/risk-matrices/{matrix.pk}/",
        f"/api/requirement-nodes/{node.pk}/",
    ):
        patch = admin_client.patch(url, {"name": "x"}, format="json")
        assert patch.status_code == 403, url
        assert "read-only" in patch.json()["detail"]
        assert admin_client.delete(url).status_code == 403, url
    assert admin_client.get(f"/api/reference-controls/{rc.pk}/").json()["permissions"] == {
        "change": False,
        "delete": False,
    }
    assert admin_client.post("/api/frameworks/", {"name": "x"}, format="json").status_code == 403


def test_unload_removes_everything_and_frees_the_file(admin_client):
    services.import_library(_demo())
    library = LoadedLibrary.objects.get(urn=DEMO_URN)
    assert admin_client.delete(f"/api/loaded-libraries/{library.pk}/").status_code == 204
    assert not Framework.objects.exists() and not ReferenceControl.objects.exists()
    assert not RequirementNode.objects.exists() and not RiskMatrix.objects.exists()
    assert _demo().is_loaded is False
    assert admin_client.post(f"/api/stored-libraries/{_demo().pk}/import/").status_code == 201  # loads again


def test_stored_library_delete_rules(admin_client):
    assert admin_client.delete(f"/api/stored-libraries/{_demo().pk}/").status_code == 403  # builtin
    stored_id = _upload(admin_client, _lib()).json()["id"]
    admin_client.post(f"/api/stored-libraries/{stored_id}/import/")
    assert _errors(admin_client.delete(f"/api/stored-libraries/{stored_id}/")) == [
        "This library is loaded. Unload it first."
    ]
    assert admin_client.post("/api/stored-libraries/", {}, format="json").status_code == 405


def test_only_administrators_manage_libraries(make_user, client_for, make_domain):
    manager = make_user()
    grant(manager, make_domain("Acme"), "Domain manager")
    client = client_for(manager)
    assert client.get("/api/stored-libraries/").json()["count"] >= 1  # visible to all
    assert _upload(client, _lib()).status_code == 403
    assert client.post(f"/api/stored-libraries/{_demo().pk}/import/").status_code == 403
    assert not LoadedLibrary.objects.exists()


# --- local reference controls and threats (FR-LIB-10, OQ-21) ---------------------------------


def test_analyst_keeps_local_controls_and_threats_in_a_domain(make_user, client_for, make_domain, root):
    acme, other = make_domain("Acme"), make_domain("Other")
    analyst, reader = make_user(), make_user()
    grant(analyst, acme, "Analyst")
    grant(reader, acme, "Reader")
    client = client_for(analyst)
    resp = client.post(
        "/api/reference-controls/",
        {
            "name": "Badge audit",
            "folder": str(acme.pk),
            "category": "physical",
            "urn": "urn:x:risk:reference_control:y",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["urn"] is None and body["library"] is None  # local objects have no URN
    assert (
        client.patch(
            f"/api/reference-controls/{body['id']}/", {"name": "Badge review"}, format="json"
        ).status_code
        == 200
    )
    threat = client.post("/api/threats/", {"name": "Tailgating", "folder": str(acme.pk)}, format="json")
    assert threat.status_code == 201
    assert client.delete(f"/api/threats/{threat.json()['id']}/").status_code == 204
    # never in root or a domain the analyst cannot see: the create gate answers first (LG-06 order)
    assert (
        client.post("/api/threats/", {"name": "x", "folder": str(root.pk)}, format="json").status_code == 403
    )
    assert (
        client.post("/api/threats/", {"name": "x", "folder": str(other.pk)}, format="json").status_code == 403
    )
    assert (
        client_for(reader)
        .post("/api/threats/", {"name": "x", "folder": str(acme.pk)}, format="json")
        .status_code
        == 403
    )


def test_local_objects_must_live_in_a_domain(admin_client, root):
    resp = admin_client.post("/api/threats/", {"name": "x", "folder": str(root.pk)}, format="json")
    assert resp.status_code == 400 and resp.json()["folder"] == ["Create it in a domain."]


# --- translations (FR-LIB-07) ---------------------------------------------------------------


def test_translations_are_kept_but_the_interface_language_is_english(admin_client):
    """English only (owner's decision, 2026-12-24): a library may carry translations; they load and
    are kept, and the API shows the library's own text whatever the browser asks for."""
    doc = _lib("tr")
    doc["objects"]["threats"][0]["translations"] = {"fr": {"name": "Menace"}}
    stored_id = _upload(admin_client, doc).json()["id"]
    assert admin_client.post(f"/api/stored-libraries/{stored_id}/import/").status_code in (200, 201)
    threat = Threat.objects.get(urn="urn:t:risk:threat:tr:th1")
    assert threat.translations == {"fr": {"name": "Menace"}}
    url = f"/api/threats/{threat.pk}/"
    for lang in ("fr", "en", "de"):
        assert admin_client.get(url, HTTP_ACCEPT_LANGUAGE=lang).json()["name"] == "Threat"


def test_choice_endpoints(admin_client):
    values = [c["value"] for c in admin_client.get("/api/reference-controls/csf_function/").json()]
    assert values == ["govern", "identify", "protect", "detect", "respond", "recover"]
    assert admin_client.get("/api/requirement-nodes/importance/").status_code == 200
