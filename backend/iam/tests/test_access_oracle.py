"""AT-IAM-ORACLE (Spec §6.3, LG-03 invariant, SC-03).

For ≥200 seeded random worlds, for every (user, perm, folder):
    is_access_allowed  ⇔  folder ∈ allowed_folder_ids  ⇔  independent oracle
and for view permissions, the list endpoint returns exactly the oracle's objects.

The oracle does NOT use iam.rbac or the closure table: it walks parent links with a recursive
CTE and reads role assignments straight from their tables (ADR-0002).

Enclaves (P1-2): a recursive assignment stops at an enclave below the folders it lists, except
`view_folder`, and the folder, user group and role assignment permissions of an assignment on the
root.
"""

from __future__ import annotations

import random
import uuid

import pytest
from django.db import connection, transaction
from rest_framework.test import APIClient

from core.models import Perimeter
from iam import rbac
from iam.builtins import BUILTIN_ROLES
from iam.models import Folder, Role, RoleAssignment, User, UserGroup

pytestmark = pytest.mark.django_db

WORLDS = 200
SEED = 20261221
PERMS = [
    f"{verb}_{model}"
    for model in ("perimeter", "folder", "usergroup", "roleassignment")
    for verb in ("view", "add", "change", "delete")
] + ["view_framework", "view_role", "view_user"]
REFERENTIAL_VIEW = {"view_framework"}
ROOT_ONLY_GLOBAL = {"view_role", "view_user"}

DESCENDANTS_SQL = """
WITH RECURSIVE tree(id) AS (
    SELECT id FROM iam_folder WHERE id = %s
    UNION
    SELECT f.id FROM iam_folder f JOIN tree t ON f.parent_folder_id = t.id
)
SELECT id FROM tree
"""


def _descendants_inclusive(folder_id: uuid.UUID) -> set[uuid.UUID]:
    with connection.cursor() as cursor:
        cursor.execute(DESCENDANTS_SQL, [folder_id])
        return {row[0] for row in cursor.fetchall()}


class Oracle:
    """Independent re-implementation of LG-03 from raw tables, cached per world."""

    def __init__(self, root_id: uuid.UUID) -> None:
        self.root_id = root_id
        self.assignments = [
            (
                ra.user_id,
                ra.user_group_id,
                ra.is_recursive,
                set(ra.role.permissions.values_list("codename", flat=True)),
                list(ra.perimeter_folders.values_list("id", flat=True)),
            )
            for ra in RoleAssignment.objects.select_related("role")
        ]
        self._desc: dict[uuid.UUID, set[uuid.UUID]] = {}
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM iam_folder WHERE content_type = 'EN'")
            self.enclaves = {row[0] for row in cursor.fetchall()}

    def descendants(self, folder_id: uuid.UUID) -> set[uuid.UUID]:
        if folder_id not in self._desc:
            self._desc[folder_id] = _descendants_inclusive(folder_id)
        return self._desc[folder_id]

    def allowed(self, user: User, perm: str) -> set[uuid.UUID]:
        if not user.is_active:
            return set()
        group_ids = set(user.user_groups.values_list("id", flat=True))
        covered: set[uuid.UUID] = set()
        held_anywhere = False
        for user_id, group_id, recursive, codenames, folder_ids in self.assignments:
            if not (user_id == user.id or group_id in group_ids) or perm not in codenames:
                continue
            for fid in folder_ids:
                held_anywhere = True
                if not recursive:
                    covered.add(fid)
                    continue
                below = self.descendants(fid)
                closed = {e for e in below if e in self.enclaves and e != fid}
                covered |= below - closed
                container = perm.split("_", 1)[1] in {"folder", "usergroup", "roleassignment"}
                if perm == "view_folder" or (fid == self.root_id and container):
                    covered |= closed
        if perm in REFERENTIAL_VIEW or (perm in ROOT_ONLY_GLOBAL and held_anywhere):
            covered.add(self.root_id)
        return covered


def _build_world(rng: random.Random, root: Folder) -> tuple[list[User], list[Folder]]:
    folders: list[Folder] = [root]
    for i in range(rng.randint(1, 3)):
        top = Folder.objects.create(name=f"D{i}", parent_folder=root)
        folders.append(top)
        for j in range(rng.randint(0, 2)):
            mid = Folder.objects.create(name=f"D{i}.{j}", parent_folder=top)
            folders.append(mid)
            for k in range(rng.randint(0, 1)):
                folders.append(Folder.objects.create(name=f"D{i}.{j}.{k}", parent_folder=mid))
            if rng.random() < 0.4:  # P1-2: an enclave in this domain
                folders.append(
                    Folder.objects.create(
                        name=f"E{i}.{j}", parent_folder=mid, content_type=Folder.ContentType.ENCLAVE
                    )
                )
        if rng.random() < 0.4:
            folders.append(
                Folder.objects.create(
                    name=f"E{i}", parent_folder=top, content_type=Folder.ContentType.ENCLAVE
                )
            )
    domains = folders[1:]
    for d in domains:
        for n in range(rng.randint(0, 2)):
            Perimeter.objects.create(name=f"P{n}", folder=d)
    users = [
        User.objects.create_user(
            email=f"u{n}-{uuid.uuid4().hex[:6]}@w.test", password=None, is_active=rng.random() > 0.1
        )
        for n in range(4)
    ]
    custom_groups = [UserGroup.objects.create(name=f"G{n}", folder=rng.choice(folders)) for n in range(2)]
    for g in custom_groups:
        g.users.add(*rng.sample(users, rng.randint(0, 2)))
    roles = list(Role.objects.filter(name__in=BUILTIN_ROLES))
    for _ in range(rng.randint(2, 7)):
        principal_is_user = rng.random() < 0.6
        ra = RoleAssignment.objects.create(
            user=rng.choice(users) if principal_is_user else None,
            user_group=None if principal_is_user else rng.choice(custom_groups),
            role=rng.choice(roles),
            folder=rng.choice(folders),
            is_recursive=rng.random() < 0.5,
        )
        ra.perimeter_folders.set(rng.sample(folders, rng.randint(1, min(2, len(folders)))))
    # builtin domain groups take part too
    for d in rng.sample(domains, min(len(domains), 2)):
        group = rng.choice(list(UserGroup.objects.filter(folder=d, builtin=True)))
        group.users.add(rng.choice(users))
    return users, folders


def _list_ids(user: User, path: str) -> set[uuid.UUID]:
    client = APIClient()
    client.force_authenticate(user)
    ids: set[uuid.UUID] = set()
    url: str | None = f"/api/{path}/?limit=500"
    while url:
        resp = client.get(url)
        assert resp.status_code == 200, resp.content
        ids |= {uuid.UUID(r["id"]) for r in resp.json()["results"]}
        url = resp.json()["next"]
    return ids


def test_access_oracle_random_worlds(root: Folder) -> None:
    rng = random.Random(SEED)
    checked = 0
    for world in range(WORLDS):
        with transaction.atomic():
            users, folders = _build_world(rng, root)
            oracle = Oracle(root.id)
            for user in users:
                user = User.objects.get(pk=user.pk)  # fresh object, empty resolver cache
                for perm in PERMS:
                    expected = oracle.allowed(user, perm)
                    allowed = rbac.allowed_folder_ids(user, perm)
                    assert allowed == expected, (world, user.email, perm)
                    for f in folders:
                        assert rbac.is_access_allowed(user, perm, f) == (f.id in expected), (
                            world,
                            perm,
                            f.name,
                        )
                        checked += 1
                if not user.is_active:
                    client = APIClient()
                    client.force_authenticate(user)
                    assert client.get("/api/perimeters/").status_code in (401, 403)
                    continue
                view_perimeter = oracle.allowed(user, "view_perimeter")
                expected_perimeters = set(
                    Perimeter.objects.filter(folder_id__in=view_perimeter).values_list("id", flat=True)
                )
                assert _list_ids(user, "perimeters") == expected_perimeters, (world, user.email)
                assert _list_ids(user, "folders") == oracle.allowed(user, "view_folder"), (world, user.email)
            transaction.set_rollback(True)
    assert checked > 10_000


ASSIGNMENT_WORLDS = 30
ASSIGNED_MODELS = ("complianceassessment", "requirementassessment", "requirementassignment")


def test_access_oracle_with_assignments(root: Folder) -> None:
    """ADR-0004: folder grants ∪ started assignments the user is an assignee of, read from raw rows."""
    from core.compliance import create_audit
    from core.models import ComplianceAssessment, RequirementAssessment, RequirementAssignment
    from library import services
    from library.models import Framework, StoredLibrary

    services.import_library(StoredLibrary.objects.get(urn="urn:demo:risk:library:demo-security-baseline"))
    framework = Framework.objects.get()
    statuses = RequirementAssignment.Status.values
    rng = random.Random(SEED + 1)
    models = {
        "complianceassessment": ComplianceAssessment,
        "requirementassessment": RequirementAssessment,
        "requirementassignment": RequirementAssignment,
    }
    paths = {
        "complianceassessment": "compliance-assessments",
        "requirementassessment": "requirement-assessments",
        "requirementassignment": "requirement-assignments",
    }
    compared = 0
    for world in range(ASSIGNMENT_WORLDS):
        with transaction.atomic():
            users, folders = _build_world(rng, root)
            for d in folders[1:]:
                if rng.random() < 0.6:
                    perimeter = Perimeter.objects.create(name=f"A{world}", folder=d)
                    create_audit({"name": f"Audit {d.name}", "perimeter": perimeter, "framework": framework})
            audits = list(ComplianceAssessment.objects.all())
            for audit in audits:
                items = list(audit.requirement_assessments.filter(requirement__assessable=True))
                for _ in range(rng.randint(0, 2)):
                    g = RequirementAssignment.objects.create(
                        compliance_assessment=audit, folder=audit.folder, status=rng.choice(statuses)
                    )
                    g.assignees.set(rng.sample(users, rng.randint(1, 2)))
                    g.requirement_assessments.set(rng.sample(items, rng.randint(1, min(3, len(items)))))
            oracle = Oracle(root.id)
            started = [
                (set(g.assignees.values_list("id", flat=True)), g)
                for g in RequirementAssignment.objects.exclude(status="draft")
            ]
            for user in users:
                user = User.objects.get(pk=user.pk)
                if not user.is_active:
                    continue
                mine = [g for assignees, g in started if user.id in assignees]
                via = {
                    "requirementassignment": {g.pk for g in mine},
                    "complianceassessment": {g.compliance_assessment_id for g in mine},
                    "requirementassessment": {
                        pk for g in mine for pk in g.requirement_assessments.values_list("id", flat=True)
                    },
                }
                for name in ASSIGNED_MODELS:
                    model = models[name]
                    by_folder = set(
                        model.objects.filter(  # type: ignore[attr-defined]
                            folder_id__in=oracle.allowed(user, f"view_{name}")
                        ).values_list("id", flat=True)
                    )
                    expected = by_folder | via[name]
                    assert _list_ids(user, paths[name]) == expected, (world, user.email, name)
                    for obj in model.objects.all():  # type: ignore[attr-defined]
                        assert rbac.can_on_object(user, "view", obj) == (obj.pk in expected), (world, name)
                        compared += 1
            transaction.set_rollback(True)
    assert compared > 1000
