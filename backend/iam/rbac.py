"""Authorization resolver — the ONLY access path (Spec §6.3, LG-03, ADR-0004, ADR-0008).

ALLOWED(u, p, F) = u.is_active ∧ ( GRANT(u, p, F) ∨ REF_VIEW(p, F) ∨ GLOBAL(u, p, F) )

* GRANT: a role assignment whose role holds p covers F (listed, or a descendant when recursive).
  ENCLAVE (P1-2): a recursive assignment does not reach an enclave below the folders it lists,
  except as a container: `view_folder` always, and every folder, user group and role assignment
  permission when the assignment lists the root (administrators). Only an assignment that lists
  the enclave itself reaches its content.
* REF_VIEW: view of a referential model in root is granted to every active user (Spec §6.2).
* GLOBAL (ADR-0008): some models live only in root (users, roles, labels, settings). Holding p
  for such a model in *any* folder also covers root for p. Change/delete stay root-grant only.
* ASSIGNED (ADR-0004): view of audits, requirement assessments, assignments and their evidences
  is also granted to the assignees of a started assignment, whatever their roles. Edits through an
  assignment are a separate, field-limited gate (LG-04) checked by the requirement view.

Results are memoized per user object for the length of one request.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from django.db import models
from django.db.models import Q, QuerySet

from iam.models import Folder, FolderAncestor, RoleAssignment, User

REFERENTIAL_MODELS = frozenset(
    {
        "framework",
        "requirementnode",
        "referencecontrol",
        "threat",
        "riskmatrix",
        "storedlibrary",
        "loadedlibrary",
    }
)
# Models whose objects all live in root. view_/add_ codenames held anywhere extend to root (ADR-0008).
ROOT_ONLY_GLOBAL_PERMS = frozenset(
    {
        "view_user",
        "view_role",
        "view_filteringlabel",
        "add_filteringlabel",
        "view_globalsettings",
        "view_featureflags",
        "view_formschema",
    }
)

#: An enclave is reached through an inherited role only as a container (P1-2): seen by anyone with
#: an inherited role, managed (its groups and role assignments) only from the root.
ENCLAVE_SEEN = frozenset({"view_folder"})
ENCLAVE_MANAGED_MODELS = frozenset({"folder", "usergroup", "roleassignment"})

_CACHE_ATTR = "_rbac_cache"


def _cache(user: Any) -> dict[str, Any]:
    cache = getattr(user, _CACHE_ATTR, None)
    if cache is None:
        cache = {}
        setattr(user, _CACHE_ATTR, cache)
    return cache


def clear_cache(user: Any) -> None:
    if hasattr(user, _CACHE_ATTR):
        delattr(user, _CACHE_ATTR)


def _is_active_user(user: Any) -> bool:
    return bool(user is not None and getattr(user, "is_authenticated", False) and user.is_active)


def effective_assignments(user: Any) -> QuerySet[RoleAssignment]:
    """Direct ∪ via the user's groups; empty if the user is inactive."""
    if not _is_active_user(user):
        return RoleAssignment.objects.none()
    return RoleAssignment.objects.filter(Q(user_id=user.pk) | Q(user_group__users__id=user.pk)).distinct()


def _grants(user: Any) -> dict[str, set[uuid.UUID]]:
    """codename -> folder ids covered by role assignments (GRANT only)."""
    cache = _cache(user)
    if "grants" in cache:
        return cache["grants"]  # type: ignore[no-any-return]
    grants: dict[str, set[uuid.UUID]] = {}
    assignments = list(effective_assignments(user).prefetch_related("perimeter_folders", "role__permissions"))
    recursive_roots = {f.id for a in assignments if a.is_recursive for f in a.perimeter_folders.all()}
    descendants: dict[uuid.UUID, set[uuid.UUID]] = {}
    for anc, desc in FolderAncestor.objects.filter(ancestor_id__in=recursive_roots).values_list(
        "ancestor_id", "descendant_id"
    ):
        descendants.setdefault(anc, set()).add(desc)
    enclaves = enclave_ids(user) if recursive_roots else set()
    root_id = _root_id(user) if enclaves else None
    for a in assignments:
        covered: set[uuid.UUID] = set()
        seen: set[uuid.UUID] = set()  # enclaves reached as containers only
        managed: set[uuid.UUID] = set()  # ... from the root
        for f in a.perimeter_folders.all():
            covered.add(f.id)
            if a.is_recursive:
                below = descendants.get(f.id, set())
                closed = (below & enclaves) - {f.id}
                covered |= below - closed
                seen |= closed
                if f.id == root_id:
                    managed |= closed
        for perm in a.role.permissions.all():
            reach = grants.setdefault(perm.codename, set())
            reach.update(covered)
            if perm.codename in ENCLAVE_SEEN:
                reach.update(seen)
            if _model_of(perm.codename) in ENCLAVE_MANAGED_MODELS:
                reach.update(managed)
    cache["grants"] = grants
    return grants


def enclave_ids(user: Any) -> set[uuid.UUID]:
    """Every enclave's id, memoized with the user's other results for the request."""
    cache = _cache(user)
    if "enclaves" not in cache:
        cache["enclaves"] = set(
            Folder.objects.filter(content_type=Folder.ContentType.ENCLAVE).values_list("id", flat=True)
        )
    return cache["enclaves"]  # type: ignore[no-any-return]


def _root_id(user: Any) -> uuid.UUID:
    cache = _cache(user)
    if "root" not in cache:
        cache["root"] = Folder.get_root_folder_id()
    return cache["root"]  # type: ignore[no-any-return]


def _model_of(perm_codename: str) -> str:
    return perm_codename.split("_", 1)[1] if "_" in perm_codename else ""


def allowed_folder_ids(user: Any, perm_codename: str) -> set[uuid.UUID]:
    if not _is_active_user(user):
        return set()
    grants = _grants(user)
    covered = set(grants.get(perm_codename, set()))
    if perm_codename.startswith("view_") and _model_of(perm_codename) in REFERENTIAL_MODELS:
        covered.add(_root_id(user))
    if perm_codename in ROOT_ONLY_GLOBAL_PERMS and grants.get(perm_codename):
        covered.add(_root_id(user))
    return covered


def is_access_allowed(user: Any, perm_codename: str, folder: Folder | uuid.UUID) -> bool:
    folder_id = folder if isinstance(folder, uuid.UUID) else folder.pk
    return folder_id in allowed_folder_ids(user, perm_codename)


def holds_permission_anywhere(user: Any, perm_codename: str) -> bool:
    return bool(allowed_folder_ids(user, perm_codename))


def user_permission_map(user: Any) -> dict[str, list[str]]:
    """current-user `permissions: {codename: [folder_ids]}` (LG-23). Same rule as the API."""
    if not _is_active_user(user):
        return {}
    codenames = set(_grants(user)) | {f"view_{m}" for m in REFERENTIAL_MODELS}
    result = {}
    for codename in sorted(codenames):
        ids = allowed_folder_ids(user, codename)
        if ids:
            result[codename] = sorted(str(i) for i in ids)
    return result


# --- object scoping ---------------------------------------------------------------


def iam_folder_path(model: type[models.Model]) -> str:
    """ORM path from `model` to its IAM folder id, following IAM_SCOPE_FIELD chains."""
    path: list[str] = []
    current: Any = model
    for _ in range(10):
        if current is Folder:
            return "__".join(path) if path else "id"
        scope = getattr(current, "IAM_SCOPE_FIELD", None)
        field_names = {f.name for f in current._meta.get_fields()}
        if scope is None and "folder" in field_names:
            return "__".join([*path, "folder"])
        if scope is None:
            raise LookupError(f"{current.__name__} has neither a folder nor IAM_SCOPE_FIELD")
        path.append(scope)
        current = current._meta.get_field(scope).related_model
    raise LookupError(f"IAM_SCOPE_FIELD chain too deep for {model.__name__}")


def get_iam_folder(obj: models.Model) -> Folder:
    for _ in range(10):
        if isinstance(obj, Folder):
            return obj
        scope = getattr(type(obj), "IAM_SCOPE_FIELD", None)
        if scope is None:
            if hasattr(obj, "folder_id"):
                return obj.folder  # type: ignore[attr-defined,no-any-return]
            raise LookupError(f"{type(obj).__name__} has neither a folder nor IAM_SCOPE_FIELD")
        obj = getattr(obj, scope)
    raise LookupError("IAM_SCOPE_FIELD chain too deep")


def _perm(verb: str, model: type[models.Model]) -> str:
    return f"{verb}_{model._meta.model_name}"


# --- assignment scope (ADR-0004, LG-04) ------------------------------------------------------
# An assignee sees what it was assigned, whatever its roles: model -> ORM path to the assignees.
# The path's prefix (without "assignees") leads to the assignment, so status filters the same row.
ASSIGNMENT_SCOPE_PATHS = {
    "requirementassignment": "assignees",
    "requirementassessment": "assignments__assignees",
    "complianceassessment": "requirement_assignments__assignees",
    "evidence": "requirement_assessments__assignments__assignees",
    "evidencerevision": "evidence__requirement_assessments__assignments__assignees",
}
# RequirementAssignment.Status values (iam does not import core). A draft is still being prepared,
# so it is not shown to its assignees; LG-04 lets them edit only in the editable states.
ASSIGNMENT_VISIBLE_STATUSES = ("in_progress", "submitted", "changes_requested", "closed")
ASSIGNMENT_EDITABLE_STATUSES = ("in_progress", "changes_requested")


def _assignment_filter(model: type[models.Model], user: Any, statuses: Iterable[str]) -> Q:
    """One filter() argument, so the assignee, the team and the status meet on the same assignment
    row. R2-2: a member of an assigned team counts as an assignee."""
    path = ASSIGNMENT_SCOPE_PATHS[model._meta.model_name or ""]
    prefix = path[: -len("assignees")]
    return (Q(**{f"{path}__id": user.pk}) | Q(**{f"{prefix}teams__members__id": user.pk})) & Q(
        **{f"{prefix}status__in": list(statuses)}
    )


def assignment_view_q(user: Any, model: type[models.Model]) -> Q | None:
    """View granted through assignments, or None when the model has no assignment scope."""
    if model._meta.model_name not in ASSIGNMENT_SCOPE_PATHS or not _is_active_user(user):
        return None
    ids = model.objects.filter(_assignment_filter(model, user, ASSIGNMENT_VISIBLE_STATUSES))  # type: ignore[attr-defined]
    return Q(pk__in=ids.values("pk"))


def assignee_editable(user: Any, model: type[models.Model]) -> QuerySet[Any]:
    """Objects of `model` reachable from an assignment the user may work on now (LG-04 ASG)."""
    if model._meta.model_name not in ASSIGNMENT_SCOPE_PATHS or not _is_active_user(user):
        return model.objects.none()  # type: ignore[attr-defined,no-any-return]
    return model.objects.filter(  # type: ignore[attr-defined,no-any-return]
        _assignment_filter(model, user, ASSIGNMENT_EDITABLE_STATUSES)
    ).distinct()


def can_edit_as_assignee(user: Any, obj: models.Model) -> bool:
    return assignee_editable(user, type(obj)).filter(pk=obj.pk).exists()


#: Personal objects: visible and editable by their owner only, whatever the roles say (ADR-0008).
OWNER_ONLY = frozenset({"personalaccesstoken", "notification"})


def _scoped_ids(user: Any, model: type[models.Model], verb: str) -> QuerySet[Any]:
    folder_ids = allowed_folder_ids(user, _perm(verb, model))
    q = Q(**{f"{iam_folder_path(model)}__in": folder_ids})
    if verb == "view" and (assigned := assignment_view_q(user, model)) is not None:
        q |= assigned
    if model is User and verb == "view" and _is_active_user(user):
        q |= Q(pk=user.pk)  # a user can always see themself (OQ-05)
    if model._meta.model_name in OWNER_ONLY:
        # owner-only, whatever the roles say (ADR-0008)
        q = Q(user_id=user.pk) if _is_active_user(user) else Q(pk__in=[])
    return model.objects.filter(q).values("pk")  # type: ignore[attr-defined,no-any-return]


def viewable_ids(user: Any, model: type[models.Model]) -> QuerySet[Any]:
    return _scoped_ids(user, model, "view")


def changeable_ids(user: Any, model: type[models.Model]) -> QuerySet[Any]:
    return _scoped_ids(user, model, "change")


def deletable_ids(user: Any, model: type[models.Model]) -> QuerySet[Any]:
    return _scoped_ids(user, model, "delete")


def can_on_object(user: Any, verb: str, obj: models.Model) -> bool:
    """Point-form object check. Agrees with viewable_ids/changeable_ids/deletable_ids."""
    model = type(obj)
    if model._meta.model_name in OWNER_ONLY:
        return _is_active_user(user) and obj.user_id == user.pk  # type: ignore[attr-defined]
    if model is User and verb == "view" and _is_active_user(user) and obj.pk == user.pk:
        return True
    if is_access_allowed(user, _perm(verb, model), get_iam_folder(obj)):
        return True
    if verb == "view" and (assigned := assignment_view_q(user, model)) is not None:
        return bool(model.objects.filter(assigned, pk=obj.pk).exists())  # type: ignore[attr-defined]
    return False


def is_admin(user: Any) -> bool:
    """Administrator = may change users in root (only the Administrator role has it)."""
    return _is_active_user(user) and is_access_allowed(user, "change_user", _root_id(user))


def assignments_for(user_ids: Iterable[Any]) -> QuerySet[RoleAssignment]:
    """For IAM screens only: the role assignments that name these users directly."""
    return RoleAssignment.objects.filter(user_id__in=list(user_ids))
