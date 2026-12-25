"""P1-2: enclaves — a restricted area inside a domain (docs/15).

Inherited roles see the enclave as a container only; only roles given on the enclave reach its
records; only the root (administrators) manages it.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest

from conftest import grant
from core.models import AppliedControl
from iam import rbac
from iam.models import Folder, UserGroup

pytestmark = pytest.mark.django_db

FOLDERS = "/api/folders/"


@pytest.fixture
def corp(make_domain: Any) -> Folder:
    return make_domain("Corp")


@pytest.fixture
def enclave(admin_client: Any, corp: Folder) -> Folder:
    response = admin_client.post(
        FOLDERS, {"name": "M&A", "parent_folder": str(corp.pk), "content_type": "EN"}, format="json"
    )
    assert response.status_code == 201, response.content
    assert response.json()["content_type"] == "EN"
    return Folder.objects.get(pk=response.json()["id"])


def _control(folder: Folder, name: str) -> AppliedControl:
    return AppliedControl.objects.create(
        name=name, folder=folder, eta=datetime.date(2020, 1, 1), status=AppliedControl.Status.IN_PROGRESS
    )


def _names(client: Any) -> set[str]:
    return {c["name"] for c in client.get("/api/applied-controls/?limit=500").json()["results"]}


# --- shape --------------------------------------------------------------------------------------------


def test_an_enclave_gets_its_own_groups(enclave):
    names = set(UserGroup.objects.filter(folder=enclave, builtin=True).values_list("name", flat=True))
    assert "M&A - Analyst" in names and "M&A - Domain manager" in names


def test_an_enclave_sits_in_a_domain_and_holds_no_folders(admin_client, root, corp, enclave, make_domain):
    under_root = admin_client.post(FOLDERS, {"name": "Loose", "content_type": "EN"}, format="json")
    assert under_root.status_code == 400 and "inside a domain" in str(under_root.json())
    for kind in ("DO", "EN"):
        inside = admin_client.post(
            FOLDERS,
            {"name": f"Inner {kind}", "parent_folder": str(enclave.pk), "content_type": kind},
            format="json",
        )
        assert inside.status_code == 400 and "contains no domains" in str(inside.json())
    other = make_domain("Other")
    moved_in = admin_client.patch(f"{FOLDERS}{other.pk}/", {"parent_folder": str(enclave.pk)}, format="json")
    assert moved_in.status_code == 400
    to_root = admin_client.patch(f"{FOLDERS}{enclave.pk}/", {"parent_folder": str(root.pk)}, format="json")
    assert to_root.status_code == 400
    moved = admin_client.patch(f"{FOLDERS}{enclave.pk}/", {"parent_folder": str(other.pk)}, format="json")
    assert moved.status_code == 200
    retype = admin_client.patch(f"{FOLDERS}{enclave.pk}/", {"content_type": "DO"}, format="json")
    assert retype.status_code == 400 and "set when it is created" in str(retype.json())
    same = admin_client.patch(
        f"{FOLDERS}{enclave.pk}/", {"content_type": "EN", "description": "x"}, format="json"
    )
    assert same.status_code == 200
    bad = admin_client.post(FOLDERS, {"name": "Root two", "content_type": "GL"}, format="json")
    assert bad.status_code == 400


def test_an_enclave_holds_records_like_a_domain(admin_client, enclave, make_user, client_for):
    member = make_user()
    grant(member, enclave, "Analyst")
    created = client_for(member).post(
        "/api/applied-controls/", {"name": "Data room", "folder": str(enclave.pk)}, format="json"
    )
    assert created.status_code == 201, created.content
    perimeter = client_for(member).post(
        "/api/perimeters/", {"name": "Deal", "folder": str(enclave.pk)}, format="json"
    )
    assert perimeter.status_code == 201, perimeter.content


# --- access -------------------------------------------------------------------------------------------


def test_inherited_roles_see_the_enclave_but_not_its_records(
    admin_client, admin_user, corp, enclave, make_user, client_for
):
    _control(corp, "Badge readers")
    _control(enclave, "Deal data room")
    manager = make_user()
    grant(manager, corp, "Domain manager")
    for client in (admin_client, client_for(manager)):
        folder_ids = {f["id"] for f in client.get(f"{FOLDERS}?limit=500").json()["results"]}
        assert str(enclave.pk) in folder_ids  # the container is seen ...
        assert _names(client) == {"Badge readers"}  # ... its records are not
    assert not rbac.is_access_allowed(admin_user, "view_appliedcontrol", enclave)
    assert not rbac.is_access_allowed(admin_user, "add_appliedcontrol", enclave)
    denied = client_for(manager).post(
        "/api/applied-controls/", {"name": "Sneak in", "folder": str(enclave.pk)}, format="json"
    )
    assert denied.status_code in (400, 403)


def test_a_role_on_the_enclave_reaches_its_records(corp, enclave, make_user, client_for):
    _control(corp, "Badge readers")
    _control(enclave, "Deal data room")
    member = make_user()
    grant(member, enclave, "Reader")
    assert _names(client_for(member)) == {"Deal data room"}
    both = make_user()
    grant(both, corp, "Reader")
    grant(both, enclave, "Reader")
    assert _names(client_for(both)) == {"Badge readers", "Deal data room"}


def test_only_the_root_manages_who_has_access(admin_client, corp, enclave, make_user, client_for):
    manager = make_user()
    grant(manager, corp, "Domain manager")
    group = UserGroup.objects.get(folder=enclave, name="M&A - Analyst")
    body = {"add": [str(manager.pk)], "remove": []}
    assert client_for(manager).post(
        f"/api/user-groups/{group.pk}/members/", body, format="json"
    ).status_code in (
        403,
        404,
    )
    assert not group.users.filter(pk=manager.pk).exists()
    rename = client_for(manager).patch(f"{FOLDERS}{enclave.pk}/", {"description": "mine now"}, format="json")
    assert rename.status_code in (403, 404)
    # The administrator grants access; the grant is then in the audit log like any other change.
    assert admin_client.post(f"/api/user-groups/{group.pk}/members/", body, format="json").status_code == 200
    rbac.clear_cache(manager)
    _control(enclave, "Deal data room")
    assert "Deal data room" in _names(client_for(manager))


def test_the_parent_dashboard_leaves_the_enclave_out(admin_client, corp, enclave, make_user, client_for):
    _control(corp, "Badge readers")
    _control(enclave, "Deal data room")
    manager = make_user()
    grant(manager, corp, "Domain manager")
    overview = client_for(manager).get(f"/api/analytics/overview/?folder={corp.pk}").json()
    assert overview["controls"]["overdue"]["count"] == 1
    assert [i["name"] for i in overview["controls"]["overdue"]["items"]] == ["Badge readers"]
    member = make_user()
    grant(member, corp, "Reader")
    grant(member, enclave, "Reader")
    seen = client_for(member).get(f"/api/analytics/overview/?folder={corp.pk}").json()
    assert seen["controls"]["overdue"]["count"] == 2
