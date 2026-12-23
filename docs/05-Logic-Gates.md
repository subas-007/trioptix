# 05 — Logic Gates, Decision Tables & State Machines

Every business and security rule from the Spec, written as a boolean expression (AND `∧`, OR `∨`, NOT `¬`), with a truth table or decision table where the rule has more than two inputs. **Each LG becomes one parametrized unit test**: the rows of its table are the test cases. Gate diagrams show the evaluation order the code must follow (it matters for 404 vs 403).

---

## LG-01 Login acceptance (§8.1)

`LOGIN_OK = ¬THROTTLED ∧ USER_EXISTS ∧ IS_ACTIVE ∧ PASSWORD_MATCH`

| # | Throttled (≥5 fails/15 min IP+email) | User exists | Active | Password ok | Response |
|---|---|---|---|---|---|
| 1 | 1 | x | x | x | **429** (checked first; counter not reset) |
| 2 | 0 | 0 | x | x | 400 `Invalid credentials.` (+1 fail) |
| 3 | 0 | 1 | 0 | x | 400 `Invalid credentials.` (+1 fail) |
| 4 | 0 | 1 | 1 | 0 | 400 `Invalid credentials.` (+1 fail) |
| 5 | 0 | 1 | 1 | 1 | 200 `{token, expiry}`; counter reset |

Rows 2–4 MUST be byte-identical and take comparable time (run the hasher on a dummy hash when the user doesn't exist).

## LG-02 First-run gate (§8.2)

`FIRST_RUN_ALLOWED = (COUNT(User) = 0)` → otherwise **403 permanently**. Evaluated inside a transaction with a table lock so two concurrent first-run calls cannot both succeed.

`ENV_BOOTSTRAP = ADMIN_EMAIL ≠ ∅ ∧ ADMIN_PASSWORD ≠ ∅ ∧ COUNT(User) = 0` (at startup, once).

## LG-03 Authorization resolver (§6.3)

```
COVERS(a, F)   = F ∈ a.perimeter_folders  ∨  ( a.is_recursive ∧ ∃ P ∈ a.perimeter_folders : F ∈ descendants(P) )
GRANT(u,p,F)   = ∃ a ∈ effective_assignments(u) : p ∈ a.role.permissions ∧ COVERS(a, F)
REF_VIEW(p,F)  = p ∈ { view_<referential model> } ∧ F = root
ALLOWED(u,p,F) = u.is_active ∧ ( GRANT(u,p,F) ∨ REF_VIEW(p,F) )
effective_assignments(u) = ∅ if ¬u.is_active else  direct(u) ∪ via_groups(u)
```

```mermaid
flowchart LR
  ACT[u.is_active] --> AND1{{AND}}
  G[GRANT u,p,F] --> OR1{{OR}}
  RV[REF_VIEW p,F] --> OR1
  OR1 --> AND1 --> OUT[ALLOWED]
  subgraph GRANT
    HP[perm in role] --> AND2{{AND}}
    DIR[F in perimeter_folders] --> OR2{{OR}}
    REC[is_recursive] --> AND3{{AND}}
    DESC[F in descendants] --> AND3 --> OR2
    OR2 --> AND2
  end
```

| # | active | perm in role | F listed | recursive | F is descendant | F=root ∧ view_referential | ALLOWED |
|---|---|---|---|---|---|---|---|
| 1 | 0 | x | x | x | x | x | 0 |
| 2 | 1 | 1 | 1 | x | x | x | 1 |
| 3 | 1 | 1 | 0 | 1 | 1 | x | 1 |
| 4 | 1 | 1 | 0 | 0 | 1 | 0 | **0** (non-recursive does not cover children) |
| 5 | 1 | 0 | 1 | 1 | x | 0 | 0 |
| 6 | 1 | 0 | 0 | 0 | 0 | 1 | 1 (global catalog readable by all) |
| 7 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |

**Invariant (oracle test):** `is_access_allowed(u,p,F) ⇔ F.id ∈ allowed_folder_ids(u,p) ⇔ object visible in list endpoint` for all generated (u, model, p).

## LG-04 Auditee edit gate on RequirementAssessment (§7.6)

Inputs: `CHG` = ALLOWED(u, change_requirementassessment, ra.folder) through a normal role; `ASG` = ∃ assignment g : ra ∈ g.requirement_assessments ∧ u ∈ g.assignees ∧ g.status ∈ {in_progress, changes_requested}; `FIELDS_OK` = changed fields ⊆ {result, score, is_scored, observation, status, evidences, applied_controls, answers}; `LINKS_OK` = every linked control/evidence viewable; `LOCKED` = audit.is_locked; `ASSESSABLE` = ra.requirement.assessable.

`EDIT_OK = ASSESSABLE ∧ ¬LOCKED ∧ ( CHG ∨ ( ASG ∧ FIELDS_OK ) ) ∧ LINKS_OK`

| # | Assessable | Locked | CHG | ASG | Fields ok | Links ok | Result |
|---|---|---|---|---|---|---|---|
| 1 | 0 | x | x | x | x | x | 400 non-assessable |
| 2 | 1 | 1 | x | x | x | x | 403 `Audit is locked.` (OQ-04 resolved: 403) |
| 3 | 1 | 0 | 1 | x | x | 1 | **200** (UI warns if under active assignment) |
| 4 | 1 | 0 | 0 | 1 | 1 | 1 | **200** |
| 5 | 1 | 0 | 0 | 1 | 0 | x | 403 (field not editable by assignee) |
| 6 | 1 | 0 | 0 | 0 | x | x | 403 (or 404 if not viewable at all) |
| 7 | 1 | 0 | 1 or ASG | — | — | 0 | 400 `Object not found or not accessible.` on the link field |

Assignment status rows for ASG (assignee, same RA): `draft`→0, `in_progress`→1, `submitted`→0, `changes_requested`→1, `closed`→0.

Evaluation order: visibility (404) → assessable (400) → lock (403) → permission (403) → field validation (400).

## LG-05 Endpoint decision order (§6.3)

```mermaid
flowchart TD
  A[Request] --> B{Authenticated & active?}
  B -- no --> R401[401]
  B -- yes --> C{Feature flag enabled?}
  C -- no --> R403f[403 feature disabled]
  C -- yes --> D{Detail route?}
  D -- yes --> E{id ∈ viewable_ids?}
  E -- no --> R404[404 Not found]
  E -- yes --> F{Verb permission on IAM folder?}
  F -- no --> R403[403]
  F -- yes --> G{DELETE ∧ builtin?}
  G -- yes --> R403b[403]
  G -- no --> H{Referential from library ∧ write?}
  H -- yes --> R403l[403 read-only]
  H -- no --> V[Serializer validation LG-06 / domain rules] --> OK[2xx / 400 / 409]
  D -- no list/create --> L{POST?}
  L -- no --> Q[queryset = viewable_ids filter → 200]
  L -- yes --> V
```

## LG-06 Write-payload gates (§6.3, §7.11)

| Gate | Expression | Failure |
|---|---|---|
| Create-in-folder | `ALLOWED(u, add_<model>, target_folder)` where target = payload.folder ∨ parent.folder | 403 `You do not have permission to create this object in this folder.` |
| Link field | `∀ id ∈ FK/M2M payload : id ∈ viewable_ids(u, field.model)` (root referential always viewable) | 400 field: `Object not found or not accessible.` |
| Cross-folder link | `VIEW(X) ∧ VIEW(Y) ∧ CHANGE(object being modified)` | 400 / 403 |
| Folder move | `ALLOWED(u, change, old) ∧ ALLOWED(u, add, new)` | 403 |
| Audit folder | `audit.folder = audit.perimeter.folder` (server sets it; client value ignored) | — |
| Perimeter folder | `perimeter.folder.content_type = DO` | 400 |

Order: when the payload names the folder, create-in-folder runs before the link gates, and a folder out of scope, unknown or malformed gets the same 403 as one without `add_<model>`, so the answer never confirms that a folder exists (UAT-RBAC-05). When the folder comes from a parent object (an audit's perimeter, a scenario's assessment), that parent goes through the link gate first: 400.

## LG-07 Library acceptance & import (§6.4)

`UPLOAD_OK = SIZE ≤ 10MB ∧ PARSE_OK(safe_load) ∧ SCHEMA_OK ∧ ¬UNKNOWN_TOP_KEYS ∧ URNS_LOWERCASE ∧ MATRIX_GRID_OK ∧ ¬EXISTS(urn,version) ∧ ¬(∃ stored v' > version for urn)`

`IMPORT_OK = UPLOAD_OK ∧ ∀ dep ∈ dependencies : dep loaded-or-loadable` (all inside one transaction; any failure → rollback)

`UNLOAD_OK = ¬∃ ComplianceAssessment using its Framework ∧ ¬∃ RiskAssessment using its RiskMatrix ∧ ¬∃ other LoadedLibrary depending on it` → else 400 listing blockers.

`MATRIX_GRID_OK = len(grid) = len(probability) ∧ ∀ row: len(row) = len(impact) ∧ ∀ v ∈ grid : v ∈ ids(risk)`

| Case | Expected |
|---|---|
| Valid demo library, first time | 201 stored; import → objects created |
| Same urn + same version | 400 duplicate |
| Same urn, lower version | 400 lower version |
| Unknown top-level key `foo:` | 400 schema |
| `!!python/object` tag | 400 parse (safe_load refuses) |
| Dependency urn not present | 400 lists missing urn; nothing created |
| Grid 5×4 for 5×5 scales | 400 matrix grid |
| Unload while an audit uses framework | 400 lists the audit |

## LG-08 Implementation-group selection (§7.5)

`SELECTED(ra) = node.implementation_groups = ∅ ∨ audit.selected_implementation_groups = null ∨ ( node.implementation_groups ∩ audit.selected_implementation_groups ≠ ∅ )`

| Node IGs | Audit selection | Selected |
|---|---|---|
| ∅ | any | 1 |
| [core] | null | 1 |
| [core] | [core] | 1 |
| [advanced] | [core] | 0 |
| [core, advanced] | [advanced] | 1 |
| [advanced] | [] (empty list) | 0 |

Changing selection only updates `selected`; results/scores/links are kept (re-selecting restores them).

## LG-09 Compliance metrics (§7.1–7.4)

```
A           = { ra : ra.requirement.assessable ∧ ra.selected }
progress    = |A| = 0 ? 0 : round(100 × |{ra ∈ A : result ≠ not_assessed}| / |A|)
compliance% = (|A| − NA) = 0 ? null : round(100 × compliant / (|A| − NA))      (partial counts 0)
score       = S = { ra ∈ A : is_scored ∧ result ≠ not_applicable };  S = ∅ ? null : round1( Σ score·weight / Σ weight )
```
Rounding: Python `round()` is banker's rounding — specify **half-up** (`Decimal.quantize(ROUND_HALF_UP)`) and use the same in the frontend preview (ADR-0007).

Worked example (fixture `metrics_case_1`): |A|=10; results: 4 compliant, 2 partial, 1 non, 1 NA, 2 not_assessed → progress = 80; compliance% = round(100×4/9) = 44; scored items (0..100, weight 1): 80, 60, 40 → score = 60.0.

## LG-10 Audit `done` rule (§7.7)

`DONE_OK = progress = 100 ∨ ( force = true ∧ ALLOWED(u, change_complianceassessment, folder) )` → else 400 with progress value. R2 adds `∧ all reviewers validated`.

## LG-11 Lock gate (§6.5, §7.6)

`RA_WRITE_BLOCKED = audit.is_locked`  (for everyone, including admins).
`UNLOCK_OK = ALLOWED(u, change_complianceassessment, folder)`.
While locked, the audit itself accepts only `unlock` (and reads).

## LG-12 Requirement-assessment field validation (§6.5)

| Rule | Expression | Error |
|---|---|---|
| NA justification | `result = not_applicable ⇒ trim(observation) ≠ ""` | 400 `observation: A justification is required for Not applicable.` |
| Score range | `is_scored ⇒ min_score ≤ score ≤ max_score` | 400 `score` |
| Non-assessable | `¬node.assessable ⇒ reject any update` | 400 |
| Unique | `(compliance_assessment, requirement)` unique | DB constraint |

## LG-13 Assignment state machine (§7.6)

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> in_progress: start [≥1 assignee ∧ ≥1 RA] (holder)
  in_progress --> submitted: submit [all RA assessed] (assignee)
  changes_requested --> submitted: submit [all RA assessed] (assignee)
  submitted --> changes_requested: request_changes [notes ≠ ""] (holder)
  submitted --> closed: close (holder)
  closed --> submitted: reopen (holder)
  in_progress --> draft: reopen_for_editing (holder)
  submitted --> draft: reopen_for_editing (holder)
  changes_requested --> draft: reopen_for_editing (holder)
  closed --> draft: reopen_for_editing (holder)
```

**Transition matrix** (rows = from, columns = action; cell = target, or **409**):

| From \ Action | start | submit | request_changes | close | reopen | reopen_for_editing |
|---|---|---|---|---|---|---|
| draft | in_progress | 409 | 409 | 409 | 409 | 409 |
| in_progress | 409 | submitted | 409 | 409 | 409 | draft |
| submitted | 409 | 409 | changes_requested | closed | 409 | draft |
| changes_requested | 409 | submitted | 409 | 409 | 409 | draft |
| closed | 409 | 409 | 409 | 409 | submitted | draft |

That is 30 cells: 10 valid, 20 → 409 `Invalid transition from <a> to <b>.` (tested exhaustively).

**Guard evaluation order:** permission (403 / 404) → state validity (409) → preconditions (400) → apply + write event (one transaction).

| Action | Actor gate | Precondition | Error |
|---|---|---|---|
| start | ALLOWED(transition_requirementassignment, folder) | ≥1 assignee ∧ ≥1 RA | 400 |
| submit | u ∈ assignees | ∀ ra: result ≠ not_assessed | 400 `{detail, missing:[ref_ids]}` |
| request_changes | holder | notes non-empty, ≤2000 | 400 `notes` |
| close / reopen / reopen_for_editing | holder | — | — |

**Edit gate:** `EDIT_ASSIGNMENT_OK = status = draft` (assignees, RA set; PATCH/DELETE) → else 409.
**Overlap gate:** `CREATE_OK = ∀ ra ∈ new.RAs : ¬∃ g ≠ new : g.status ≠ closed ∧ ra ∈ g.RAs` → else 400 listing ref_ids.
**Composition:** `∀ ra ∈ RAs : ra.compliance_assessment = assignment.compliance_assessment ∧ ra.requirement.assessable`.

## LG-14 Applied-control quadrant (§7.9)

`e = {XS:1,S:2,M:3,L:4,XL:5}[effort]`, `i = control_impact`

```
quadrant = null           if i = null ∨ effort = null
         = quick_win      if i ≥ 3 ∧ e ≤ 2
         = major_project  if i ≥ 3 ∧ e ≥ 3
         = questionable   if i < 3 ∧ e ≥ 4
         = fill_in        otherwise
```

| impact \ effort | XS(1) | S(2) | M(3) | L(4) | XL(5) |
|---|---|---|---|---|---|
| 1 | fill_in | fill_in | fill_in | questionable | questionable |
| 2 | fill_in | fill_in | fill_in | questionable | questionable |
| 3 | quick_win | quick_win | major_project | major_project | major_project |
| 4 | quick_win | quick_win | major_project | major_project | major_project |
| 5 | quick_win | quick_win | major_project | major_project | major_project |

(25 cells + 2 null cases = 27 test rows.)

## LG-15 Overdue & expiry (§6.6, §7.12)

`CONTROL_OVERDUE = eta ≠ null ∧ eta < today ∧ status ∉ {active, deprecated}`
`AUDIT_OVERDUE   = due_date ≠ null ∧ due_date < today ∧ status ∉ {done, deprecated}`
`EVIDENCE_EXPIRED (on read) = expiry_date ≠ null ∧ expiry_date < today` → displayed status `expired`
`UPCOMING = eta ∈ [today, today+30] ∧ status ∉ done set`
`today = core.clock.today()` in `TIME_ZONE`.

| eta | status | overdue |
|---|---|---|
| null | to_do | 0 |
| yesterday | to_do | 1 |
| yesterday | active | 0 |
| yesterday | deprecated | 0 |
| today | in_progress | 0 (strictly less than) |
| yesterday | degraded | 1 |

## LG-16 Evidence file acceptance (§6.6, §8.7)

`FILE_OK = size ≤ ATTACHMENT_MAX_SIZE_MB ∧ magic_mime ∈ ALLOW ∧ magic_mime ∉ {image/svg+xml, text/html} ∧ ¬(text/* content that sniffs as HTML)`
`REVISION_OK = (attachment ≠ ∅ ∨ link ≠ ∅) ∧ (link = ∅ ∨ scheme ∈ {http, https}) ∧ (attachment = ∅ ∨ FILE_OK)`

ALLOW = pdf, png, jpeg, gif, webp, text/plain, text/csv, docx, xlsx, pptx, odt, ods, zip, application/json, xml / yaml (as text).

| File | Client type | Magic | Size | Result |
|---|---|---|---|---|
| report.pdf | application/pdf | application/pdf | 2 MB | 201 |
| evil.pdf | application/pdf | text/html | 1 KB | **400** (polyglot) |
| logo.svg | image/svg+xml | image/svg+xml | 5 KB | 400 |
| big.zip | application/zip | application/zip | 26 MB | 400 size |
| data.csv | text/csv | text/plain/csv | 10 KB | 201 |
| script.exe | application/pdf | application/x-dosexec | 50 KB | 400 |
| — (link only `https://…`) | — | — | — | 201 |
| — (link `javascript:…`) | — | — | — | 400 |
| none, no link | — | — | — | 400 |

## LG-17 Attachment download (§6.6)

`DOWNLOAD_OK = revision.id ∈ viewable_ids(u, EvidenceRevision)` → else **404**.
`INLINE = inline=1 ∧ mime ∈ {png, jpeg, gif, webp}` → `Content-Disposition: inline`, else `attachment`.
Headers always: `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`, filename sanitized (`[^\w.\- ]` stripped, length ≤ 150).

## LG-18 Asset hierarchy validity (§6.7)

`PARENTS_OK = (type = PR ⇒ parents = ∅) ∧ self ∉ parents ∧ ¬CYCLE(self, parents)`
`CYCLE = self ∈ ancestors(p) for some p ∈ parents` (DFS over parent_assets)
`SEC_OBJ_EDITABLE = type = PR`; supporting value per objective = `max(value over primary ancestors)` (read-only).

## LG-19 DR objective ordering (§6.7)

`DRO_OK = (rpo, rto both set ⇒ rpo ≤ rto) ∧ (rto, mtd both set ⇒ rto ≤ mtd) ∧ (rpo, mtd both set ⇒ rpo ≤ mtd)`

| rpo | rto | mtd | OK |
|---|---|---|---|
| 3600 | 7200 | 86400 | 1 |
| 7200 | 3600 | — | 0 |
| — | 7200 | 3600 | 0 |
| 7200 | — | 3600 | 0 |
| — | — | — | 1 |

## LG-20 Risk level computation (§7.8)

`VALID(p,i) = −1 ≤ p ≤ |prob|−1 ∧ −1 ≤ i ≤ |impact|−1` → else 400.
`level(p,i) = (p < 0 ∨ i < 0) ? −1 : grid[p][i]` for inherent, current, residual; computed in `save()` **and** bulk paths.
`WARN_RESIDUAL = residual_level > current_level ∧ residual_level ≠ −1 ∧ current_level ≠ −1` → `warnings: ["residual_above_current"]` (non-blocking).

Full truth table for the demo 5×5 (probability rows, impact columns; L=0 M=1 H=2 C=3):

| p \ i | 0 Negligible | 1 Minor | 2 Moderate | 3 Major | 4 Severe |
|---|---|---|---|---|---|
| 0 Rare | L | L | L | L | M |
| 1 Unlikely | L | L | M | M | H |
| 2 Possible | L | M | M | H | H |
| 3 Likely | L | M | H | H | C |
| 4 Almost certain | M | H | H | C | C |

Plus edge rows: (−1, x) → −1; (x, −1) → −1; (5, 0) → 400; (0, 5) → 400; (−2, 0) → 400. Total 25 + 5 = 30 test rows; the same JSON fixture drives the Vitest preview test.

## LG-21 Analytics "high risk" (§12)

`HIGH(s) = s.current_level ≥ T(s)` where `T(s) = s.risk_assessment.risk_tolerance ≠ null ? risk_tolerance + 1 : index_of(name = "High" in s.matrix.risk)`. If the matrix has no level named "High" and no tolerance → excluded (record in OQ-09). Top 10 by level desc.

All analytics counts = aggregate over `viewable_ids(u, model)` ∩ (`?folder` ⇒ subtree of folder).

## LG-22 BFF Origin / redirect gates (§4.1)

`PROXY_OK = method ∈ {GET, HEAD, OPTIONS} ∨ Origin = APP_ORIGIN` → else 403.
`NEXT_SAFE = next starts with "/" ∧ ¬starts with "//" ∧ ¬contains "\\" ∧ no scheme` → else redirect to `/analytics`.

## LG-23 Navigation visibility (§11.1)

`SHOW(item) = ∃ folder : view_<item.model> ∈ user.permissions ∧ (item.also = ∅ ∨ ∃ folder : item.also ∈ user.permissions) ∧ FLAG(item.module) ≠ off` ; `AUDITEE_ONLY(u) = u's roles = {Auditee}` ⇒ show only "My assignments".

*Users* also needs `view_usergroup`: every role but Auditee holds `view_user` for the user directory behind owner pickers (ADR-0008), which is not user administration (UAT-UI-01). A module switched off in Feature flags hides its items (FR-PLT-04).
Same rule is used by the API (current-user returns `permissions: {codename: [folder_ids]}`), so UI ⇔ API.

## LG-24 ref_id generation (§5)

`ref_id = provided ∨ PREFIX + "-" + (max_n(model, folder) + 1)` computed under `SELECT … FOR UPDATE` on the folder row. Concurrency test: two threads create 50 each → 100 distinct ref_ids.

## LG-25 Uniqueness (§5)

| Model | Key | Comparison |
|---|---|---|
| Perimeter, Asset, AppliedControl, Evidence, Threat | (folder, lower(name)) | case-insensitive |
| ComplianceAssessment, RiskAssessment | (perimeter, name, version) | as stored |
| Folder (domain) | (parent_folder, name) | — |
| FilteringLabel | label | regex `^\w{1,36}$` |
| User | lower(email) | case-insensitive |
