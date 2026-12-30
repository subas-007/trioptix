# Trioptix API: authentication, conventions and errors

The API serves everything the web app shows. Anything the UI can do can be scripted against it.

- **Base URL:** `https://<host>/api/`. Caddy is the only entry point. The examples use `https://localhost:8443/api/`, the default in `.env.example`.
- **Schema:** OpenAPI 3 at `GET /api/schema/`, with a token (since P5: it is not shown to visitors who are not signed in). In the web app, Help links to it. Swagger UI at `/api/schema/swagger/` is served only when `DJANGO_DEBUG=True` (FR-PLT-05).
- **Format:** request bodies are JSON (`Content-Type: application/json`), and responses are JSON unless stated otherwise. Every path ends in `/`.

## 1. Authentication

Each request carries a token in the `Authorization` header:

```
Authorization: Token <token>
```

There are two kinds of token. Both use the same header.

| | Session token | Personal access token (PAT) |
|---|---|---|
| How you get it | `POST /api/iam/login/` | `POST /api/iam/auth-tokens/` (needs a session token) |
| Lifetime | `AUTH_TOKEN_TTL` (default 1 h) | `expiry_days`, 1–365 (default 30) |
| Auto-refresh | Each use extends it, up to `AUTH_TOKEN_AUTO_REFRESH_TTL` (default 10 h) | Never |
| Use for | Interactive use; the web app | Scripts and integrations |

Tokens are stored hashed. The server cannot show a token again after it hands it out.

### 1.1 Log in

```
POST /api/iam/login/
{"email": "ana@example.com", "password": "…"}

200 {"token": "8f1c…", "expiry": "2026-12-22T19:04:11Z"}
```

- A wrong email, a wrong password, an inactive account and a malformed body all return the same response: `400 {"non_field_errors": ["Invalid credentials."]}`. The response never says which part was wrong (LG-01).
- After 5 failed attempts from one client address for one email within 15 minutes, the API returns `429 {"detail": "Too many failed attempts. Try again later."}` until the window passes. A successful login clears that count.
- Two more limits in the same window answer the same way (P5): `LOGIN_MAX_FAILURES_PER_CLIENT` (30) failures from one client address over all emails, which stops one password being tried on many accounts, and `LOGIN_MAX_FAILURES_PER_ACCOUNT` (20) failures for one email from all addresses, which stops guesses shared out over many machines. These two are not cleared by a successful login. An email with no account counts the same, so the answer never tells whether an account exists. Wrong current passwords in `change-password` count against the account too.

### 1.2 Log out

`POST /api/iam/logout/` revokes the token that made the request and returns `204`.

### 1.3 Who am I

`GET /api/iam/current-user/` returns:

```json
{
  "id": "…", "email": "ana@example.com", "first_name": "Ana", "last_name": "Lima",
  "is_admin": false,
  "roles": ["Analyst"],
  "permissions": {"view_perimeter": ["<folder id>", "…"], "change_perimeter": ["<folder id>"]},
  "preferences": {"theme": "system"},
  "first_login": false
}
```

`permissions` maps each permission codename to the folders where you hold it. It tells a client what to offer. The server checks every request again on its own.

`PATCH /api/iam/current-user/` with `{"preferences": {"theme": "dark"}}` updates your own preferences. `theme` is one of light, dark or system. The interface is English only, so there is no `lang` preference (`400` if one is sent).

### 1.4 Change password

`POST /api/iam/change-password/` with `{"old_password": "…", "new_password": "…"}` returns `204`. A wrong current password returns `400` on `old_password`. A new password that fails the password rules returns `400` on `new_password`, with one message per broken rule.

### 1.5 First run

`GET /api/iam/first-run/` returns `{"available": true}` only while no user exists. In that state, `POST /api/iam/first-run/` with `{"email", "password"}` creates the first administrator and returns `201` with a session token. After that, the POST returns `403`.

### 1.6 Personal access tokens

```
POST /api/iam/auth-tokens/   {"name": "nightly export", "expiry_days": 90}
201 {"id": "…", "name": "nightly export", "expiry": "…", "token": "<shown once>"}

GET    /api/iam/auth-tokens/        your tokens (no secrets)
DELETE /api/iam/auth-tokens/<id>/   revoke → 204
```

You see and revoke only your own tokens. A PAT carries the rights of its owner. Deactivating the owner stops all of their tokens.

## 2. What you can see and do

- Every object belongs to a **folder**: the root, or a **domain**. Your rights come from role assignments on folders, mostly through group membership (for example *Acme - Analyst*). A right on a domain also covers its sub-domains.
- **Lists only contain objects you may view.** Nothing outside your scope appears, and counts don't include it.
- **An object outside your scope returns `404`, not `403`.** The API never confirms that something you may not see exists.
- **An object you can see but may not change returns `403`** on `PATCH`, `PUT` and `DELETE`.
- **Creating** needs the `add_<model>` right on the target folder. Without that right anywhere, `POST` returns `403` before the body is validated. A `folder` you may not create in returns the same `403`, whether you can see it or not.
- **Linking** to another object (a foreign key or many-to-many field) needs view rights on that object. A link you can't see returns `400` with `"Object not found or not accessible."` on that field.
- **Moving** an object to another folder needs `change_<model>` where it is now and `add_<model>` where it is going.
- **Builtin** objects (builtin roles and groups) cannot be deleted. Trying returns `403`.

Detail responses (`GET /<resource>/<id>/`) include `"permissions": {"change": bool, "delete": bool}` for the caller.

## 3. Resources (Phase 1: platform)

| Resource | Path | Notes |
|---|---|---|
| Domains and folders | `/api/folders/` | `?content_type=DO` for domains. `GET /<id>/cascade-info/` |
| Perimeters | `/api/perimeters/` | `ref_id` is generated (`PER-…`) when left out |
| Users | `/api/users/` | Admins see every field. Others see a directory of `id, email, first_name, last_name`. `POST /<id>/deactivate/`, `/activate/` |
| User groups | `/api/user-groups/` | `POST /<id>/members/` with `{"add": [ids], "remove": [ids]}` |
| Roles | `/api/roles/` | `permissions` is a list of codenames |
| Role assignments | `/api/role-assignments/` | |
| Permissions | `/api/permissions/` | Read-only catalogue of codenames |
| Filtering labels | `/api/filtering-labels/` | Always created in the root |
| Global settings | `/api/settings/global/` | `GET`, or `PATCH {"value": {…}}` (administrators) |
| Feature flags | `/api/settings/feature-flags/` | Same shape as global settings |
| Audit log | `/api/audit-log/` | Needs `view_logentry`. Filters: `actor`, `model`, `date_from`, `date_to` |
| Health / build | `/api/health/` (public), `/api/build/` | |

## 3a. Resources (Phase 2: libraries and compliance)

| Resource | Path | Notes |
|---|---|---|
| Stored libraries | `/api/stored-libraries/` | Administrators. `POST upload/` (multipart `file`, YAML or, from release 3, an `.xlsx` workbook in the import-kit layout), `GET templates/` (the import-kit templates: `key`, `title`, `edition`, `provider`, `requirements`, `note`), `GET templates/<key>/` (the workbook), `POST /<id>/import/` (dependencies load first), `GET /<id>/content/`. A refused file returns `400 {"errors": [...]}` listing every problem |
| Loaded libraries | `/api/loaded-libraries/` | `DELETE` unloads; refused with the users listed while an audit or another library uses it |
| Frameworks | `/api/frameworks/` | `GET /<id>/tree/` returns the requirement tree in file order |
| Requirement nodes, reference controls, threats, risk matrices | `/api/requirement-nodes/`, `/api/reference-controls/`, `/api/threats/`, `/api/risk-matrices/` | Library objects are read-only. Local reference controls and threats live in a domain |
| Audits | `/api/compliance-assessments/` | Creating one generates a requirement assessment per requirement (implementation groups and a baseline audit are honoured). `GET /<id>/tree/`, `GET /<id>/metrics/`, `POST /<id>/lock/`, `/unlock/`, `GET /<id>/export/csv/` |
| Requirement assessments | `/api/requirement-assessments/` | Created only by their audit (`POST` to the list is 405). `POST /<id>/create-applied-control/` (gap → control), `POST /<id>/upload-evidence/` (multipart `name`, `attachment`) |
| Assignments | `/api/requirement-assignments/` | See 3a.2 |
| Applied controls | `/api/applied-controls/` | `GET todo/` (overdue and due in the next 30 days), `POST /<id>/duplicate/`. Detail carries `is_overdue` |
| Evidences | `/api/evidences/` | Metadata. Each file is a revision |
| Evidence revisions | `/api/evidence-revisions/` | `POST` multipart with `evidence` and `attachment`. `GET /<id>/attachment/` downloads the file |

Every write on a requirement assessment, and on anything under an audit, is refused with `403 {"detail": "Audit is locked."}` while its audit is locked.

### 3a.1 Files (FR-EVD-02…05)

- The type is read from the file's content, not its name or the `Content-Type` the client sent. HTML, SVG and XHTML are always refused, and so is a file whose first bytes look like HTML. The size limit is `ATTACHMENT_MAX_SIZE_MB`.
- Refusals are field errors: `400 {"attachment": ["This kind of file is not accepted (text/html)."]}`.
- Files are stored outside any served folder. The only way to read one is `GET /api/evidence-revisions/<id>/attachment/`, which needs view rights on the evidence and answers with `Content-Disposition: attachment` (PNG, JPEG, GIF and WebP can be shown in place with `?inline=1`), `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox`.

### 3a.2 Assignments (FR-ASG-01…10)

An assignment gives one or more users a set of requirement assessments from one audit.

| Action | Path | From → to | Who | Also refused when |
|---|---|---|---|---|
| start | `POST /<id>/start/` | draft → in_progress | holder | no assignees or no requirements (400) |
| submit | `POST /<id>/submit/` | in_progress, changes_requested → submitted | an assignee | a requirement still has no result: 400 listing their `ref_id`s |
| request changes | `POST /<id>/request-changes/` with `{"notes": "…"}` | submitted → changes_requested | holder | empty notes (400) |
| close | `POST /<id>/close/` | submitted → closed | holder | |
| reopen | `POST /<id>/reopen/` | closed → submitted | holder | a requirement is now in another open assignment (400) |
| reopen for editing | `POST /<id>/reopen-for-editing/` | in_progress, submitted, changes_requested, closed → draft | holder | as for reopen, from closed |

*Holder* means `transition_requirementassignment` on the audit's domain (administrators, domain managers and analysts).

- A transition that the current state does not allow returns `409 {"detail": "Invalid transition from <a> to <b>."}`.
- A requirement can be in only one open (not closed) assignment at a time: `400 {"requirement_assessments": ["Already in an open assignment: GOV-1."]}`.
- An assignment can be changed or deleted only in `draft` (otherwise 409).
- The list `GET /api/requirement-assignments/` covers every assignment the caller may view, across audits (the web app's *Compliance → Assignments*). It filters by `folder`, `compliance_assessment`, `status` and `assignees`. `search` matches the audit's name and `ref_id` and the assignees' email and names. `ordering` accepts `created_at`, `updated_at`, `status` and `compliance_assessment__name`. Like every list, it has a CSV export at `export/csv/`.
- `GET /<id>/events/` is the history; `GET mine/` lists the caller's assignments, those needing work first (changes requested, then in progress, submitted, closed). The detail response carries `actions`, the transitions the caller may run now.
- **Assignees** see an assignment once it is started. While it is `in_progress` or `changes_requested` they may change only `result`, `score`, `observation`, `status`, `evidences` and `applied_controls` on its requirements (other fields: 403), upload evidence to them, and add revisions to evidence linked to them. Outside those states they can read but not write.

## 3b. Resources (Phase 3: assets, risk, analytics)

| Resource | Path | Notes |
|---|---|---|
| Assets | `/api/assets/` | `type` `PR` (primary) or `SP` (supporting). Only supporting assets have `parent_assets`, and a cycle is refused. `security_objectives` = `{"objectives": {"confidentiality": {"value": 0-4, "is_enabled": true}, …}}`, set on primary assets only. A supporting asset's `effective_security_objectives` is the highest value over the primary assets it supports. `disaster_recovery_objectives` = `{"objectives": {"rpo"\|"rto"\|"mtd": {"value": seconds}}}` with RPO ≤ RTO ≤ MTD. `child_assets` is read-only |
| Objective scale | `GET /api/assets/security_objective_values/` | The five stored values 0–4, each labelled in the configured display scale (`security_objective_scale` in global settings: `0-3`, `1-4`, `0-4`, `1-5`, `FIPS-199`) |
| Vulnerabilities | `/api/vulnerabilities/` | `references`: up to 50 `{"ref_id", "reference_link", "is_cve", "is_kev"}`. A CVE id must look like `CVE-2026-12345` |
| Risk assessments | `/api/risk-assessments/` | `risk_matrix` is fixed at creation. `POST /<id>/lock/`, `/unlock/`. `GET /<id>/matrix/` returns the definition and, for every cell, its level and the ids of the scenarios rated there at their current and residual level (plus the unrated ones). `GET /<id>/export/csv/` exports one row per scenario |
| Risk scenarios | `/api/risk-scenarios/` | The domain comes from the assessment. Each of `inherent`, `current` and `residual` has `_proba` and `_impact`. Use `-1` for not rated, otherwise a value in the matrix's range. Levels are computed on save (`level = grid[probability][impact]`) and returned as ids (`*_level`) and as named items (`risk_levels.<stage>` with `levels_count`). `warnings` lists `residual_above_current`; it never blocks the save. `POST /<id>/create-applied-control/` links the new control as an additional control. Filter `high=true` gives the scenarios at or above their assessment's tolerance (LG-21). Release 3: `PUT /<id>/fair/` with `{"current": {…}, "residual": {…}?}` runs a FAIR analysis and returns the scenario with `fair` (`currency`, `iterations`, and per stage `inputs` and `results`: `mean`, `p10`…`p99`, `max`, `loss_year_probability`, `lef_mean`, `loss_per_event_mean`, `exceedance`). A stage takes `lef`, or `tef` and `vulnerability` (%), plus `primary_loss`, and optionally both `secondary_probability` (%) and `secondary_loss`; each is `{min, likely, max}`. Problems return `400 {"errors": [...]}`. `DELETE /<id>/fair/` removes it (`204`). Both need change rights and an unlocked assessment. `GET /api/risk-assessments/<id>/fair-summary/` sums the expected annual loss now and after treatment |
| Dashboard | `GET /api/analytics/overview/?folder=<domain>` | Everything the caller may view, optionally inside one domain and its subdomains (a domain the caller cannot view is `400`). It has these blocks: audits, requirement results, controls (by status, overdue, due in 30 days), risks (per matrix: level counts and cells; high risks; by treatment), evidence (expired, expiring in 30 days), and the caller's open assignments. Each count has a filtered list: `/api/applied-controls/?overdue=true` or `?upcoming=true`, `/api/risk-scenarios/?high=true`, `/api/evidences/?expired=true` or `?expiring=true` |
| Demo data | `GET`/`POST /api/settings/demo-data/` | Administrators only. `GET` returns `{"enabled", "loaded"}`. `POST` replaces earlier demo data (it lives in the *Demo –* domains) and returns the counts (`201`). It is `403` unless `DEMO_DATA_ENABLED`; command-line equivalent: `manage.py seed_demo --reset` |
| Test clock | `GET`/`POST /api/settings/clock/` | Test stacks only (`E2E_CLOCK_ENABLED`, ADR-0006). Otherwise `404`. Administrators set `{"offset_days": -3650…3650}` |

Writes on a scenario are refused with `403 {"detail": "Risk assessment is locked."}` while its assessment is locked.

## 3c. Resources (release 2)

| Resource | Path | Notes |
|---|---|---|
| Form schemas | `GET /api/form-schemas/`, `GET`/`PUT /api/form-schemas/<module>/` | One definition per module: built-in fields (label, help, required, hidden, order) and custom fields (text, number, select, multi-select, date, textarea, toggle, url, email, file). `PUT` is for administrators. Custom values are sent and returned in each record's `custom_fields` and checked on every save. A field is archived, never deleted |
| Preferences | `PATCH /api/iam/current-user/` | `{"preferences": {…}}` with any of `theme`, and (release 2) `field_help` and `tour_completed`, both booleans. Keys not sent are kept; an unknown key or value is `400` |
| Patches | `/api/patches/` | `PAT-n`. `severity` uses the vulnerability scale. `status` is pending, approved, scheduled, deployed, failed or not_applicable. Links to assets and vulnerabilities |
| Threat intelligence | `/api/threat-intel/` | `TI-n`. An indicator `kind` (IP or range, domain, URL, file hash, email, CVE, threat actor, campaign, other) with its value, confidence (low, medium, high) and status (under review, active, expired, false positive) |
| Vulnerabilities | `/api/vulnerabilities/` | Adds `cvss_score` (0.0–10.0) and `detected_at` |
| Connections | `/api/integrations/connections/` | Administrators only. `secrets` is write-only: a value sets it, `null` or `""` clears it, and leaving it out keeps it. `secrets_set` shows the stored ones masked. `base_url` takes `http` or `https` without credentials. `POST /<id>/test/` runs a dry run from the server (optional `{"config": {…}}` overrides, which are not saved) and returns status, latency, headers, body and `diagnostics` (`code`, `level`, `message`). `POST /<id>/import/` imports at most 1000 mapped records into `target_folder` through the target module's own API; `409` if the connection is disabled or unmapped, or the source answered badly. Calls to private, loopback, link-local or metadata addresses are refused unless `INTEGRATIONS_ALLOW_PRIVATE_NETWORKS` (metadata addresses are always refused) |
| Import targets | `GET /api/integrations/targets/` | For each module a connection can import into, its fields with type, whether each is required, and its choices |
| Vendors | `/api/vendors/` | `VEN-n`. Read-only: `last_review_date`, `next_review_due` (the last approved review plus 365 or 182 days), `review_overdue`, `open_findings`, `high_risk` (tier critical or high, or `risk_score` ≥ 70). Filters `overdue=true` and `high_risk=true` |
| Vendor reviews | `/api/vendor-reviews/` | `VR-n`. `status` moves along not_started → questionnaire_sent → under_review → remediation_required → approved / rejected; `next_statuses` lists the allowed moves, and any other move is `400`. Approval needs `evidence_refs` (`[{"kind": "soc2"\|"iso27001"\|"pentest"\|"nda"\|"dpa"\|"questionnaire"\|"other", "reference"}]`) or linked `evidences`. `completed_date` is set on approval or rejection |
| Vendor findings | `/api/vendor-findings/` | `VF-n`. Severity, owner, due date, status (open, in progress, resolved, accepted) and `risk_scenarios`. The review, if given, must belong to the same vendor |
| Third-party overview | `GET /api/third-party/overview/?folder=<domain>` | `kpis` (total vendors, overdue reviews, high-risk vendors, open findings), `tiers`, `findings_by_severity`, and `alerts` (review overdue, contract expired, finding overdue, renewal within 60 days, review due within 30 days) |
| Executive overview | `GET /api/analytics/executive/?folder=<domain>&days=30\|90\|180\|365` | `risk_trend` (`points` per day: `scenarios`, `rated`, `high`; past days from the daily snapshot, today live), `vulnerability_aging` (open vulnerabilities in age bands 0–30, 31–60, 61–90 and over 90 days, by severity), `patch_compliance` (`total`, `deployed`, `overdue`, `pending`, `compliance` %) and `vendor_tiers`. A block is `null` when the caller may not view that register anywhere. `days` defaults to 90; other values are `400` |


## 3d. Resources (R2-1: notifications, email, webhooks)

| Resource | Path | Notes |
|---|---|---|
| Notifications | `/api/notifications/` | Yours only (owner-only like tokens; nobody else, administrators included, sees them). Newest first; `?unread=true`. Each has `kind`, `title`, `body`, `link` (a path in the web app), `read_at`. `POST /<id>/read/`, `POST /read-all/` → `{"updated": n}`. `GET /status/` → `{"unread", "email_configured", "email_enabled", "choices"}`; `choices` lists every event kind as `{kind, label, in_app, email}` (R3-0) |
| Webhooks | `/api/webhooks/` | Administrators only. `events` (at least one) from `GET /events/`: `assignment.started`, `assignment.submitted`, `assignment.changes_requested`, `assignment.closed`, `evidence.expired`, `controls.overdue`. `secret` is write-only; left out on create, one is generated and returned once in the `201` response; `secret_set` shows it masked. `GET /<id>/deliveries/` lists the last 50. `POST /<id>/ping/` sends a `webhook.ping` now and returns the delivery |

**When notifications are sent.** Assignment start, request changes and close → the assignees;
submit → whoever started it and the audit's reviewers. The person who acted is never told about
their own action. Daily at 02:00 UTC, evidence past its expiry date is stored as `expired` and its
owners are told; at 06:00 UTC each owner of overdue applied controls gets one digest, and the
`controls.overdue` webhook event lists them all. A user can turn email copies off
(`PATCH /api/iam/current-user/` with `{"preferences": {"email_notifications": false}}`), and
since R3-0 choose per event kind and channel:
`{"preferences": {"notification_choices": {"evidence.expired": {"email": false}}}}`. Either
channel may be left out; what is sent is merged into the saved choices; an unknown kind or channel,
or a value that is not `true`/`false`, is a `400`. Unset means on. A failed email or webhook never
fails the request that caused it.

**A webhook delivery** is a `POST` with a JSON body
`{"event", "title", "link", …event fields}` and the headers `X-Trioptix-Event`,
`X-Trioptix-Delivery` (the delivery id) and `X-Trioptix-Signature: sha256=<hex>`, the HMAC-SHA256
of the raw body with the webhook's secret. Verify it before trusting the body. Any 2xx is a
success; anything else, or no answer within `INTEGRATIONS_TIMEOUT_SECONDS`, is retried up to
`WEBHOOK_ATTEMPTS` in all (default 4), waiting `WEBHOOK_RETRY_SECONDS` (30) and doubling each
time. Redirects are not followed, and the address guard of the integration hub applies.

## 3e. Resources (R2-2: password reset, invitations, teams)

| Resource | Path | Notes |
|---|---|---|
| Password reset | `/api/iam/password-reset/` | Public. `GET` → `{"available"}` (true only when outgoing email is set up). `POST {"email"}` → `202` whatever the address, and emails a link to an active account. More than `PASSWORD_RESET_MAX_REQUESTS` (5) per client and address per hour → `429` |
| Reset confirm | `/api/iam/password-reset/confirm/` | Public. `POST {"uid", "token", "new_password"}` → `204`. The link is Django's signed token: valid for `PASSWORD_RESET_TIMEOUT` (one hour) and void once the password changes, so it works once. Every session and personal access token of the account is revoked. Invalid or used → `400 {"token": [...]}` |
| Invitations | `/api/iam/invitations/` | `POST {"email", "user_group"}` → `201 {"invitation", "accept_url", "emailed"}`; `accept_url` is shown once (only a SHA-256 of its token is stored). The invitation lives in the group's folder: administrators invite into any group, domain managers into their own domain's groups. An email with an account, or with a pending invitation to the same group → `400`. `state` is `pending`, `accepted` or `expired` (after `INVITATION_DAYS`, 7). `POST /<id>/resend/` gives a new link and a new expiry; the old link stops working. `DELETE` revokes. No edits |
| Accept | `/api/iam/invitation/preview/`, `/api/iam/invitation/accept/` | Public; the token is always in the body, never the URL, so request logs never hold it. `preview {"token"}` → `{"email", "group", "expires_at"}` or `404`. `accept {"token", "password", "first_name"?, "last_name"?}` creates the account, adds it to the group and returns `201 {"token", "expiry"}` (signed in) |
| Teams | `/api/teams/` | `name` (unique per folder, case ignored), `description`, `folder`, `members[]`. Administrators and domain managers manage them; analysts, approvers and readers see them |

**What a team does.** `RequirementAssignment.teams[]` and `AppliedControl.owner_teams[]`. An
assignment needs at least one of `assignees[]` or `teams[]`. Every member of an assigned team is an
assignee: they see and edit what the assignment covers (in the same states as a direct assignee),
may submit it, find it in `GET /requirement-assignments/mine/`, and are notified. Leaving the team
ends that access. Members of a team that owns an overdue control get the daily digest (once, even
when they also own it directly). Membership grants nothing else.

## 3f. Resources (R2-3: risk governance, incidents, findings)

| Resource | Path | Notes |
|---|---|---|
| Risk acceptances | `/api/risk-acceptances/` | `name` (unique per domain), `description`, `folder`, `risk_scenarios[]` (at least one, same domain), `approver` (someone with `approve_riskacceptance` in the domain), `expiry_date`. `state`: `created` → `submitted` → `accepted` / `rejected`; `accepted` → `revoked`. `effective_state` is `expired` for an accepted one past its expiry (`?expired=true`). Only a draft can be edited (`409` otherwise). `POST /<id>/submit/` needs an approver, scenarios and a future expiry. `POST /<id>/accept/` and `/reject/` take `{"justification"}`; `/revoke/` takes nothing. Only the named approver decides (`403`). Accepting locks the risk assessments it covers. `permissions.actions` lists what the caller may do now |
| Security exceptions | `/api/security-exceptions/` | `ref_id` (`SE-…` when blank), `name`, `folder`, `owners[]`, `approver`, `severity`, `status`, `expiration_date`, and links to `requirement_assessments[]`, `applied_controls[]`, `assets[]`, `risk_scenarios[]`, `vulnerabilities[]`. `status` moves along `next_statuses` by `PATCH`. Approving is `POST /<id>/approve/` by the named approver, with a future `expiration_date`. Approved exceptions past their date become `expired` at 02:00 |
| Incidents | `/api/incidents/` | Feature flag `incidents`. `ref_id` (`INC-…`), `severity` 1 (critical) … 6 (unknown), `status` (`new`, `ongoing`, `resolved`, `closed`, `dismissed`), `detection`, `qualifications[]` (the risk-scenario vocabulary), `reported_at`, `owners[]`, `assets[]`, `threats[]`, `risk_scenarios[]`. `GET /<id>/timeline/` lists entries newest first. `POST` (change rights) takes `{"entry", "entry_type", "observation"?, "timestamp"?, "evidences[]"?}`. `entry_type` is `detection`, `mitigation` or `observation`. Status and severity changes are added by the system, and a timestamp may not be in the future |
| Findings assessments | `/api/findings-assessments/` | `category` (pentest, audit, internal audit, bug bounty, self-identified, other), `status`, `performed_by`, `report_date`, `owner[]`. `findings_count` and `open_findings` are read-only |
| Findings | `/api/findings/` | `findings_assessment` (fixed after create; the finding takes its domain), `ref_id` (`FND-…`), `severity`, `status`, `owner[]`, `applied_controls[]`, `vulnerabilities[]`, `eta`, `due_date`, read-only `overdue`. `?open=true` lists open findings |

Risk scenarios carry `acceptance`: `{"id", "name", "expiry_date", "expired"}` of their newest
accepted acceptance the caller can see, or `null`.

## 3g. Resources (R2-4: questions, reviews, exports, campaigns)

| Resource | Path | Notes |
|---|---|---|
| Questions | `/api/requirement-assessments/<id>/` | `questions` (read-only) lists the library's questions (`RequirementNode.questions`), then the audit's own (`local_questions`, editable with normal change rights, not by assignees). A question is `{"id", "text", "type": "single" \| "multiple" \| "text", "choices": [{"id", "label", "result"?, "score"?}]}`. `answers` is `{question id: choice id \| [choice ids] \| text}`. Assignees may set it. `computed` says whether the answers set the `result` and the `score`; a different value given by hand is then `400` |
| Reviews | `/api/compliance-assessment-reviews/` | Read-only list (`?compliance_assessment=`). Setting an audit to `in_review` gives each reviewer a review in `submitted`. `POST /<id>/validate/` and `/request-changes/` take `{"observation"}` (required to request changes). Only that reviewer may call them (`403`), once (`409`). Any edit to the audit or its requirements makes live reviews `deprecated`. With reviewers named, `status: done` is refused (`400`, not overridable by `force`) until each has validated |
| Audit export | `/api/compliance-assessments/<id>/export/xlsx/`, `/export/pdf/` | Same rows as `export/csv/`, plus the answers, and a summary taken from `metrics` (progress, compliance, score, results). XLSX has a Summary sheet and a Requirements sheet; PDF is landscape A4 |
| Campaigns | `/api/campaigns/` | `name` (unique per domain), `folder`, `framework` (fixed), `perimeters[]` (in the domain or its sub-domains), `status`, `eta`, `due_date`, write-only `selected_implementation_groups`. Creating one creates an audit per perimeter, named after the campaign (`400` if a perimeter already has an audit of that name). Adding a perimeter adds its audit; removing one detaches it. New dates are copied to every audit. `audits_count`, `progress` and `compliance_percentage` are worked out over all its audits together. `GET /api/compliance-assessments/?campaign=<id>` lists them |

**How the answers set the result.** It is computed only when some choice carries a result.
While a question with results is unanswered, the result is `not_assessed`. Once all are
answered, it is worked out from the results of every chosen choice:

- all `not_applicable` → `not_applicable`;
- only `compliant` and `not_applicable` → `compliant`;
- only `non_compliant` and `not_applicable` → `non_compliant`;
- anything else → `partially_compliant`.

**How the answers set the score.** Once every scored question is answered, the score is the sum
of the chosen choices' scores, kept within the audit's `min_score`…`max_score`.

## 3h. Resources (R2-5: library updates, mapping sets, inference)

| Resource | Path | Notes |
|---|---|---|
| Library update | `/api/stored-libraries/<id>/update-preview/` (GET), `/update/` (POST) | `<id>` is the newer stored version of a loaded library (`400` if it is not newer, or nothing of that URN is loaded). Needs `change_loadedlibrary`. The preview lists requirements `added`, `changed` and `removed` (`urn`, `ref_id`, `name`), counts for reference controls, threats and risk matrices, and per audit on the framework how many requirements are `added`, `archived` and `kept`. `blockers` stops the update (`400` on POST): a different framework URN, a risk matrix in use that would change, a URN of another library, a missing dependency. POST answers with the same body as the preview. Loading (`import/`) a newer version of a loaded library is refused: update instead |
| Requirement mapping sets | `/api/requirement-mapping-sets/` | Read-only; they come from libraries (`objects.requirement_mapping_sets`). `source_framework`, `target_framework`, `rules_count`, `mapping_rules` (`source_requirement_urn`, `target_requirement_urn`, `relationship`: `equal` \| `superset` \| `subset` \| `intersect` \| `not_related`, `rationale`, `strength_of_relationship` 0–10). On import every rule's requirements must exist in the two frameworks (this library's or a dependency's) |
| Inference sources | `/api/compliance-assessments/<id>/infer-sources/` | Audits the caller may view on the same framework, or on one linked by a mapping set (either direction), with the sets' names |
| Inference | `/api/compliance-assessments/<id>/infer/` (POST) | `{"source": <audit id>, "dry_run": bool}`. Needs change rights on the audit's requirements; a locked audit is `403`; a source the caller cannot view, the audit itself, or no mapping set is `400`. Answers `changes` (`requirement_assessment`, `ref_id`, `name`, `from`, `to`), `kept_manual` (requirements whose result was set by hand) and `applied` |
| Requirement assessment | `/api/requirement-assessments/<id>/` | New read-only fields: `archived` (its requirement was removed by a library update; it is out of scope and cannot be changed, `400`) and `inferred_from` / `inferred_from_str` (the source audit of an inferred result). Setting `result` or `answers` clears `inferred_from`. `?archived=` filters. The audit tree and the exports leave archived requirements out; the tree marks `inferred` |

**What an update keeps.** Objects are matched by URN. Changed ones are updated in place, so every
link to them holds. Removed ones still in use stay, unpublished (`is_published: false`): a reference
control used by an applied control, a threat used by a scenario, an incident or a threat indicator, a requirement with
assessments. Unused ones are deleted. Each audit gets an assessment, not assessed, for every new
requirement. The assessments of a removed requirement are archived with their results. A later
version that brings the requirement back restores them as they were.

**How inference combines results.** A rule read from the source framework to the target is used as
written; one read the other way swaps `subset` and `superset`. For each target requirement, only
source requirements in scope and assessed count. With full cover (`equal`, `superset`):

- all `not_applicable` → `not_applicable`;
- all the others `compliant` → `compliant`;
- all the others `non_compliant` → `non_compliant`;
- else `partially_compliant`.

With partial cover only (`subset`, `intersect`), some `compliant` or `partially_compliant` gives
`partially_compliant`, and anything else gives nothing. An audit of the same framework maps each
requirement to itself. A result is written only where the requirement is not assessed or was
inferred before. Requirements whose questions compute the result are left to their answers.

## 3i. Resources (R2-6: upload links, evidence zip, calendar)

| Resource | Path | Notes |
|---|---|---|
| Upload links | `/api/evidence-requests/` | `evidence` (required), `recipient_email`, `note`, `days` (write-only, 1–30, default 7), `max_uploads` (1–20, default 5). Read: `state` (`open` \| `used` \| `expired` \| `revoked`), `uploads_count`, `expires_at`, `requested_by`. Rights follow the evidence's domain (`add_evidencerequest`). POST answers `{"request": …, "upload_url": …, "emailed": bool}`; the URL is shown only then (the server keeps a digest of the token). `POST /<id>/revoke/` ends a link. No PATCH |
| Upload link: preview | `/api/evidence-request/preview/` (POST, no account) | `{"token": …}`. Answers `evidence` (its name), `note`, `requested_by`, `expires_at`, `uploads_left`, `max_size_mb`; `404` when the link is unknown, expired, revoked or used up |
| Upload link: upload | `/api/evidence-request/upload/` (POST multipart, no account) | `token`, `attachment`, `submitted_by` (name or email, required), `observation`. Adds a version to the link's evidence only, with the same file checks as any upload; `submitted_by` shows on the revision. Answers the preview body (`201`). The requester is notified (`evidence.request_uploaded`). Limited to `EVIDENCE_REQUEST_CALLS_PER_HOUR` (60) per address and link, then `429` |
| Evidence zip | `/api/evidences/export/zip/` | Takes the list filters. Holds the latest file of each evidence listed, at `<ref_id name>/v<n>-<file>`, and `manifest.csv` (ref_id, name, status, expiry_date, version, file, link, sha256, size). Over `EVIDENCE_ZIP_MAX_MB` (500) of files: `400`, narrow the filters |
| Calendar | `/api/calendar/?start=YYYY-MM-DD&end=YYYY-MM-DD` | At most 400 days. Events `{model, id, name, field, date, status, overdue}`, by date, from what the caller can view: applied controls (`eta`, `expiry_date`), audits, campaigns and risk assessments (`eta`, `due_date`), findings (`eta`, `due_date`), risk acceptances and evidences (`expiry_date`). Modules turned off are left out. `overdue`: an ETA or due date before today on an object not finished |

Policies (the web app's **Controls → Policies**) are applied controls with `category=policy`;
the Kanban changes `status` with a PATCH on `/api/applied-controls/<id>/`, the same call and rights
as the form.

## 3j. Resources (R2-7: audit report, X-ray)

| Resource | Path | Notes |
|---|---|---|
| Audit report | `/api/compliance-assessments/<id>/export/xlsx/`, `/export/pdf/` | Sheets (XLSX) or parts (PDF): **Summary** (from `metrics/`, the same figures as the audit page and the dashboard), **Sections** (per top-level section: requirements in scope by result, compliance), **Gaps** (requirements in scope answered non-compliant or partially compliant, each with its applied controls: status, owners and teams, ETA; "No control" when none), **Requirements** (as in R2-4). Sections and gaps count the requirements the caller may view; sheet cells are guarded against formulas |
| X-ray | `/api/xray/?folder=<uuid>` | Quality checks over what the caller may view, optionally under one folder (`400` if not viewable). A list of `{key, count, items}`; `items` holds the first 100 as `{model, id, ref_id, name, context}`, where `model` is the object's list (so `/api/<model>/<id>/` opens it) and `context` its audit or risk assessment. Checks: `requirements_without_evidence` (in scope, compliant or partially compliant, no evidence on the requirement nor on its applied controls), `controls_without_owner` (no owner and no owner team; deprecated left out), `controls_without_eta` (undefined, to do, in progress or on hold, no ETA), `scenarios_without_treatment` (treatment open, or mitigate with no applied control). Deprecated audits and risk assessments are left out; modules turned off are left out |

## 3k. Sign-in (R3-1: two-step sign-in, single sign-on, SCIM)

**Two-step sign-in.** When the account has a second step, or the administrator requires one,
`POST /api/iam/login/` answers `{"two_factor": "verify" | "enroll", "challenge": …, "methods": […]}`
instead of a token. The challenge lasts five minutes and allows five wrong codes.

| Resource | Path | Notes |
|---|---|---|
| Finish sign-in | `/api/iam/login/verify/` (POST, no account) | `challenge` and one of `code` (6 digits from the app), `recovery_code` (single use) or `credential` (a security key's answer). Answers the login token |
| Security key options at sign-in | `/api/iam/login/security-key/options/` (POST) | `{"challenge": …}` → `{"options": …}` for `navigator.credentials.get` |
| Set up at sign-in | `/api/iam/login/enroll/`, `/enroll/confirm/` (POST) | When two-step sign-in is required and the account has none. `enroll/` answers `{secret, otpauth_uri, qr_svg}` (the same secret until it is confirmed); `confirm/` takes `challenge` and `code` and answers the token plus `recovery_codes` |
| Your second steps | `/api/iam/two-factor/` (GET) | `totp`, `recovery_codes_left`, `required`, `security_keys` [{id, name, created_at, last_used_at}] |
| Authenticator app | `/api/iam/two-factor/totp/` | POST starts (a new secret), `confirm/` POST `{code}`; DELETE `{password}` removes it. TOTP: SHA-1, 6 digits, 30 seconds, one step either side, a code never accepted twice |
| Recovery codes | `/api/iam/two-factor/recovery-codes/` (POST `{password}`) | Ten new codes; the old ones stop working. The first second step added also answers ten codes. Stored as digests |
| Security keys | `/api/iam/two-factor/security-keys/` | `options/` POST → options for `navigator.credentials.create`; POST `{name, credential}` registers; `/<id>/` DELETE `{password}`. The relying party is the host of `APP_URL` |
| Reset a user | `/api/users/<id>/reset-two-factor/` (POST, administrators) | Removes the user's app, keys and codes |

With two-step sign-in required, the last method can't be removed (`400`), and an accepted
invitation answers `{"sign_in": true}` instead of a token: the person signs in and sets one up.

**Single sign-on.** One OpenID Connect provider and one SAML 2.0 identity provider, each
turned on by an administrator. Sign-ins through them don't ask for a second step: the identity
provider is in charge of that.

| Resource | Path | Notes |
|---|---|---|
| Providers | `/api/iam/sso/providers/` (GET, no account) | [{kind: `oidc` \| `saml`, label}] for the sign-in page |
| OpenID Connect | `/api/iam/sso/oidc/start/`, `/finish/` (POST, no account) | `start` `{next}` → `{url}` (authorization code with PKCE S256, state and nonce, ten minutes, single use). `finish` `{code, state}` → the token and `next`. The ID token is checked against the issuer's keys: issuer, audience, expiry, nonce; `email_verified: false` is refused. Redirect URI: `APP_URL/sso/oidc/callback` |
| SAML | `/api/iam/sso/saml/start/` (POST), `/acs/` (POST form), `/metadata/` (GET) | `start` → `{url}` (HTTP-Redirect AuthnRequest). The identity provider posts the response to `acs/`, which redirects to `/sso/complete?code=…` (a two-minute single-use code) or `/login?sso_error=…`. The one assertion must be signed with the configured certificate; issuer, audience (the entity ID), recipient, `InResponseTo`, time window and replay are checked. Email from the configured attribute, or the NameID. Entity ID: the metadata URL |
| Code exchange | `/api/iam/sso/exchange/` (POST `{code}`) | The token and `next` |
| Sign-in settings | `/api/iam/sign-in-settings/` (GET, PATCH; administrators) | `require_two_factor`, `password_sign_in` (`everyone` \| `administrators`), `oidc_*` (the client secret is write-only, shown masked as `oidc_secret_set`), `saml_*`, `sso_create_users`, `sso_default_group`, `scim_team_folder`; read-only `oidc_redirect_uri`, `saml_entity_id`, `saml_acs_url`. Turning a provider on needs its fields; administrators-only password sign-in needs a provider on |

With `password_sign_in` set to `administrators`, the password step answers `403` for anyone else.
New accounts from single sign-on (`sso_create_users`) have no password and join
`sso_default_group`.

**SCIM 2.0** (for an identity provider to create, update and deactivate accounts), at
`/api/scim/v2/` with `Authorization: Bearer scim_…`.

| Resource | Path | Notes |
|---|---|---|
| SCIM tokens | `/api/iam/scim-tokens/` (administrators) | GET lists, POST `{name}` answers the token once (`scim_…`; a digest is kept), `/<id>/` DELETE revokes |
| Users | `/api/scim/v2/Users` | List (`filter=userName eq "…"` or `externalId eq "…"`, `startIndex`, `count`), POST, GET, PUT, PATCH (`replace` of `active`, `name`, `externalId`…), DELETE (deactivates; nothing is deleted). New users have no password and join `sso_default_group` |
| Groups | `/api/scim/v2/Groups` | Teams in `scim_team_folder` (else the root domain): list (`filter=displayName eq "…"`), POST, GET, PUT, PATCH (`add`/`remove`/`replace` of `members`, `displayName`), DELETE |
| Discovery | `/api/scim/v2/ServiceProviderConfig`, `/ResourceTypes` | |

Bodies are `application/scim+json`; errors use the SCIM error body.

## 3l. Links for people without an account (R3-2: quick forms, third-party portal, auditor pre-read)

A link carries a random token; only its digest is stored. Links expire (1-90 days, 14 by
default) and can be withdrawn; an unknown, expired or withdrawn token answers `404`. The token is
sent in the request body, never in a query string. Calls through a link are limited per visitor
and link (`SHARED_LINK_CALLS_PER_HOUR`, 300 by default).

| Resource | Path | Notes |
|---|---|---|
| Questionnaires | `/api/questionnaires/` | CRUD; `name`, `folder`, `description` (for the team only), `intro`, `questions` (the R2-4 question shape, checked the same way). `ref_id` `QF-…` |
| Sent questionnaires | `/api/questionnaire-requests/` | List (`?questionnaire=`, `?vendor_review=`), GET. POST `{questionnaire, vendor_review?, recipient_name?, recipient_email?, note?, days?}` answers `{request, link, emailed}`; the link is shown once. The questions are copied, so later edits don't change a sent form. From a vendor review the vendor's contact email is used when none is given, and a review not started becomes *questionnaire sent* |
| Withdraw | `/api/questionnaire-requests/<id>/revoke/` (POST) | The answers are kept |
| Send back | `/api/questionnaire-requests/<id>/send-back/` (POST `{note}`) | Submitted answers open again for changes through the same link |
| Attached file | `/api/questionnaire-requests/<id>/files/<file_id>/` (GET) | Download |
| Open a form | `/api/questionnaire-link/` (POST `{token}`, no account) | Title, intro, note, questions, answers, files, `editable`, `return_note` |
| Save or submit | `/api/questionnaire-link/save/` (POST `{token, answers, submit, submitted_by}`) | A draft can be partial. Submitting needs a name and every choice question answered, computes the result and score, makes the answers read-only, moves a vendor review to *under review* and notifies the sender and the review's reviewers (`questionnaire.submitted`) |
| Files | `/api/questionnaire-link/upload/` (multipart `token`, `attachment`), `/remove-file/` (`{token, file}`) | At most 20 files; the upload checks of evidence files apply. Only while the form is editable |
| Audit shares | `/api/audit-shares/` (`?compliance_assessment=`) | GET; POST `{compliance_assessment, recipient_name?, recipient_email?, note?, include_evidence, days?}` answers `{share, link, emailed}`, the link shown once. `views`, `downloads`, `opened_at`, `state` |
| Withdraw, log | `/api/audit-shares/<id>/revoke/` (POST), `/accesses/` (GET) | Every view and download, newest first, with the visitor's address |
| Pre-read | `/api/audit-share/` (POST `{token}`, no account) | The audit's name, framework, perimeter and dates, the metrics and results per section the audit page shows, and the requirements in scope with result, observation, applied controls and evidence. Each call is logged; the first notifies the sharer (`audit_share.opened`) |
| Evidence file | `/api/audit-share/file/` (POST `{token, file}`) | Only with `include_evidence`, and only the latest file of an evidence on the audit's requirements; logged |

## 3m. Resilience and EBIOS RM (R3-3)

Both are in the Risk module (`risk` feature flag) and live in the perimeter's domain.

| Resource | Path | Notes |
|---|---|---|
| Business impact analyses | `/api/business-impact-analyses/` | CRUD; `name`, `perimeter`, `risk_matrix` (both fixed after create), `status`, `due_date`, `authors`, `reviewers`, `time_points` (seconds, 1-20, one minute to one year), `tolerance` (an index on the matrix's impact scale: impact at or above it is not tolerable). Read-only `impact_scale`, `assets_count`. `ref_id` `BIA-…` |
| XLSX report | `/api/business-impact-analyses/<id>/export/xlsx/` (GET) | Sheets: summary, impact over time, objectives and gaps |
| Assets in an analysis | `/api/asset-assessments/` (`?bia=`, `?asset=`) | `bia`, `asset` (a primary asset, once per analysis; both fixed), `impacts` (`{"<seconds>": index}`, never decreasing over time), `dependencies` (supporting assets), `observation`. Read-only `tolerable_downtime` (seconds; 0 = under the first point; null when not reached), `tolerance_state` (`reached`, `not_reached`, `not_rated`, `no_tolerance`), `objectives` [{objective, seconds, gap}] from the asset's RTO, RPO and MTD, and `gap` |
| EBIOS RM studies | `/api/ebios-studies/` | CRUD; `name`, `version`, `perimeter`, `risk_matrix` (both fixed), `status`, `due_date`, `authors`, `reviewers`, `assets`, `compliance_assessments` (the baseline), `baseline_notes`. Read-only `risk_assessment`, `counts`, `scales` {impact, probability}. `ref_id` `EBS-…` |
| Workshop 5 | `/api/ebios-studies/<id>/risk-assessment/` (POST) | Creates the risk assessment on the first run and one risk scenario per selected operational scenario, or updates those it made: `{risk_assessment, created, updated}`. Needs change on the study and add risk assessment, add and change risk scenario in its domain (`permissions.risk_assessment`) |
| Feared events | `/api/feared-events/` (`?study=`) | `study`, `name` (unique per study), `assets` (business values: primary assets), `qualifications`, `gravity` (an index on the impact scale, or -1) |
| Risk origins | `/api/ro-to/` | `name` (the target objective), `risk_origin`, `motivation`, `resources`, `activity` (1-4), `feared_events`; read-only `pertinence` |
| Stakeholders | `/api/stakeholders/` | `category`, `vendor`, `dependency`, `penetration`, `maturity`, `trust` (1-4), `applied_controls`; read-only `threat_level` |
| Strategic scenarios | `/api/strategic-scenarios/` | `ro_to`, `feared_events`, `stakeholders`; read-only `gravity` (the worst selected feared event's) |
| Operational scenarios | `/api/operational-scenarios/` | `strategic_scenario`, `assets` (supporting), `threats`, `applied_controls`, `likelihood` (an index on the probability scale, or -1); read-only `gravity`, `risk_level`, `risk_scenario` |

Every part has `ref_id`, `name`, `description`, `study` (fixed after create), `is_selected` and
`justification`. A part links only to parts of its own study (`400` otherwise).

## 3n. Tickets in Jira and ServiceNow (R3-4)

A ticket connection is a hub connection (§3h) with `kind` `jira` or `servicenow` (`import` is
the default and the only kind that imports). The kind is fixed after create. A ticket connection
has no `module`, and no `target_folder` to choose. It takes `ticket_config`:

- Jira: `project_key` (capitals), `issue_type` (default `Task`), `activate_control`.
- ServiceNow: `table` (default `incident`), `done_statuses` (state names; default Resolved,
  Closed, Canceled), `activate_control`.

Its `POST …/test/` is a check rather than a dry run. It reads the Jira project, or one row of the
table, and answers `{ok, message}`. `…/import/` answers `409`.

| Resource | Path | Notes |
|---|---|---|
| Tickets | `/api/tickets/` (`?target_id=`, `?target_type=`, `?connection=`, `?is_done=`) | GET, POST, DELETE. Read: `connection`, `target_type` (`applied_control`, `finding`, `incident`), `target_id`, `key`, `url`, `summary`, `status`, `is_done`, `last_synced_at`, `last_error`, `created_by`. Lives in the object's domain |
| Open a ticket | `/api/tickets/` (POST) | `{connection, target_type, target_id, summary?, description?}`. Needs view and change on the object and add ticket in its domain. The summary defaults to the object's name. The description defaults to the object's description, and a link back is always added. The system's refusal is `502 {detail}`, and nothing is created |
| Refresh | `/api/tickets/<id>/refresh/` (POST) | Reads the status now. A failure is kept in `last_error`, with the last known status |
| Connections to choose | `/api/tickets/connections/` (GET) | The enabled ticket connections `[{id, name, kind}]`; empty without add ticket |

The worker reads every open ticket's status every 15 minutes. When a ticket is done and its
connection has `activate_control`, a ticket opened from an applied control sets that control to
Active. Findings and incidents are never changed. Each call uses the hub's address guard, timeout,
response size limit and encrypted secrets.

## 3o. Custom metrics and feeds (R3-5)

| Resource | Path | Notes |
|---|---|---|
| Metrics | `/api/metrics/` (`?folder=`, `?source=`, `?on_dashboard=`) | CRUD; `name`, `description`, `folder`, `source` (one of the lists below), `aggregate` (`count`, `sum`, `avg`), `field` (a number field of the list, for sum and average), `filters` (the list's own query parameters: `{"status": "active"}` or `{"status": ["active", "deprecated"]}`, at most 10, `search` included), `target`, `direction` (`higher`, `lower`), `unit`, `on_dashboard`. Read-only `value`, `state` (`on_target`, `off_target`, `no_target`, `off` when the list's module is off), `history` ([{date, value}], the last 90 days, or null) and `ref_id` `MET-…` |
| Sources | `/api/metrics/sources/` | The lists, each with `fields` (numbers) and `filters` [{id, label, kind: choice, boolean, related or text, choices, model}] |
| Feeds | `/api/feeds/` | The datasets with their JSON and CSV addresses |
| One feed | `/api/feeds/<dataset>/`, `/api/feeds/<dataset>/csv/` | `audits`, `requirement-results`, `applied-controls`, `risk-scenarios`, `vendors`, `metric-history`. One flat row per object, scoped like its list: references become their label and lists are joined with `; `. Unpaginated and streamed |

Sources: `applied-controls`, `risk-scenarios`, `findings`, `incidents`, `vulnerabilities`, `assets`,
`evidences`, `compliance-assessments`, `requirement-assessments`, `vendors`.

A metric's value is its list's own viewset with those filters, limited to the metric's domain and
the domains under it, as far as the reader can see. On the root domain it is exactly the list's
`count` with the same query. The worker records a snapshot every day at 01:15, over the metric's
domain whoever reads it. So the history is shown only to readers who may view that list in the
metric's domain (`history` is null otherwise).

Feeds take a **personal access token** only (`Authorization: Token <token>`). A session token is
`401`, and so is no token. A dataset whose module is off is `403`. The metric history lists the
metrics whose history the token's user may see.

## 3p. Library builder (R3-6)

| Resource | Path | Notes |
|---|---|---|
| Drafts | `/api/library-drafts/` | Administrators only. Create with `name`, optional `provider`, optional `library` (a stored library to copy) and `as_new` (the copy becomes a library of its own: every URN it defines moves under `urn:custom:risk:…:<key>`). Read-only `errors` (the upload's checks on the draft as it would be published), `next_version`, `based_on`, `published` ([{id, version, created_at}]) |
| One draft | `/api/library-drafts/<id>/` | `PATCH` `name` and `content`: the library document, the same structure as a YAML file. Content is limited to the upload's size |
| Publish | `POST /api/library-drafts/<id>/publish/` | Needs `add_storedlibrary` on the root domain. Stores the draft as the next version of its URN, through the upload's path: `201` {stored_library, version, loaded}, or `400` {errors} |
| Export | `GET /api/library-drafts/<id>/export/yaml/` | The draft as a library file, as it would be published |

A published draft is the same library as its YAML uploaded: the same checks and the same storage.
When the library is loaded, the new version is applied with R2-5's update
(`POST /api/stored-libraries/<id>/update/`), which keeps audit results.

## 3q. AI assistant, MCP server and Kafka (R3-7)

| Resource | Path | Notes |
|---|---|---|
| Status | `GET /api/assistant/` | Anyone signed in: `available` (on and with a key), `model`, `notice` (what is sent to the provider), `can_configure` |
| Settings | `GET`, `PATCH /api/assistant/settings/` | Administrators: `enabled`, `model` (`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`), `effort` (`low`, `medium`, `high`), `api_key` (write-only; `""` removes it). Read-only `api_key_set`: the last 4 characters at most |
| Ask | `POST /api/assistant/chat/` | `{"messages": [{"role": "user"\|"assistant", "content": "…"}]}`: 1 to 20 turns that alternate, start and end with a question, 4000 characters each. Answers `{reply, stop_reason, sources: [{id, ref_id, name, link}], tools_used}`. `503` when off, `502` when the provider fails (the message says why). 30 questions a minute per person |

The assistant runs the Messages API with two read-only tools, `search_records` and `get_record`,
each one the list's own viewset as the person asking. It sees what they may see, with the modules
that are on, and there is no tool that writes. Nothing is kept: the browser sends the text of the
conversation with each question. The API key is sealed at rest like the integration secrets
(`INTEGRATIONS_KEY`).

**MCP server.** `tools/mcp-server` is a separate program: see its README. It calls this API with
a personal access token and adds nothing to it.

**Kafka.** With `KAFKA_BOOTSTRAP_SERVERS` set, every event that can go to a webhook is also
published to `KAFKA_TOPIC` (default `trioptix.events`) by the worker. The value is the webhook's
JSON body, byte for byte, and the key is the event kind. A broker failure is logged, and the event
is not retried. Settings: `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_MECHANISM`, `KAFKA_USERNAME`,
`KAFKA_PASSWORD`, `KAFKA_TIMEOUT_SECONDS`. `docker compose --profile kafka up -d` starts a local
broker for checks by hand.

## 3r. After release 3 (P1)

| Resource | Path | Notes |
|---|---|---|
| Risk assessment reviews | `/api/risk-assessment-reviews/` | P1-1: as audit reviews (3g). Read-only list (`?risk_assessment=`). Setting a risk assessment to `in_review` gives each reviewer a review in `submitted`. `POST /<id>/validate/` and `/request-changes/` take `{"observation"}` (required to request changes). Only that reviewer may call them (`403`), once (`409`). These make live reviews `deprecated`: an edit to the risk assessment beyond its status, and any change to its scenarios (create, edit, delete, the FAIR analysis, a control created from a scenario). With reviewers named, `status: done` is refused (`400`) until each has validated. Events: `risk_assessment.review_requested`, `risk_assessment.review_decided` |
| Enclaves | `/api/folders/` | P1-2 ([ADR-0009](decisions/0009-enclaves.md)): `POST` with `"content_type": "EN"` and a domain as `parent_folder`. `content_type` is `DO` (the default) or `EN`, set on create only (`400` on a change). An enclave holds records like a domain but no folders (`400` for a domain or an enclave under it, or an enclave under the root). Roles inherited from above reach an enclave only as a container: anyone sees it (`view_folder`); only the root manages its groups and role assignments; only roles on the enclave reach its records. `?content_type__in=DO,EN` lists both |
| Import kit questions | `/api/stored-libraries/upload/` | P1-3: a workbook may carry a **Questions** sheet: `requirement_ref_id`, `question_id`, `text`, `type` (`single`, `multiple`, `text`), `choice_id`, `choice_label`, `result`, `score`, one row per choice. Rows that share the requirement and question id make one question; its text and type come from its first row. A text question takes one row without choices. Checked by the same rules as YAML questions, each problem with its row. Templates carry the sheet, empty |

## 3s. Operations (P2)

| Resource | Path | Notes |
|---|---|---|
| Readiness | `/api/health/ready/` (public) | P2-3: `200 {"status": "ok", "checks": {…}}` or `503` with `"status": "unavailable"`. Checks: `database`, `migrations` (none unapplied), `evidence_storage` (writable), and `worker` (a heartbeat in the last 180 s; left out when jobs run in-process). `/api/health/` stays the liveness check |
| Metrics | `/api/health/metrics/` | P2-3: Prometheus text. Needs `Authorization: Bearer <METRICS_TOKEN>` (`401` otherwise). `404` while `METRICS_TOKEN` is unset. Gauges: `trioptix_build_info`, `trioptix_ready`, `trioptix_check{name}`, `trioptix_worker_heartbeat_age_seconds`, `trioptix_jobs_pending`, `trioptix_unapplied_migrations`, `trioptix_users_active`, `trioptix_webhook_deliveries{status}`, `trioptix_records{kind}`. No per-route request counts: they would be per gunicorn worker |
| Request id | every response | P2-3: `X-Request-ID`. A caller's own id is kept when it matches `[A-Za-z0-9._-]{1,64}`, otherwise a new one is made. Every log line of the request carries it |

## 4. List conventions (FR-PLT-06…08)

- **Paging:** `?limit=&offset=`. The default limit is 50 and the maximum is 500. Responses look like `{"count", "next", "previous", "results"}`.
- **Search:** `?search=` looks in the resource's text fields.
- **Sort:** `?ordering=name` or `?ordering=-name`.
- **Filter:** by field, for example `?folder=<id>`, `?lc_status=in_prod`, `?filtering_labels=<id>`.
- **Relations** read as `{"id", "str"}`. When writing, send just the id; `{"id": …}` is also accepted.
- **Choices:** a choice field lists its values at `GET /api/<resource>/<field>/`, for example `/api/perimeters/lc_status/` → `[{"value": "in_prod", "label": "In production"}, …]`. Clients should read choices from there rather than hard-code them.
- **Delete preview:** `GET /api/<resource>/<id>/cascade-info/` returns `{"str": "Acme", "objects": {"perimeters": 3, …}}`, which is everything a delete would also remove. It needs delete rights.

### 4.1 CSV export (FR-RPT-03)

`GET /api/<resource>/export/csv/` returns the same list as `GET /api/<resource>/`, with the same scope, search, filters and ordering, but without paging, as `text/csv` with `Content-Disposition: attachment`.

- The columns are the fields the list returns to you. A relation is written as its label, and a many-to-many field as labels joined with `; `.
- The file starts with a UTF-8 byte-order mark, so spreadsheet tools read accented text correctly.
- A cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading `'`, so a spreadsheet does not run it as a formula.

```
curl -H "Authorization: Token $PAT" \
  "https://localhost:8443/api/perimeters/export/csv/?folder=$ACME&ordering=name" -o perimeters.csv
```

## 5. Errors

Errors use DRF's standard shapes.

| Status | When | Body |
|---|---|---|
| `400` | The body fails validation | `{"<field>": ["message", …], "non_field_errors": ["…"]}` |
| `401` | No token, or the token is unknown or expired | `{"detail": "…"}` |
| `403` | Authenticated, but not allowed (see §2) | `{"detail": "…"}` |
| `404` | Doesn't exist, or outside your scope | `{"detail": "…"}` |
| `405` | The method isn't supported on this path | `{"detail": "…"}` |
| `409` | The action is not valid in the current state, for example locking an audit that is already locked | `{"detail": "…"}` |
| `429` | Login throttled | `{"detail": "Too many failed attempts. Try again later."}` |
| `500` | Server fault. The response has no details; the request is logged with a request id | `{"detail": "…"}` |

- Field messages are written for people and may be shown to them as they are.
- A `401` means the token has expired or been revoked. Log in again; don't retry with the same token.
- Writing to a locked audit, or to any of its requirement assessments, returns `403` with `{"detail": "Audit is locked."}` for everyone, administrators included (OQ-04). Only `POST /api/compliance-assessments/{id}/unlock/` is accepted.

## 6. The web app's proxy

**Visitor address (R3-0).** The API reads the caller's address from the last hop of
`X-Forwarded-For`, else the connection. Caddy writes that header for `/api/` (it ignores one sent
by the browser), and the web app's server sets it to the visitor's address on every call it makes,
so per-address throttles (sign-in, password reset, invitations, upload links) count each visitor.
The API port must not be published past Caddy and the web app.

The browser never holds an API token. The SvelteKit server keeps the session token in an `HttpOnly` cookie and forwards requests from `/fe-api/<path>` to `/api/<path>`. It accepts a method other than `GET`, `HEAD` and `OPTIONS` only when the request's `Origin` is the app's own origin (LG-22). Scripts should call `/api/` with a token, not `/fe-api/`.
