# 01 — Software Requirements Specification (R1)

## 1. Introduction

### 1.1 Purpose
This SRS restates the build Spec as numbered, testable requirements. Each requirement has a priority, a source section and a verification method, so it can be traced to features (02), design (03–06) and tests (09–10).

### 1.2 Product scope
A self-hostable GRC platform that links frameworks, compliance audits, reusable applied controls, evidence, assets, risk scenarios and remediation in one data model, with access scoped by organizational domain (folder). API first: every UI action is a documented REST call and every business rule lives in the backend (§1.1, §1.2).

### 1.3 Definitions
See Spec Appendix C. Additional: **Resolver** = `iam/rbac.py` (§6.3); **A(audit)** = assessable ∧ selected requirement assessments (§7.1); **BFF** = SvelteKit server acting as backend-for-frontend (§4.1).

### 1.4 Priority and verification keys
- **Priority:** `M` = MUST (normative, R1), `S` = SHOULD (R1, may slip with an ADR), `D` = Deferred (R2/R3, shape only).
- **Verification:** `T` automated test, `I` inspection / CI check, `D` demonstration (E2E or UAT), `A` analysis.

## 2. Overall description

### 2.1 Personas and user classes (§1.3)

| ID | Persona | Builtin role | Primary needs | Typical access |
|---|---|---|---|---|
| P1 | Administrator | Administrator (root, recursive) | Workspace setup, users, roles, libraries, settings | Everything |
| P2 | Domain manager (CISO / GRC lead) | Domain manager (domain) | Run audits and risk assessments, assign, review | VACD in own domains |
| P3 | Analyst | Analyst (domain) | Fill in assessments, controls, evidence, risks | VACD operational objects in domains |
| P4 | Approver | Approver (domain) | Approve risk acceptances/exceptions (R2) | View; approve (R2) |
| P5 | Reader / auditor | Reader (domain) | View within scope, export | View only |
| P6 | Auditee / respondent | Auditee (domain) | Answer only assigned requirements, submit | Assignment-gated |
| P7 | Automation client | PAT owner | Scripted API access | Same as owning user |

### 2.2 Operating environment
Docker Compose on a single host: Caddy 2 (TLS, :8443) → SvelteKit SSR (node :3000) and Django/gunicorn (:8000) → PostgreSQL 16+; private file storage (local volume or S3-compatible). Modern evergreen browsers. (§3, §4, §15.3)

### 2.3 Constraints
- Fixed technology stack (§3) — no substitutions; version deviations recorded in an ADR.
- Licensing: write code independently; never touch `enterprise/` of the source; ship only the synthetic demo library (§2).
- Original branding; product name lives in one constant in backend settings and `frontend/src/lib/config.ts` (§2.4).

### 2.4 Assumptions
- Single-tenant, one organization per installation.
- Server timezone defaults to UTC (§7.12).
- English UI in R1, with a French stub proving i18n plumbing (§11.4). *French (dropped on the owner's decision of 2026-12-24): the UI is English only; every string still goes through Paraglide.*

---

## 3. Functional requirements

### 3.1 Authentication & session (AUTH)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-AUTH-01 | Users log in with email + password; `POST /api/iam/login/` returns `{token, expiry}` (knox). | M | §4.1, §9.2 | T, D |
| FR-AUTH-02 | Failed login returns the generic message `"Invalid credentials."` with no user enumeration. | M | §8.1 | T |
| FR-AUTH-03 | Login is rate-limited to 5 failures per 15 min per IP+email; the 6th attempt returns 429. | M | §8.1 | T |
| FR-AUTH-04 | The SvelteKit server stores the token in an `httpOnly`, `secure`, `sameSite=lax` cookie; browser JS never sees it. | M | §4.1 | T, I |
| FR-AUTH-05 | `hooks.server.ts` resolves `locals.user` via `GET /api/iam/current-user/` and redirects unauthenticated `(app)` routes to `/login?next=…`, accepting only same-origin relative `next`. | M | §4.1 | T |
| FR-AUTH-06 | Logout revokes the knox token and deletes the cookie. | M | §4.1, §8.3 | T |
| FR-AUTH-07 | Token TTL = `AUTH_TOKEN_TTL` (3600 s) with auto-refresh on use up to `AUTH_TOKEN_AUTO_REFRESH_TTL` (36000 s). | M | §4.1 | T |
| FR-AUTH-08 | `POST /api/iam/first-run/` creates the first administrator only when no user exists; afterwards it permanently returns 403. Optional env bootstrap `ADMIN_EMAIL`/`ADMIN_PASSWORD` read once. | M | §8.2 | T |
| FR-AUTH-09 | Passwords: Argon2 first hasher, minimum length 12, Django validators on. | M | §8.1 | T, I |
| FR-AUTH-10 | `POST /api/iam/change-password/` lets a user change their password. | M | §9.2 | T |
| FR-AUTH-11 | Personal Access Tokens: create (secret shown once), list, revoke; max expiry 365 days; `Authorization: Token <pat>`; `last_used_at` tracked. | M | §6.1, §4.1 | T |
| FR-AUTH-12 | Deactivating a user revokes all their tokens and ignores all their grants. | M | §6.1, §8.3 | T |
| FR-AUTH-13 | Password reset by email, invitations. | D | §1.4 R2 | — |
| FR-AUTH-14 | MFA, SSO (OIDC/SAML), SCIM. | D | §1.4 R3 | — |

### 3.2 Identity & access management (IAM)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-IAM-01 | Exactly one root folder (`GL`, builtin) is created by migration; domains (`DO`) may nest; sibling names unique. | M | §6.1 | T |
| FR-IAM-02 | Folder ancestor/descendant helpers (recursive CTE or closure table). | M | §6.1 | T |
| FR-IAM-03 | Deleting a domain cascades to all its content; the UI requires typing the domain name; `GET /{id}/cascade-info/` lists impact. | M | §6.1, §11.2 | T, D |
| FR-IAM-04 | Perimeters: CRUD inside a domain with `lc_status`; no access-control effect. | M | §6.1 | T |
| FR-IAM-05 | Users: email login (case-insensitive unique), preferences `{lang, theme}`; managed only with `add_user`/`change_user` on root; `POST /{id}/deactivate/`. | M | §6.1 | T |
| FR-IAM-06 | Creating a domain auto-creates 5 builtin groups (Domain manager, Analyst, Reader, Approver, Auditee) each with a recursive RoleAssignment on that domain. Global builtin group `Administrators`. | M | §6.1 | T |
| FR-IAM-07 | Group membership is edited on the group via `POST /user-groups/{id}/members/ {add, remove}` (needs `change_usergroup`). | M | §6.1, §9.2 | T |
| FR-IAM-08 | Builtin roles Administrator, Domain manager, Analyst, Approver, Reader, Auditee with the permission matrix §6.2; admins can create custom roles. | M | §6.1, §6.2 | T |
| FR-IAM-09 | RoleAssignment has exactly one of user/user_group (DB check constraint), a role, perimeter folders, `is_recursive`. | M | §6.1 | T |
| FR-IAM-10 | All authorization decisions go through the resolver functions `effective_assignments`, `allowed_folder_ids`, `is_access_allowed`, `get_iam_folder`, `viewable_ids` (+ changeable/deletable). | M | §6.3, §18.5 | T, I |
| FR-IAM-11 | Every authenticated active user may view referential objects in root (rule lives only in the resolver). | M | §6.2 | T |
| FR-IAM-12 | List endpoints never return out-of-scope objects; out-of-scope detail GET returns 404. | M | §6.3 | T |
| FR-IAM-13 | Verb mapping GET/HEAD→view, POST→add, PUT/PATCH→change, DELETE→delete; DELETE on `builtin=True` always denied. | M | §6.3 | T |
| FR-IAM-14 | Create checks `add_<model>` on the target folder, else 403 with the fixed message. | M | §6.3 | T |
| FR-IAM-15 | Every FK/M2M id in a write payload must be viewable, else 400 `"Object not found or not accessible."` | M | §6.3, §7.11 | T |
| FR-IAM-16 | Moving an object between folders requires `change` on the old and `add` on the new folder. | M | §6.3 | T |
| FR-IAM-17 | Every model has a `folder` or declares `IAM_SCOPE_FIELD`; a startup check fails otherwise. | M | §5 | T |
| FR-IAM-18 | `GET /api/folders/tree/` returns the folders the user can view. `GET /api/permissions/` lists permissions. | M | §9.2 | T |
| FR-IAM-19 | Teams, Actor abstraction, default folder role. | D | §1.4, §5 | — |

### 3.3 Libraries & referential catalog (LIB)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-LIB-01 | Upload YAML/JSON library (multipart, ≤10 MB) to `stored-libraries/upload/`; parse with `yaml.safe_load` only; validate against JSON Schema; reject unknown top-level keys. | M | §6.4.1 | T |
| FR-LIB-02 | Reject an existing (urn, version) and any lower version than one already stored. | M | §6.4.2 | T |
| FR-LIB-03 | Import in one transaction: dependencies first (missing → 400 listing them), create objects, resolve `parent_urn` tree, preserve sibling order (`order_id`). | M | §6.4.3 | T |
| FR-LIB-04 | Loaded referential objects are read-only via API (PUT/PATCH/DELETE → 403). | M | §6.4.4 | T |
| FR-LIB-05 | Unload (`DELETE loaded-libraries/{id}`) only when no object is in use; else 400 listing blockers. | M | §6.4.5 | T |
| FR-LIB-06 | URNs lowercase in format `urn:<packager>:risk:<type>:<id>`; DB links always use UUIDs. | M | §6.4.7–8 | T |
| FR-LIB-07 | `translations` served per `Accept-Language` with fallback to the library locale. | M | §6.4.9 | T |
| FR-LIB-08 | Risk matrix validation on load: grid has len(probability) rows × len(impact) cols, all values valid risk ids. | M | §7.8 | T |
| FR-LIB-09 | Read-only endpoints: frameworks (+ `/{id}/tree/`), requirement nodes (filter framework), risk matrices. | M | §9.2 | T |
| FR-LIB-10 | Reference controls and threats: library-sourced (read-only) and local (editable, in domains). | M | §6.4 | T |
| FR-LIB-11 | Ship the synthetic **Demo Security Baseline** (4 sections, 16 requirements, IGs core/advanced, 10 reference controls, 6 threats, 5×5 matrix), CC0. | M | §2.5, §13, App. B | T, I |
| FR-LIB-12 | Each library records `copyright` and `provider`. | M | §2.5 | T |
| FR-LIB-13 | Library update with migration; Excel import; mapping sets; library builder. | D | §1.4 | — |

### 3.4 Compliance (CMP)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-CMP-01 | Create audit (ComplianceAssessment) on a perimeter + framework; folder = perimeter.folder; framework immutable; (name, version) unique per perimeter; auto ref_id `CA-n`. | M | §6.5 | T |
| FR-CMP-02 | On create, in one transaction, generate one RequirementAssessment per RequirementNode (assessable or not); copy min/max score and scores_definition from framework. | M | §6.5 | T |
| FR-CMP-03 | Implementation groups: default selection = IGs with `default_selected`; changing the selection recomputes `selected` and never deletes data. | M | §6.5, §7.5 | T |
| FR-CMP-04 | Optional `baseline` audit (same framework, viewable) copies result, status, score, is_scored, observation, applied controls, evidences. | M | §6.5 | T |
| FR-CMP-05 | Requirement assessment validation: score within [min,max] when scored; observation required for `not_applicable`; non-assessable nodes cannot be updated. | M | §6.5 | T |
| FR-CMP-06 | Metrics: progress (§7.2), result distribution + compliance % (§7.3), weighted average score (§7.4) via `GET /{id}/metrics/` and on list/detail. | M | §7.2–7.4 | T |
| FR-CMP-07 | `due_date ≥ today` on create (400); warning only on update. | M | §6.5 | T |
| FR-CMP-08 | `done` status blocked while progress < 100 unless `force=true` by a user with change permission. | M | §7.7 | T |
| FR-CMP-09 | Lock/unlock audit; while locked, all requirement-assessment edits are rejected for everyone with 403 `"Audit is locked."` (OQ-04 resolved). | M | §6.5, §7.6 | T |
| FR-CMP-10 | `GET /{id}/tree/` returns the nested tree with RA summaries, honoring assignment scope for auditees. | M | §9.2 | T |
| FR-CMP-11 | `GET /{id}/export/csv/` exports the audit. | M | §9.2 | T |
| FR-CMP-12 | Reviewer flag per requirement: `review_state`, `review_observation`. | M | §6.5 | T |
| FR-CMP-13 | Gap → remediation: `POST requirement-assessments/{id}/create-applied-control/` creates a `to_do` control in the audit's folder and links it, atomically; UI offers it on non/partially compliant. | M | §7.10 | T, D |
| FR-CMP-14 | Questions/answers, reviews, XLSX/PDF export, campaigns. | D | §1.4 | — |

### 3.5 Assignment workflow (ASG)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-ASG-01 | Create a RequirementAssignment with ≥1 assignee and ≥1 assessable RA from the same audit; folder = audit folder; status `draft`. | M | §6.5 | T |
| FR-ASG-02 | An RA belongs to at most one non-closed assignment; overlap → 400 listing conflicting requirements. | M | §6.5 | T |
| FR-ASG-03 | State machine per §7.6 (start, submit, request-changes, close, reopen, reopen-for-editing); any other transition → 409 `"Invalid transition from <a> to <b>."` | M | §7.6 | T |
| FR-ASG-04 | Submit requires every assigned RA result ≠ `not_assessed`; else 400 with `missing` ref_ids. | M | §7.6, §9.3 | T |
| FR-ASG-05 | `request-changes` requires non-empty notes (≤2000). | M | §7.6 | T |
| FR-ASG-06 | Every transition writes a RequirementAssignmentEvent (type, actor, notes); `GET /{id}/events/`. | M | §6.5 | T |
| FR-ASG-07 | Assignees and RA selection editable only in `draft`, else 409. | M | §7.6 | T |
| FR-ASG-08 | Auditee edit gate: may PATCH an RA only if assignee on an assignment in {in_progress, changes_requested}, and only fields result, score, is_scored, observation, status, evidences, applied_controls (viewable), answers; else 403. | M | §7.6 | T |
| FR-ASG-09 | Analysts/managers are not blocked by assignment state; UI warns when an item is under an active assignment. | M | §7.6 | D |
| FR-ASG-10 | `GET requirement-assignments/mine/` and the My assignments page. | M | §9.2, §11.3 | T, D |
| FR-ASG-11 | Email notifications on transitions. | D | §10 | — |

### 3.6 Controls & evidence (CTL, EVD)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-CTL-01 | AppliedControl CRUD with fields §6.6; auto ref_id `AC-n`; unique name per folder. | M | §6.6 | T |
| FR-CTL-02 | Prefill category, csf_function, name from the chosen reference control (editable). | M | §6.6 | T |
| FR-CTL-03 | Computed read-only `quadrant` (§7.9) and `is_overdue`. | M | §6.6, §7.9 | T |
| FR-CTL-04 | Validation: link http/https only; cost `{build, run}` ≥ 0; progress 0–100; priority 1–4; impact 1–5. | M | §6.6 | T |
| FR-CTL-05 | `GET applied-controls/todo/` (overdue + upcoming) and `POST /{id}/duplicate/`. | M | §9.2 | T |
| FR-CTL-06 | One control may be linked to many requirement assessments and risk scenarios (decoupling). | M | §1.2 | T, D |
| FR-EVD-01 | Evidence CRUD (`EVD-n`, status, expiry, owners, labels); status shown as `expired` when expiry_date < today (computed on read in R1). | M | §6.6 | T |
| FR-EVD-02 | EvidenceRevision: auto-incrementing version per evidence, attachment and/or link (≥1), sha256 hash, size, content type; immutable after creation. | M | §6.6 | T |
| FR-EVD-03 | File acceptance: size ≤ `ATTACHMENT_MAX_SIZE_MB`; MIME by python-magic in the allow-list; SVG/HTML rejected. | M | §6.6, §8.7 | T |
| FR-EVD-04 | Stored under random UUID name, outside web-served paths. | M | §6.6 | T, I |
| FR-EVD-05 | Download via `evidence-revisions/{id}/attachment/` after RBAC check, with `Content-Disposition: attachment`, `nosniff`, `CSP: sandbox`; inline only for images with `?inline=1`. | M | §6.6 | T |
| FR-EVD-06 | Evidence request links, bulk zip; policies, Kanban, calendar; integrations. | D | §1.4 | — |

### 3.7 Assets & risk (AST, RSK)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-AST-01 | Asset CRUD (`AST-n`), type PR/SP, unique name per folder, criticality 1–4. | M | §6.7 | T |
| FR-AST-02 | Parent links: primary assets have no parents, no self-link, no cycles (400). | M | §6.7 | T |
| FR-AST-03 | Security objectives on primary assets only (0–4); supporting assets show computed max over primary ancestors. | M | §6.7 | T |
| FR-AST-04 | DR objectives: rpo ≤ rto ≤ mtd when set (400 otherwise). | M | §6.7 | T |
| FR-AST-05 | Display scale for security objectives is a global setting; storage always 0–4. | M | §6.7 | T |
| FR-RSK-01 | RiskAssessment like audit (`RA-n`) with immutable risk_matrix and optional risk_tolerance. | M | §6.7 | T |
| FR-RSK-02 | RiskScenario (`R-n`) with assets, threats, vulnerabilities, existing and additional controls, inherent/current/residual (p, i). | M | §6.7 | T |
| FR-RSK-03 | Levels computed on every save and bulk path: `-1` if p or i < 0 else `grid[p][i]`; p, i range-validated. | M | §7.8 | T |
| FR-RSK-04 | Non-blocking warning `residual_above_current` when residual level > current level. | M | §7.8 | T |
| FR-RSK-05 | `GET risk-assessments/{id}/matrix/` (cells with scenario ids, current/residual) and CSV export. | M | §9.2 | T |
| FR-RSK-06 | `POST risk-scenarios/{id}/create-applied-control/` links a new control to `applied_controls`. | M | §7.10 | T |
| FR-RSK-07 | Vulnerabilities CRUD with status, severity, references (CVE/KEV flags), assets, controls. | M | §6.7 | T |
| FR-RSK-08 | Risk acceptances, security exceptions, incidents, findings, EBIOS RM, CRQ, BIA. | D | §1.4, §6.9 | — |

### 3.8 Reporting & analytics (RPT)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-RPT-01 | `GET /api/analytics/overview/?folder=` returns every key in §12, computed server-side over viewable ids. | M | §12 | T |
| FR-RPT-02 | Dashboard: donut, stacked bar, bar, heat matrix, lists; every card links to its filtered list. | M | §12 | D |
| FR-RPT-03 | CSV export of every list (current filter). | M | §1.4, §11.2 | T |
| FR-RPT-04 | PDF/XLSX reports, X-rays, custom metrics. | D | §1.4 | — |

### 3.9 Platform (PLT)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-PLT-01 | `GET /api/health/` (no auth, checks DB) and `GET /api/build/` (version, commit). | M | §9.2 | T |
| FR-PLT-02 | Audit log on every operational and IAM model; `GET /api/audit-log/` admin-only, filter by actor, model, date. | M | §5, §8.11 | T |
| FR-PLT-03 | Filtering labels (`^\w{1,36}$`, unique, root); any `add_filteringlabel` holder creates; only admins change/delete. | M | §6.8 | T |
| FR-PLT-04 | Global settings singleton: currency, security_objective_scale (default_language (dropped on the owner's decision of 2026-12-24)). Feature flags singleton; disabled modules hidden in UI and rejected by API. | M | §6.8 | T |
| FR-PLT-05 | OpenAPI 3 at `/api/schema/`; Swagger only when DEBUG. | M | §3, §8.13 | T |
| FR-PLT-06 | List conventions: limit/offset (default 50, max 500), `search`, `ordering`, `folder`, `filtering_labels`, field filters; `{count,next,previous,results}`. | M | §9.1 | T |
| FR-PLT-07 | Read serializers expand relations as `{id, str}`; detail includes `permissions: {change, delete}`. | M | §9.1 | T |
| FR-PLT-08 | Choice endpoints `GET /api/<resource>/<field>/` for every choice field; the UI never hard-codes choices. | M | §9.4 | T |
| FR-PLT-09 | Auto ref_id `<PREFIX>-<n>` per folder generated under `select_for_update` (no duplicates under concurrency). | M | §5 | T |
| FR-PLT-10 | Demo seed: `manage.py seed_demo --reset` (idempotent, demo-tagged only) and admin-only `POST /api/settings/demo-data/` gated by `DEMO_DATA_ENABLED`. | M | §13 | T, D |
| FR-PLT-11 | Huey worker, emails, in-app notifications, webhooks, backup command. | D | §10, §15.4 | — |

### 3.10 Frontend (UI)

| ID | Requirement | Pri | Source | Verify |
|---|---|---|---|---|
| FR-UI-01 | Role-aware collapsible sidebar from one `navData.ts`, grouping order per the approved UI mockups (OQ-20); item visible iff user has `view_<model>` somewhere; auditees see only My assignments. | M | §11.1 | T, D |
| FR-UI-02 | Top bar: title, breadcrumbs, domain switcher (cookie-persisted `?folder=`), theme toggle, user menu (profile, PATs, password, language, logout). | M | §11.1 | D |
| FR-UI-03 | Registry-driven generic CRUD: `crud.ts`, `ModelTable`, `DetailView`, `ModelForm`, `CreateModal`, `DeleteConfirmModal` with cascade info. | M | §11.2 | T, D |
| FR-UI-04 | Specialized screens: first-run wizard, audit detail, requirement panel (Ctrl/Cmd+S, unsaved-change guard), assignments, my assignments, risk assessment detail with heatmaps, risk scenario editor, applied controls list (quadrant filter), libraries, analytics. | M | §11.3 | D |
| FR-UI-05 | Client proxy `fe-api/[...path]` forwards with token and rejects state-changing requests with mismatched `Origin`. | M | §4.1 | T |
| FR-UI-06 | Error pages for 403/404/500; toasts only after server confirmation. | M | §11.1 | D |
| FR-UI-07 | Markdown rendered with sanitize-html allow-list; no unsanitized `{@html}`. | M | §8.6 | T, I |

---

## 4. Non-functional requirements

### 4.1 Security (SEC)

| ID | Requirement | Source | Verify |
|---|---|---|---|
| NFR-SEC-01 | CSRF: BFF origin check + SvelteKit `csrf.checkOrigin`; never `CORS_ALLOW_ALL_ORIGINS`. | §8.5 | T, I |
| NFR-SEC-02 | All input via serializers; no string-formatted raw SQL. | §8.6 | I (lint/grep) |
| NFR-SEC-03 | Response headers: HSTS, nosniff, `Referrer-Policy: same-origin`, `X-Frame-Options: DENY`, CSP `default-src 'self'`. | §8.8 | T |
| NFR-SEC-04 | Secrets from env only; startup fails without `DJANGO_SECRET_KEY` when `DEBUG=False`; structlog redacts password/token/authorization. | §8.9 | T |
| NFR-SEC-05 | Containers non-root, read-only rootfs, `cap_drop: ALL`, `no-new-privileges`, tmpfs `/tmp`; only Caddy publishes a port (127.0.0.1 in dev). | §8.10 | I |
| NFR-SEC-06 | `pip-audit` / `pnpm audit` fail CI on high/critical; gitleaks in CI. | §8.12, §17 | I |
| NFR-SEC-07 | `DEBUG=False` in images; Swagger only in DEBUG. | §8.13 | I |
| NFR-SEC-08 | CI grep: `RoleAssignment.objects` outside `iam/` fails the build. | §18.5 | I |

### 4.2 Quality, performance, operability

| ID | Requirement | Source | Verify |
|---|---|---|---|
| NFR-QLT-01 | Coverage ≥ 85 % lines on `iam/` and `core/`, ≥ 75 % overall. | §14 | I |
| NFR-QLT-02 | OpenAPI validates with `--fail-on-warn`; `makemigrations --check` clean. | §14, §15.4 | I |
| NFR-QLT-03 | mypy, svelte-check, ruff, eslint, prettier clean in CI. | §3, §14 | I |
| NFR-PRF-01 | *(proposed, Spec silent — OQ-10)* List endpoints p95 ≤ 500 ms and audit tree p95 ≤ 1 s on the demo data set + 5 000 RAs on reference hardware. | — | T (perf smoke) |
| NFR-OPS-01 | Clean clone → running app with demo data in ≤ 15 min using only the README. | §17 | D |
| NFR-OPS-02 | Data persists across reloads and container restarts. | §17 | D |
| NFR-OPS-03 | Health probes; structured JSON logging option. | §15.4, §3 | T |

### 4.3 Usability, accessibility, i18n

| ID | Requirement | Source | Verify |
|---|---|---|---|
| NFR-UX-01 | Every list has empty, loading and error-with-retry states. | §11.4 | D |
| NFR-UX-02 | Destructive actions confirmed; folder delete needs typed name. | §11.4 | D |
| NFR-UX-03 | Forms disable submit while saving, map field errors, preserve input. | §11.4 | T, D |
| NFR-UX-04 | Responsive at 360 / 768 / 1280 px; sidebar drawer < 1024 px. | §11.4 | D |
| NFR-A11Y-01 | WCAG 2.1 AA; axe zero serious/critical on main pages light + dark; full keyboard operation of tree, tables, modals, combobox. | §11.4 | T |
| NFR-A11Y-02 | Risk colors always paired with a text label; contrast ≥ 4.5:1. | §11.4 | T, I |
| NFR-I18N-01 | No literal UI strings; all via Paraglide `m.key()`; English complete (French stub (dropped on the owner's decision of 2026-12-24)). | §11.4 | I |

### 4.4 Compliance & licensing

| ID | Requirement | Source | Verify |
|---|---|---|---|
| NFR-LIC-01 | No code copied from the source; if any AGPL code is adapted, AGPL-3.0 applies and `NOTICE.md` records it. | §2 | I |
| NFR-LIC-02 | Only synthetic or license-verified framework content bundled. | §2.5 | I |
| NFR-LIC-03 | Original name, logo, colors; no source branding. | §2.4 | I |

---

## 5. External interface requirements
- **REST API:** §9 (conventions, inventory, payloads, error shapes). The OpenAPI document generated from code is the binding interface description.
- **UI:** §11.
- **Files:** library YAML/JSON (Appendix B shape); evidence uploads (allow-list §6.6).
- **Env configuration:** §15.2.

## 6. Out of scope for R1
Everything marked `D` above, and all R2/R3 cells of §1.4.
