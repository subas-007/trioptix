# Trioptix API: authentication, conventions and errors

The API serves everything the web app shows. Anything the UI can do can be scripted against it.

- **Base URL:** `https://<host>/api/`. Caddy is the only entry point. The examples use `https://localhost:8443/api/`, the default in `.env.example`.
- **Schema:** OpenAPI 3 at `GET /api/schema/`. It needs no authentication. Swagger UI at `/api/schema/swagger/` is served only when `DJANGO_DEBUG=True` (FR-PLT-05).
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
- After 5 failed attempts from one client address for one email within 15 minutes, the API returns `429 {"detail": "Too many failed attempts. Try again later."}` until the window passes. A successful login clears the count.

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
  "preferences": {"lang": "en", "theme": "system"},
  "first_login": false
}
```

`permissions` maps each permission codename to the folders where you hold it. It tells a client what to offer. The server checks every request again on its own.

`PATCH /api/iam/current-user/` with `{"preferences": {"lang": "fr", "theme": "dark"}}` updates your own preferences. The allowed values are `lang` ∈ {en, fr} and `theme` ∈ {light, dark, system}.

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
| Stored libraries | `/api/stored-libraries/` | Administrators. `POST upload/` (multipart `file`, YAML), `POST /<id>/import/` (dependencies load first), `GET /<id>/content/`. A refused file returns `400 {"errors": [...]}` listing every problem |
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
| Risk scenarios | `/api/risk-scenarios/` | The domain comes from the assessment. Each of `inherent`, `current` and `residual` has `_proba` and `_impact`. Use `-1` for not rated, otherwise a value in the matrix's range. Levels are computed on save (`level = grid[probability][impact]`) and returned as ids (`*_level`) and as named items (`risk_levels.<stage>` with `levels_count`). `warnings` lists `residual_above_current`; it never blocks the save. `POST /<id>/create-applied-control/` links the new control as an additional control. Filter `high=true` gives the scenarios at or above their assessment's tolerance (LG-21) |
| Dashboard | `GET /api/analytics/overview/?folder=<domain>` | Everything the caller may view, optionally inside one domain and its subdomains (a domain the caller cannot view is `400`). It has these blocks: audits, requirement results, controls (by status, overdue, due in 30 days), risks (per matrix: level counts and cells; high risks; by treatment), evidence (expired, expiring in 30 days), and the caller's open assignments. Each count has a filtered list: `/api/applied-controls/?overdue=true` or `?upcoming=true`, `/api/risk-scenarios/?high=true`, `/api/evidences/?expired=true` or `?expiring=true` |
| Demo data | `GET`/`POST /api/settings/demo-data/` | Administrators only. `GET` returns `{"enabled", "loaded"}`. `POST` replaces earlier demo data (it lives in the *Demo –* domains) and returns the counts (`201`). It is `403` unless `DEMO_DATA_ENABLED`; command-line equivalent: `manage.py seed_demo --reset` |
| Test clock | `GET`/`POST /api/settings/clock/` | Test stacks only (`E2E_CLOCK_ENABLED`, ADR-0006). Otherwise `404`. Administrators set `{"offset_days": -3650…3650}` |

Writes on a scenario are refused with `403 {"detail": "Risk assessment is locked."}` while its assessment is locked.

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

The browser never holds an API token. The SvelteKit server keeps the session token in an `HttpOnly` cookie and forwards requests from `/fe-api/<path>` to `/api/<path>`. It accepts a method other than `GET`, `HEAD` and `OPTIONS` only when the request's `Origin` is the app's own origin (LG-22). Scripts should call `/api/` with a token, not `/fe-api/`.
