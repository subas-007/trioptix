"""AT-IAM-LINKS / CREATE / MOVE (LG-05, LG-06), builtin protection, OQ-05 user directory, escalation guard."""

from __future__ import annotations

import pytest

from conftest import grant
from core.models import Evidence, Perimeter
from iam.models import Folder, Role, RoleAssignment, User, UserGroup

pytestmark = pytest.mark.django_db

CREATE_DENIED = "You do not have permission to create this object in this folder."


@pytest.fixture
def corp(make_domain):
    return make_domain("Corp")


@pytest.fixture
def other(make_domain):
    return make_domain("Other")


def test_create_in_visible_folder_without_add_is_403(corp, make_user, client_for, make_domain):
    lab = make_domain("Lab")
    user = make_user()
    grant(user, corp, "Analyst")
    grant(user, lab, "Reader")  # can see Lab, cannot add there
    resp = client_for(user).post("/api/perimeters/", {"name": "X", "folder": str(lab.pk)}, format="json")
    assert resp.status_code == 403 and resp.json() == {"detail": CREATE_DENIED}


@pytest.mark.parametrize("target", ["other", "missing", "not-a-uuid"])
def test_create_in_invisible_or_unknown_folder_is_the_same_403(corp, other, make_user, client_for, target):
    """UAT-RBAC-05 / LG-06: the create gate runs before the link gates, and answers the same 403
    whether the folder is out of scope, missing or malformed, so it never confirms a folder exists."""
    user = make_user()
    grant(user, corp, "Analyst")
    folder = {"other": str(other.pk), "missing": "00000000-0000-0000-0000-000000000000", "not-a-uuid": "x"}[
        target
    ]
    resp = client_for(user).post("/api/perimeters/", {"name": "X", "folder": folder}, format="json")
    assert resp.status_code == 403 and resp.json() == {"detail": CREATE_DENIED}


def test_link_to_invisible_object_is_400(corp, other, make_user, client_for):
    evidence = Evidence.objects.create(name="Elsewhere", folder=other)
    user = make_user()
    grant(user, corp, "Analyst")
    resp = client_for(user).post(
        "/api/applied-controls/",
        {"name": "X", "folder": str(corp.pk), "evidences": [str(evidence.pk)]},
        format="json",
    )
    assert resp.status_code == 400 and resp.json() == {"evidences": ["Object not found or not accessible."]}


def test_perimeter_requires_domain_and_unique_name(corp, root, admin_client):
    bad = admin_client.post("/api/perimeters/", {"name": "X", "folder": str(root.pk)}, format="json")
    assert bad.status_code == 400 and "folder" in bad.json()
    assert (
        admin_client.post(
            "/api/perimeters/", {"name": "Office", "folder": str(corp.pk)}, format="json"
        ).status_code
        == 201
    )
    dup = admin_client.post("/api/perimeters/", {"name": "OFFICE", "folder": str(corp.pk)}, format="json")
    assert dup.status_code == 400 and "name" in dup.json()


def test_perimeter_ref_id_generated(corp, admin_client):
    first = admin_client.post("/api/perimeters/", {"name": "A", "folder": str(corp.pk)}, format="json").json()
    second = admin_client.post(
        "/api/perimeters/", {"name": "B", "folder": str(corp.pk)}, format="json"
    ).json()
    assert (first["ref_id"], second["ref_id"]) == ("PER-1", "PER-2")
    admin_client.delete(f"/api/perimeters/{first['id']}/")
    third = admin_client.post("/api/perimeters/", {"name": "C", "folder": str(corp.pk)}, format="json").json()
    assert third["ref_id"] == "PER-3"  # ADR-0005: never reused


def test_read_shape_expands_relations_and_detail_has_permissions(corp, make_user, client_for):
    reader = make_user()
    grant(reader, corp, "Reader")
    p = Perimeter.objects.create(name="Office", folder=corp)
    body = client_for(reader).get(f"/api/perimeters/{p.pk}/").json()
    assert body["folder"] == {"id": str(corp.pk), "str": "Corp"}
    assert body["permissions"] == {"change": False, "delete": False}


def test_folder_move_needs_change_on_old_and_add_on_new(corp, other, make_user, client_for):
    p = Perimeter.objects.create(name="Office", folder=corp)
    user = make_user()
    grant(user, corp, "Analyst")
    grant(user, other, "Reader")
    resp = client_for(user).patch(f"/api/perimeters/{p.pk}/", {"folder": str(other.pk)}, format="json")
    assert resp.status_code == 403
    grant(user, other, "Analyst")
    assert (
        client_for(user)
        .patch(f"/api/perimeters/{p.pk}/", {"folder": str(other.pk)}, format="json")
        .status_code
        == 200
    )


def test_builtin_objects_cannot_be_deleted_or_renamed(corp, admin_client, root):
    group = UserGroup.objects.get(name="Corp - Analyst")
    assert admin_client.delete(f"/api/user-groups/{group.pk}/").status_code == 403
    assert (
        admin_client.patch(f"/api/user-groups/{group.pk}/", {"name": "Renamed"}, format="json").status_code
        == 400
    )
    assert admin_client.delete(f"/api/folders/{root.pk}/").status_code == 403
    role = Role.objects.get(name="Reader")
    assert admin_client.patch(f"/api/roles/{role.pk}/", {"name": "R"}, format="json").status_code == 400
    assert admin_client.delete(f"/api/roles/{role.pk}/").status_code == 403


def test_domain_create_and_cascade_info(admin_client):
    resp = admin_client.post("/api/folders/", {"name": "Finance"}, format="json")
    assert resp.status_code == 201, resp.content
    assert resp.json()["content_type"] == "DO"
    domain = Folder.objects.get(name="Finance")
    Perimeter.objects.create(name="Ledger", folder=domain)
    info = admin_client.get(f"/api/folders/{domain.pk}/cascade-info/").json()
    assert info["str"] == "Finance" and info["objects"]["perimeters"] == 1
    assert admin_client.delete(f"/api/folders/{domain.pk}/").status_code == 204
    assert not Perimeter.objects.filter(name="Ledger").exists()


@pytest.mark.parametrize("second", ["Finance", "finance", " FINANCE"])
def test_top_level_domain_name_clash_is_a_field_error(admin_client, second):
    """UAT dry run D-02: a second top-level domain of the same name was a 500 (no parent sent)."""
    assert admin_client.post("/api/folders/", {"name": "Finance"}, format="json").status_code == 201
    resp = admin_client.post("/api/folders/", {"name": second}, format="json")
    assert resp.status_code == 400, resp.content
    assert resp.json() == {"name": ["A domain with this name already exists here."]}


def test_sub_domain_name_clash_and_same_name_elsewhere(admin_client, make_domain):
    a, b = make_domain("A"), make_domain("B")
    make_domain("Payroll", a)
    clash = admin_client.post("/api/folders/", {"name": "payroll", "parent_folder": str(a.pk)}, format="json")
    assert clash.status_code == 400
    other = admin_client.post("/api/folders/", {"name": "Payroll", "parent_folder": str(b.pk)}, format="json")
    assert other.status_code == 201


def test_database_conflict_is_409_not_500(admin_client, monkeypatch):
    """The safety net: a unique constraint that validation missed answers 409 with a plain message."""
    from django.db import IntegrityError

    from core.exceptions import CONFLICT
    from iam.views import FolderSerializer

    monkeypatch.setattr(FolderSerializer, "validate", lambda self, attrs: attrs)
    assert admin_client.post("/api/folders/", {"name": "Twin"}, format="json").status_code == 201

    def boom(*args, **kwargs):
        raise IntegrityError('duplicate key value violates unique constraint "x"')

    monkeypatch.setattr(FolderSerializer, "save", boom)
    resp = admin_client.post("/api/folders/", {"name": "Twin"}, format="json")
    assert resp.status_code == 409
    assert resp.json() == {"detail": CONFLICT}


def test_domain_cannot_move_under_its_descendant(admin_client, make_domain):
    a = make_domain("A")
    a1 = make_domain("A1", a)
    resp = admin_client.patch(f"/api/folders/{a.pk}/", {"parent_folder": str(a1.pk)}, format="json")
    assert resp.status_code == 400


def test_folder_tree_only_visible(corp, other, make_user, client_for, make_domain):
    make_domain("Corp-EU", corp)
    user = make_user()
    grant(user, corp, "Reader")
    tree = client_for(user).get("/api/folders/tree/").json()
    assert [n["name"] for n in tree] == ["Corp"] and [c["name"] for c in tree[0]["children"]] == ["Corp-EU"]


# --- users (OQ-05 / ADR-0008) ----------------------------------------------------------


def test_non_admin_sees_user_directory_fields_only(corp, make_user, client_for):
    analyst = make_user("analyst@example.test")
    grant(analyst, corp, "Analyst")
    make_user("other@example.test")
    rows = client_for(analyst).get("/api/users/").json()["results"]
    assert {r["email"] for r in rows} >= {"analyst@example.test", "other@example.test"}
    assert set(rows[0]) == {"id", "email", "first_name", "last_name"}


def test_auditee_sees_only_self(corp, make_user, client_for):
    auditee = make_user("auditee@example.test")
    grant(auditee, corp, "Auditee")
    make_user("other@example.test")
    rows = client_for(auditee).get("/api/users/").json()["results"]
    assert [r["email"] for r in rows] == ["auditee@example.test"]


def test_only_admin_creates_users(corp, make_user, client_for, admin_client):
    manager = make_user()
    grant(manager, corp, "Domain manager")
    payload = {"email": "new@example.test", "password": "Correct-Horse-Battery-9"}
    assert client_for(manager).post("/api/users/", payload, format="json").status_code == 403
    created = admin_client.post("/api/users/", payload, format="json")
    assert created.status_code == 201
    assert User.objects.get(email="new@example.test").check_password("Correct-Horse-Battery-9")
    dup = admin_client.post("/api/users/", {**payload, "email": "NEW@example.test"}, format="json")
    assert dup.status_code == 400


# --- groups and role assignments ------------------------------------------------------------


def test_group_members_action(corp, make_user, client_for):
    manager = make_user()
    grant(manager, corp, "Domain manager")
    newbie = make_user()
    group = UserGroup.objects.get(name="Corp - Reader")
    client = client_for(manager)
    resp = client.post(f"/api/user-groups/{group.pk}/members/", {"add": [str(newbie.pk)]}, format="json")
    assert resp.status_code == 200 and newbie in group.users.all()
    client.post(f"/api/user-groups/{group.pk}/members/", {"remove": [str(newbie.pk)]}, format="json")
    assert newbie not in group.users.all()


def test_members_action_needs_change_usergroup(corp, make_user, client_for):
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    group = UserGroup.objects.get(name="Corp - Reader")
    resp = client_for(analyst).post(
        f"/api/user-groups/{group.pk}/members/", {"add": [str(analyst.pk)]}, format="json"
    )
    assert resp.status_code == 403


def test_domain_manager_cannot_escalate(corp, make_user, client_for):
    manager = make_user()
    grant(manager, corp, "Domain manager")
    ra = RoleAssignment.objects.get(user_group__name="Corp - Domain manager")
    # A custom assignment the manager may change: try to swap the role to Administrator.
    custom = RoleAssignment.objects.create(
        user=make_user(), role=Role.objects.get(name="Reader"), folder=corp
    )
    custom.perimeter_folders.set([corp])
    resp = client_for(manager).patch(
        f"/api/role-assignments/{custom.pk}/",
        {"role": str(Role.objects.get(name="Administrator").pk)},
        format="json",
    )
    assert resp.status_code == 400 and "role" in resp.json()
    assert (
        client_for(manager)
        .patch(f"/api/role-assignments/{ra.pk}/", {"is_recursive": False}, format="json")
        .status_code
        == 400
    )  # builtin


def test_role_assignment_user_xor_group(corp, make_user, admin_client):
    group = UserGroup.objects.create(name="Custom", folder=corp)
    reader = Role.objects.get(name="Reader")
    both = admin_client.post(
        "/api/role-assignments/",
        {
            "user": str(make_user().pk),
            "user_group": str(group.pk),
            "role": str(reader.pk),
            "perimeter_folders": [str(corp.pk)],
            "folder": str(corp.pk),
        },
        format="json",
    )
    assert both.status_code == 400


def test_custom_role_by_admin(admin_client):
    resp = admin_client.post(
        "/api/roles/", {"name": "Viewer+", "permissions": ["view_perimeter", "add_perimeter"]}, format="json"
    )
    assert resp.status_code == 201 and sorted(resp.json()["permissions"]) == [
        "add_perimeter",
        "view_perimeter",
    ]


def test_permissions_listing(admin_client):
    codes = {p["codename"] for p in admin_client.get("/api/permissions/").json()}
    assert {"view_perimeter", "add_folder", "change_usergroup"} <= codes
    assert "add_session" not in codes


def test_role_detail_keeps_its_codenames(admin_client):
    """The detail's `permissions` is the caller's rights; the codenames stay in `permission_codenames`."""
    role = admin_client.post(
        "/api/roles/", {"name": "Reader+", "permissions": ["view_perimeter"]}, format="json"
    ).json()
    detail = admin_client.get(f"/api/roles/{role['id']}/").json()
    assert detail["permissions"] == {"change": True, "delete": True}
    assert detail["permission_codenames"] == ["view_perimeter"]

    # The app edits through `permission_codenames`; a save with it replaces the set.
    saved = admin_client.patch(
        f"/api/roles/{role['id']}/",
        {"permission_codenames": ["view_perimeter", "add_perimeter"]},
        format="json",
    )
    assert saved.status_code == 200
    assert sorted(saved.json()["permission_codenames"]) == ["add_perimeter", "view_perimeter"]

    # A save that does not name the permissions leaves them alone.
    admin_client.patch(f"/api/roles/{role['id']}/", {"description": "x"}, format="json")
    assert sorted(admin_client.get(f"/api/roles/{role['id']}/").json()["permission_codenames"]) == [
        "add_perimeter",
        "view_perimeter",
    ]
