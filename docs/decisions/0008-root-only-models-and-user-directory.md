# ADR-0008 — Root-only models, the user directory, and the role-assignment escalation guard

- **Status:** Accepted (tech lead), 2026-12-22. **Spec:** §6.1, §6.2, §6.3. **Resolves:** OQ-05; generalises it.

## Context

Users, roles, filtering labels, global settings and feature flags exist only in the root folder. Domain roles are granted on domains, and a domain grant never covers root. Read literally, the §6.2 matrix therefore gives nothing to its "V" cells for these objects. For example, a Domain manager who has "V" on Role or FilteringLabel would see no roles or labels, and the owner and assignee pickers would be empty (OQ-05).

Also, "V C (own domain)" on RoleAssignment lets a Domain manager edit assignments in their own domain. Without a limit, they could raise someone (or themselves) to Administrator inside that domain.

## Decision

All of these rules live in `iam/rbac.py` and nowhere else.

1. **Root-only global permissions.** For `view_user`, `view_role`, `view_filteringlabel`, `add_filteringlabel`, `view_globalsettings` and `view_featureflags`: if the user holds the permission through any role assignment, root is added to `allowed_folder_ids` for that permission. `change_*` and `delete_*` on these models still need a real grant on root, which only Administrators have. Because the rule changes `allowed_folder_ids` itself, the oracle invariant (`is_access_allowed` ⇔ membership ⇔ list endpoint) still holds.
2. **User directory.** Any user can always view themself. Non-administrators get a limited serializer: `{id, email, first_name, last_name}`. The Auditee role does **not** hold `view_user`, so an auditee sees only themself (OQ-05). The viewset picks the serializer with a resolver call (`change_user` on root), so there is no permission filtering inside the serializer.
3. **Personal access tokens are owner-only**, whatever the roles say.
4. **Escalation guard.** A non-administrator who creates or changes a role assignment may grant only a role whose every permission they already hold on every folder in `perimeter_folders`. Otherwise the API returns a 400 on `role`.
5. **Create order.** A caller who doesn't hold `add_<model>` in any folder gets 403 before payload validation. So link-gate 400s ("Object not found or not accessible.") never reach someone who couldn't create the object anyway.

## Consequences

- The §6.2 "V" cells for these objects work for domain roles.
- `current-user.permissions` reports root for these codenames, so the navigation rule (LG-23) matches the API.
- The oracle test models rule 1 explicitly. The role-matrix test encodes rule 5.
