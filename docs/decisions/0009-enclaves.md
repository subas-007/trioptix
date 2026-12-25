# ADR-0009 — Enclaves: restricted areas inside a domain

- **Status:** Accepted (tech lead), 2026-12-25. **Spec:** §6.1 (folder type `EN`, "enclave, R3"),
  §6.3. **Plan:** [15](../15-Hardening-Plan.md), P1-2.

## Context

The spec reserves the folder type `EN` for enclaves and says nothing more. Some work needs records
that even the people who run a domain should not see: an M&A project, an internal investigation,
a sensitive incident. With domains only, a recursive role on a parent domain, or the
administrators' role on the root, reaches everything below it.

## Decision

1. **Shape.** An enclave's parent is a domain. An enclave contains no folders. It holds the same
   records as a domain (perimeters, audits, controls, evidence and so on), and gets the same five
   builtin groups. Its type is chosen when it is created and doesn't change. It can move to
   another domain; nothing can move under it.
2. **Access** (in `iam.rbac._grants`, the only place grants are worked out):
   - A recursive role assignment doesn't reach an enclave below the folders it lists. This holds
     for every role, Administrator included.
   - An assignment that lists the enclave itself reaches its records, as a domain assignment does.
   - An inherited role still reaches the enclave as a container, for `view_folder`: people see
     that it exists and what it is called.
   - From the root only, an inherited role reaches the enclave's folder, user group and role
     assignment permissions. So only an administrator can manage who has a role in an enclave,
     and every grant is recorded in the audit log. A domain manager of the parent can't add
     themselves to it.
3. Library objects (local reference controls and threats) stay in domains, because they are
   meant to be shared.

## Consequences

- Lists, dashboards, metrics, feeds, exports, the assistant and the MCP tools need no change:
  they all read through the resolver.
- An administrator does not see an enclave's records unless they give themselves a role on it.
  That role, and its removal, are in the audit log.
- The access oracle models the rule independently, from raw tables, and random worlds include
  enclaves.
