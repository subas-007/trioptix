"""LG-03 truth table, folder closure (ADR-0002), builtin groups (FR-IAM-06), scope check (FR-IAM-17)."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, models

from conftest import grant
from iam import rbac
from iam.apps import check_iam_scope
from iam.models import Folder, FolderAncestor, Role, RoleAssignment, UserGroup

pytestmark = pytest.mark.django_db


def _assign(user, role_name, folders, recursive):
    ra = RoleAssignment.objects.create(
        user=user, role=Role.objects.get(name=role_name), folder=folders[0], is_recursive=recursive
    )
    ra.perimeter_folders.set(folders)
    rbac.clear_cache(user)
    return ra


# Rows of LG-03 (docs/05-Logic-Gates.md). perm "view_perimeter" is held by Reader; "add_perimeter" is not.
@pytest.mark.parametrize(
    ("row", "active", "perm", "target", "recursive", "expected"),
    [
        (1, False, "view_perimeter", "listed", True, False),
        (2, True, "view_perimeter", "listed", False, True),
        (3, True, "view_perimeter", "child", True, True),
        (4, True, "view_perimeter", "child", False, False),
        (5, True, "add_perimeter", "listed", True, False),
        (6, True, "view_framework", "root", False, True),
        (7, True, "view_perimeter", "other", False, False),
    ],
)
def test_lg03_truth_table(make_user, make_domain, root, row, active, perm, target, recursive, expected):
    user = make_user(is_active=active)
    parent = make_domain("Parent")
    child = make_domain("Child", parent)
    other = make_domain("Other")
    _assign(user, "Reader", [parent], recursive)
    folder = {"listed": parent, "child": child, "root": root, "other": other}[target]
    assert rbac.is_access_allowed(user, perm, folder) is expected, f"LG-03 row {row}"
    assert (folder.id in rbac.allowed_folder_ids(user, perm)) is expected


def test_group_grants_count_as_effective(make_user, make_domain):
    user = make_user()
    domain = make_domain("Corp")
    grant(user, domain, "Analyst")
    assert rbac.is_access_allowed(user, "add_perimeter", domain)
    assert rbac.effective_assignments(user).count() == 1


def test_inactive_user_has_no_assignments(make_user, make_domain):
    user = make_user()
    grant(user, make_domain("Corp"), "Analyst")
    user.is_active = False
    assert rbac.effective_assignments(user).count() == 0
    assert rbac.allowed_folder_ids(user, "view_framework") == set()


def test_root_only_models_extend_to_root_when_held_anywhere(make_user, make_domain, root):
    reader = make_user()
    grant(reader, make_domain("Corp"), "Reader")
    assert rbac.is_access_allowed(reader, "view_role", root)
    assert rbac.is_access_allowed(reader, "view_filteringlabel", root)
    assert not rbac.is_access_allowed(reader, "change_filteringlabel", root)
    auditee = make_user()
    grant(auditee, make_domain("Ops"), "Auditee")
    assert not rbac.is_access_allowed(auditee, "view_user", root)  # self only (OQ-05)
    assert not rbac.is_access_allowed(auditee, "view_role", root)


def test_closure_rows_on_create_and_move(make_domain, root):
    a = make_domain("A")
    b = make_domain("B")
    a1 = make_domain("A1", a)
    a11 = make_domain("A11", a1)
    assert set(a.get_descendants()) == {a1, a11}
    assert set(a11.get_ancestors()) == {root, a, a1}
    a1.parent_folder = b
    a1.save()
    assert set(a.get_descendants()) == set()
    assert set(b.get_descendants()) == {a1, a11}
    assert FolderAncestor.objects.get(ancestor=root, descendant=a11).depth == 3


def test_single_root_constraint(root):
    with pytest.raises(IntegrityError):
        Folder.objects.create(name="Another root", content_type=Folder.ContentType.ROOT)


def test_sibling_names_unique(make_domain):
    make_domain("Corp")
    with pytest.raises(IntegrityError):
        make_domain("Corp")


def test_domain_creates_five_builtin_groups_and_rename_follows(make_domain):
    domain = make_domain("Corp")
    names = set(UserGroup.objects.filter(folder=domain).values_list("name", flat=True))
    assert names == {f"Corp - {r}" for r in ("Domain manager", "Analyst", "Reader", "Approver", "Auditee")}
    for group in UserGroup.objects.filter(folder=domain):
        ra = RoleAssignment.objects.get(user_group=group)
        assert ra.is_recursive and ra.builtin and list(ra.perimeter_folders.all()) == [domain]
    domain.name = "Corporate"
    domain.save()
    assert UserGroup.objects.filter(folder=domain, name="Corporate - Analyst").exists()


def test_role_assignment_xor_constraint(make_user, root):
    group = UserGroup.objects.get(name="Administrators")
    with pytest.raises(IntegrityError):
        RoleAssignment.objects.create(
            user=make_user(), user_group=group, role=Role.objects.first(), folder=root
        )


def test_superuser_joins_administrators(make_user, root):
    admin = make_user(superuser=True)
    assert rbac.is_admin(admin)
    assert rbac.is_access_allowed(admin, "delete_folder", root)


def test_scope_check_passes_and_detects_missing_scope():
    assert check_iam_scope() == []

    class Unscoped(models.Model):
        class Meta:
            app_label = "core"

    try:
        errors = check_iam_scope()
        assert [e.id for e in errors] == ["iam.E001"]
    finally:
        from django.apps import apps

        del apps.all_models["core"]["unscoped"]
        apps.clear_cache()


def test_iam_folder_paths():
    from core.models import Perimeter
    from iam.models import PersonalAccessToken, User

    assert rbac.iam_folder_path(Folder) == "id"
    assert rbac.iam_folder_path(Perimeter) == "folder"
    assert rbac.iam_folder_path(User) == "folder"
    assert rbac.iam_folder_path(PersonalAccessToken) == "user__folder"
