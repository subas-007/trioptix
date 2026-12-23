# ADR-0004 — Auditee access is assignment-only, inside the resolver

- **Status:** Accepted by the product owner, 2026-12-21. **Spec:** §6.2, §6.3, §7.6. **Resolves:** OQ-03, informs OQ-14.

## Context
The §6.2 matrix gives the Auditee role access "only via assignment". A plain folder grant would show the auditee every audit in the domain.

## Decision
The Auditee role holds **no** folder-level view or change permission on ComplianceAssessment, RequirementAssessment or Evidence. An `assignment_scope(user)` function **inside `iam/rbac.py`** grants view on the assigned audits and requirement assessments, plus the gated change described by LG-04. The rule is evaluated per folder: if a user also gets `change_requirementassessment` in that folder through another role, the normal path applies (OQ-14). Personal access tokens are self-scoped.

## Consequences
There is still one authorization path. The oracle test is extended with assignments.
