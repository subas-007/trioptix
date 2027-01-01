# 10 — User Acceptance Test (UAT) Cases — R1

## How to run
- **Environment:** UAT host, `make up && make seed`, browser at `https://<host>:8443`. Reset between runs with `make seed`.
- **Accounts (seeded):** `admin@`, `manager@` (Domain manager, Corp IT), `analyst@` (Analyst, both domains), `auditee@` (Auditee, Corp IT), `reader@` (Reader, Cloud Platform only) — all `@demo.local`, password `DEMO_PASSWORD`. Fresh-install cases (marked **FRESH**) start from an empty database.
- **API checks** use the browser dev-tools console (`fetch('/fe-api/…')`) or `curl` with a PAT — the tester records the status code.
- **Priority:** C = Critical, H = High, M = Medium, L = Low. **Pass rule (SC-18):** all C/H pass; ≥95 % overall.
- **Record per case:** tester, date, build (`/api/build/`), Pass/Fail, defect id, evidence (screenshot / response).
- **Automated dry run:** `make uat` runs these cases with Playwright on a fresh, separate stack (`https://localhost:9443`), writes the log to [uat/uat-log.md](uat/uat-log.md) and removes the stack. It does not replace the persona testers: cases marked *manual* there need a person, and sign-off is theirs. Defects it found: [uat/defects.md](uat/defects.md).

---

## A. Authentication & access tokens (F-01, F-02)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-AUTH-01 | Successful login | Analyst | seeded | 1. Open `/` 2. Redirected to login 3. Enter analyst credentials | Lands on Analytics; name shown in user menu | C | FR-AUTH-01, 05 |
| UAT-AUTH-02 | Wrong password, generic message | Any | seeded | Login with valid email + wrong password | "Invalid credentials." No hint whether the email exists | C | FR-AUTH-02 |
| UAT-AUTH-03 | Unknown email, same message | Any | seeded | Login with `nobody@demo.local` | Identical message to AUTH-02 | C | FR-AUTH-02 |
| UAT-AUTH-04 | Rate limiting | Any | seeded | 6 wrong attempts for same email within 15 min | 6th attempt shows "too many attempts" (429); correct password also refused until window passes | H | FR-AUTH-03 |
| UAT-AUTH-05 | Token not exposed to JS | Analyst | logged in | Dev-tools → Application → Cookies; console `document.cookie` | Cookie `token` is HttpOnly, Secure, SameSite=Lax; `document.cookie` does not contain it | C | FR-AUTH-04 |
| UAT-AUTH-06 | Logout revokes | Analyst | logged in; copy the cookie value | Logout; replay an API call with old token via curl | Redirect to login; old token → 401 | C | FR-AUTH-06 |
| UAT-AUTH-07 | First-run creates admin | Admin | **FRESH** | Open app → `/first-run` → create admin with 12+ char password | Admin created, logged in, wizard starts | C | FR-AUTH-08 |
| UAT-AUTH-08 | First-run locked forever | Any | after AUTH-07 | Open `/first-run`; POST `/api/iam/first-run/` | Page unavailable; API 403 | C | FR-AUTH-08 |
| UAT-AUTH-09 | Password policy & change | Analyst | logged in | Change password to `short`; then to a valid 12+ char one; re-login | Short rejected with message; valid accepted; new password works | H | FR-AUTH-09, 10 |
| UAT-AUTH-10 | Create & use PAT | Analyst | logged in | User menu → PATs → create "ci", 30 days; copy secret; `curl -H "Authorization: Token <pat>" …/api/applied-controls/` | Secret shown once only; curl returns analyst-scoped list; `last_used_at` updates | H | FR-AUTH-11 |
| UAT-AUTH-11 | Revoke PAT & deactivate user | Admin | AUTH-10 done | Revoke PAT → curl again; then deactivate analyst → analyst tries to log in | 401 after revoke; deactivated user cannot log in, all tokens rejected | C | FR-AUTH-11, 12 |
| UAT-AUTH-12 | Safe `next` redirect | Any | logged out | Open `/login?next=https://evil.example` and log in | Lands on an internal page, never the external site | H | FR-AUTH-05 |

## B. Organization & IAM (F-03, F-04)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-ORG-01 | Create domain | Admin | logged in | Domains → New "Finance" | Created; 5 builtin groups "Finance - Domain manager / Analyst / Reader / Approver / Auditee" exist | C | FR-IAM-01, 06 |
| UAT-ORG-02 | Duplicate sibling name | Admin | ORG-01 | Create another "Finance" at same level | Field error on name | M | FR-IAM-01 |
| UAT-ORG-03 | Nested domain | Admin | ORG-01 | Create "Finance › Payroll" | Appears nested in folder tree & breadcrumbs | M | FR-IAM-01, 02 |
| UAT-ORG-04 | Create perimeter | Admin | ORG-01 | Perimeters → New "HQ" in Finance, status in_prod | Created with ref_id `PER-1` | H | FR-IAM-04 |
| UAT-ORG-05 | Delete domain needs typed name & shows impact | Admin | ORG-04 | Delete Finance; observe modal; type wrong name; type "Finance" | Modal lists cascade counts; button disabled until exact name; then all content removed | C | FR-IAM-03 |
| UAT-ORG-06 | Create user & grant Analyst | Admin | domain exists | Users → New `newanalyst@demo.local`; Finance - Analyst group → Members → add | User can log in; sees Finance only | C | FR-IAM-05, 07 |
| UAT-ORG-07 | Membership edited on group only | Admin | ORG-06 | Open user edit form | No group field on user form; groups editable on group page | L | FR-IAM-07 |
| UAT-ORG-08 | Custom role | Admin | logged in | Roles → New "Control owner" with view/change appliedcontrol; assign to a user on Corp IT | User can edit controls in Corp IT but not create audits | H | FR-IAM-08 |
| UAT-ORG-09 | Builtin objects protected | Admin | seeded | Try delete builtin role "Reader" and root folder | Delete not offered / API 403 | H | FR-IAM-13 |
| UAT-ORG-10 | Manager manages own domain groups only | Manager | seeded | Add analyst to "Demo – Corp IT - Reader"; then try same on Cloud Platform group | Corp IT works; Cloud Platform group not visible (404) | H | §6.2 |

## C. Scoped access (F-05)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-RBAC-01 | Domain isolation in UI & API | Reader | seeded | Browse Perimeters, Controls, Audits; call `/fe-api/perimeters/` | Only Cloud Platform objects; API count matches UI | C | FR-IAM-12 |
| UAT-RBAC-02 | Out-of-scope URL = 404 | Reader | id of a Corp IT control (from admin) | Open `/applied-controls/<id>` | "Not found" page (not "forbidden") | C | FR-IAM-12 |
| UAT-RBAC-03 | No edit buttons for reader | Reader | seeded | Open a Cloud Platform control | No Edit/Delete buttons | C | FR-UI-03 |
| UAT-RBAC-04 | Direct PATCH blocked | Reader | RBAC-03 | `fetch('/fe-api/applied-controls/<id>/',{method:'PATCH',…})` | 403 | C | FR-IAM-13, E2E-5 |
| UAT-RBAC-05 | Cannot create in other folder | Analyst on Finance only | ORG-06 | POST control with `folder` = Corp IT id | 403 "You do not have permission to create this object in this folder." | C | FR-IAM-14 |
| UAT-RBAC-06 | Cannot link unseen objects | Analyst on Finance only | ORG-06 + an audit in Finance | PATCH an RA in Finance linking a Corp IT control id | 400 "Object not found or not accessible." | C | FR-IAM-15 |
| UAT-RBAC-07 | Global catalog readable by all | Reader | demo library loaded | Open Frameworks, Reference controls | Visible and read-only | H | FR-IAM-11 |
| UAT-RBAC-08 | Cross-origin write rejected | Any | logged in | From another origin page, POST to `/fe-api/...` with the session | 403 (Origin mismatch) | C | FR-UI-05, NFR-SEC-01 |

## D. Shell & generic UI (F-06, F-07)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-UI-01 | Role-aware sidebar | Each demo user | seeded | Log in as each; note sidebar | Admin sees Settings; reader no Users/Groups; auditee only "My assignments" | H | FR-UI-01 |
| UAT-UI-02 | Domain switcher persists | Analyst | seeded | Select Corp IT in switcher; reload; open another list | Lists filtered to Corp IT after reload | M | FR-UI-02 |
| UAT-UI-03 | Theme toggle | Any | — | Toggle dark; reload | Dark persists; text readable | L | FR-UI-02 |
| UAT-UI-04 | Breadcrumbs | Analyst | audit exists | Open a requirement assessment | `Domain › Audit › Requirement`, each link works | L | FR-UI-02 |
| UAT-UI-05 | Error pages | Any | — | Open `/applied-controls/00000000-0000-0000-0000-000000000000` | Readable 404 page with way back | M | FR-UI-06 |
| UAT-UI-06 | List search, sort, filter, paginate | Analyst | 12 controls | Search "MFA"; sort by ETA; filter status=to_do; change page size | Server-side results correct; URL reflects filters | H | FR-UI-03, FR-PLT-06 |
| UAT-UI-07 | CSV export of filtered list | Analyst | UI-06 filters | Export CSV | File contains exactly the filtered rows | H | FR-RPT-03 |
| UAT-UI-08 | Empty / loading / error / validation states | Analyst | — | Filter to no results; throttle network; stop backend briefly; submit form with missing name | Empty state with primary action; skeleton; error with Retry; field error and input kept | H | NFR-UX-01, 03 |
| UAT-UI-09 | Translated choice labels | Analyst | — | Open status dropdowns; open the account menu | Labels come from server choices; no language choice (English only, owner's decision 2026-12-24) | L | FR-PLT-08, NFR-I18N-01 |

## E. Platform services (F-08)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-PLT-01 | Health & build | Ops | running | GET `/api/health/` (no login), `/api/build/` | `{"status":"ok"}`; version + commit | H | FR-PLT-01 |
| UAT-PLT-02 | Audit log records changes | Admin | — | Edit a control; Settings → Audit log; filter by actor/model | Entry with actor, model, changes, time | H | FR-PLT-02 |
| UAT-PLT-03 | Audit log admin-only | Manager | — | Open `/api/audit-log/` | 403/404; menu not shown | H | FR-PLT-02 |
| UAT-PLT-04 | Filtering labels | Analyst | — | Create label "pci"; try "bad label!"; attach to a control; filter list | Valid created; invalid rejected; filter works; analyst cannot rename it | M | FR-PLT-03 |
| UAT-PLT-05 | Feature flag hides module | Admin | — | Disable risk module flag | Risk menu hidden; risk API returns 403 | M | FR-PLT-04 |
| UAT-PLT-06 | Auto ref_ids | Analyst | — | Create two controls quickly in same domain | Sequential unique `AC-n` | M | FR-PLT-09 |

## F. Libraries & catalog (F-09, F-10)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-LIB-01 | Load demo library | Admin | **FRESH** + admin | Libraries → Load the bundled *Demo Security Baseline* (listed as Built-in; see OQ-23) | Loaded; object counts shown (Requirements 16 · Controls 10 · Threats 6 · Matrices 1) | C | FR-LIB-01, 03, 11 |
| UAT-LIB-02 | Malformed library rejected | Admin | — | Upload YAML with unknown top-level key | Clear error list; nothing stored | H | FR-LIB-01 |
| UAT-LIB-03 | Unsafe YAML rejected | Admin | — | Upload YAML containing `!!python/object` | Rejected; nothing executed | C | FR-LIB-01, NFR-SEC |
| UAT-LIB-04 | Duplicate / lower version | Admin | LIB-01 | Upload same file; then a version 0 copy | Both rejected with reason | H | FR-LIB-02 |
| UAT-LIB-05 | Missing dependency | Admin | — | Upload library depending on unknown URN → Load | 400 listing the missing URN; no partial objects | H | FR-LIB-03 |
| UAT-LIB-06 | Oversize file | Admin | — | Upload 11 MB file | Rejected | M | FR-LIB-01 |
| UAT-LIB-07 | Referential read-only | Admin | LIB-01 | Try to edit framework / matrix / library ref control | No edit offered; API 403 | H | FR-LIB-04 |
| UAT-LIB-08 | Unload blocked when in use | Admin | audit uses framework | Unload library | 400 listing blocking audit; after deleting audit, unload succeeds | H | FR-LIB-05 |
| UAT-LIB-09 | Framework tree | Reader | LIB-01 | Open framework → tree | 4 sections, 16 requirements in file order; IG tags visible | M | FR-LIB-09 |
| UAT-LIB-10 | Local reference control & threat | Analyst | — | Create local reference control and threat in Corp IT | Created & editable; library ones stay read-only | M | FR-LIB-10 |

## G. Compliance audits & requirement panel (F-11, F-12)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-CMP-01 | Create audit | Manager | seeded | Audits → New "Q1 audit", perimeter Office network, framework Demo, IG core, due date next month | `CA-n`; progress 0; folder = Corp IT; one RA per node | C | FR-CMP-01, 02 |
| UAT-CMP-02 | Duplicate name+version | Manager | CMP-01 | Create same name/version/perimeter | Field error on name | M | FR-CMP-01 |
| UAT-CMP-03 | Past due date on create | Manager | — | Create with due date yesterday | Rejected on create | M | FR-CMP-07 |
| UAT-CMP-04 | Framework immutable | Manager | CMP-01 | Edit audit | Framework not editable; API change rejected | H | FR-CMP-01 |
| UAT-CMP-05 | Implementation groups | Manager | CMP-01 | Note ACC-2 (advanced) hidden; enable advanced; assess ACC-2; disable advanced; re-enable | ACC-2 appears/disappears; its result survives the toggle; progress denominator changes | H | FR-CMP-03 |
| UAT-CMP-06 | Baseline copy | Manager | seeded 60 % audit | New audit with baseline = seeded audit | Results, scores, observations, links copied | M | FR-CMP-04 |
| UAT-CMP-07 | Metrics correctness | Manager | fixture: 10 in A, 4C/2P/1N/1NA/2 unassessed, scores 80/60/40 | Open audit header | Progress 80 %, compliance 44 %, score 60.0; distribution bar matches | C | FR-CMP-06 |
| UAT-CMP-08 | Done blocked < 100 % | Manager | CMP-07 | Set status Done; then confirm "force" | First blocked with message; confirmation dialog then allows | H | FR-CMP-08 |
| UAT-CMP-09 | Lock audit | Manager | CMP-01 | Lock; try to edit an RA (as manager and admin); unlock | Edits refused for everyone; unlock restores | C | FR-CMP-09 |
| UAT-CMP-10 | Export CSV | Reader-scope reviewer | audit visible | Export CSV | One row per RA with ref_id, name, result, score, observation | M | FR-CMP-11 |
| UAT-CMP-11 | Assess requirement | Analyst | CMP-01 | Open GOV-1 → Compliant, score 80, observation → Ctrl/Cmd+S | Saved toast after server ack; progress updates | C | FR-CMP-05 |
| UAT-CMP-12 | NA needs justification | Analyst | — | Set ACC-1 Not applicable with empty observation; save | Error "A justification is required for Not applicable." on observation | C | FR-CMP-05 |
| UAT-CMP-13 | Score out of range | Analyst | — | Enable scoring, enter 150 | Field error | H | FR-CMP-05 |
| UAT-CMP-14 | Section nodes not editable | Analyst | — | Try to set result on GOV section (non-assessable) | No result control; API 400 | M | FR-CMP-05 |
| UAT-CMP-15 | Unsaved changes guard & reviewer flag | Analyst/Manager | — | Change result, click elsewhere; then manager sets review flag "changes requested" with note | Warning prompt before leaving; flag & note visible on RA | M | FR-UI-04, FR-CMP-12 |

## H. Assignment workflow (F-13)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-ASG-01 | Create assignment | Manager | fresh audit | Audit → Assignments → New: tick GOV-1, ACC-1; assignee auditee | Draft card with 2 requirements | C | FR-ASG-01 |
| UAT-ASG-02 | Overlap rejected | Manager | ASG-01 | New assignment including GOV-1 | Error listing GOV-1 | H | FR-ASG-02 |
| UAT-ASG-03 | Edit only in draft | Manager | ASG-01 | Add requirement in draft (ok); Start; try to change assignees | Draft edit ok; after start → refused (409) | H | FR-ASG-07 |
| UAT-ASG-04 | Start | Manager | ASG-01 | Start | Status In progress; event logged | C | FR-ASG-03, 06 |
| UAT-ASG-05 | Auditee sees only assigned | Auditee | ASG-04 | Log in → My assignments → Open | Only GOV-1, ACC-1 visible; no other audits/menus | C | FR-ASG-10, FR-CMP-10 |
| UAT-ASG-06 | Auditee edit limits | Auditee | ASG-05 | Set result, observation, upload evidence; try to change due date / name via API | Allowed fields saved; others 403 | C | FR-ASG-08 |
| UAT-ASG-07 | Submit blocked with gaps | Auditee | only GOV-1 assessed | Submit | Error listing ACC-1 as missing | C | FR-ASG-04 |
| UAT-ASG-08 | Submit | Auditee | both assessed | Submit | Submitted; auditee view becomes read-only | C | FR-ASG-03 |
| UAT-ASG-09 | Request changes needs notes | Manager | ASG-08 | Request changes with empty notes; then with "Add MFA evidence" | Empty refused; with notes → changes_requested; auditee sees note | C | FR-ASG-05 |
| UAT-ASG-10 | Resubmit & close | Auditee → Manager | ASG-09 | Auditee edits, resubmits; manager closes | Submitted → Closed; history shows all events with actors | C | FR-ASG-03, 06 |
| UAT-ASG-11 | Invalid transitions | Manager | closed assignment | Via UI only valid buttons shown; via API try `start` on closed | Only Reopen / Reopen for editing buttons; API 409 "Invalid transition from closed to in_progress." | H | FR-ASG-03 |
| UAT-ASG-12 | Analyst warning on assigned item | Analyst | active assignment | Open an assigned RA | Can edit; banner warns item is under active assignment | M | FR-ASG-09 |

## I. Applied controls & remediation (F-14, F-15)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-CTL-01 | Create from reference control | Analyst | demo library | New control, pick RC-MFA | Name/category/CSF prefilled & editable; `AC-n` | H | FR-CTL-01, 02 |
| UAT-CTL-02 | Validation | Analyst | — | Link `ftp://x`, progress 120, cost build −5 | Field errors each | M | FR-CTL-04 |
| UAT-CTL-03 | Quadrant | Analyst | — | impact 4 + effort S; impact 4 + effort L; impact 2 + effort XL; impact 2 + effort S; no effort | quick_win; major_project; questionable; fill_in; empty | H | FR-CTL-03 |
| UAT-CTL-04 | Overdue flag | Analyst | — | ETA yesterday status to_do; then status active | Red ETA / overdue; cleared when active | H | FR-CTL-03 |
| UAT-CTL-05 | To-do & duplicate | Analyst | seeded | Open to-do view; duplicate a control | Overdue + next-30-day items listed; copy created with new ref_id | M | FR-CTL-05 |
| UAT-CTL-06 | One control, many requirements | Analyst | 2 audits | Link the same MFA control to ACC-1 in both audits and to a risk scenario | Control detail shows all 3 links | C | FR-CTL-06 |
| UAT-CTL-07 | Unique name per domain | Analyst | — | Create "mfa" when "MFA" exists in same domain; same name in other domain | Rejected (case-insensitive); other domain ok | M | §5 |
| UAT-CTL-08 | Gap → control from audit | Analyst | RA non_compliant | Click "Create control from gap", name, owner, ETA | Control `to_do` in audit's domain, already linked to RA | C | FR-CMP-13 |

## J. Evidence (F-16)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-EVD-01 | Upload PDF evidence | Analyst | — | New evidence → upload a PDF | Revision v1 with size, type, hash | C | FR-EVD-02 |
| UAT-EVD-02 | New revision | Analyst | EVD-01 | Upload another file | v2 created; v1 unchanged and still downloadable | H | FR-EVD-02 |
| UAT-EVD-03 | Disguised HTML rejected | Analyst | — | Upload HTML file renamed `.pdf` | Rejected | C | FR-EVD-03 |
| UAT-EVD-04 | SVG / exe / oversize rejected | Analyst | — | Upload `.svg`, an executable, a 26 MB file | Each rejected with reason | C | FR-EVD-03 |
| UAT-EVD-05 | Link-only evidence | Analyst | — | Revision with `https://` link; then `javascript:` link; then neither | First ok; others rejected | M | FR-EVD-02 |
| UAT-EVD-06 | Download headers | Analyst | EVD-01 | Download; inspect response headers | Attachment, nosniff, CSP sandbox; original (sanitized) filename | H | FR-EVD-05 |
| UAT-EVD-07 | No download without permission | Reader (Cloud) | Corp IT evidence id | GET `/fe-api/evidence-revisions/<id>/attachment/` | 404; file storage path not guessable/public | C | FR-EVD-04, 05 |
| UAT-EVD-08 | Expired evidence | Analyst | seeded (2 expired) | Evidence list filter expired | 2 shown as Expired | M | FR-EVD-01 |

## K. Assets (F-17)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-AST-01 | Create primary & supporting | Analyst | — | Primary "Payroll data" (C=4, I=3); supporting "DB server" child of it | `AST-n`; supporting shows inherited C=4, I=3 read-only | H | FR-AST-01, 03 |
| UAT-AST-02 | Primary cannot have parent | Analyst | — | Give a primary asset a parent | Rejected | M | FR-AST-02 |
| UAT-AST-03 | Cycle rejected | Analyst | A→B→C supporting chain | Set C as parent of A | Rejected (cycle) | H | FR-AST-02 |
| UAT-AST-04 | DR objectives order | Analyst | — | RPO 2 h, RTO 1 h | Rejected; RPO 1 h, RTO 2 h, MTD 1 d accepted | M | FR-AST-04 |
| UAT-AST-05 | Display scale setting | Admin | AST-01 | Change the scale from the default 1-4 to FIPS-199, then back | Values display in the new scale; stored values unchanged | L | FR-AST-05 |
| UAT-AST-06 | Unique asset name | Analyst | — | Duplicate name in same domain | Field error | L | §5 |

## L. Risk (F-18, F-19, F-20)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-RSK-01 | Create risk assessment | Manager | demo matrix | New RA on Office network (the manager's domain), matrix Demo 5x5 | `RA-n`; matrix shown; not editable later | H | FR-RSK-01 |
| UAT-RSK-02 | Scenario levels computed | Analyst | RSK-01 | Scenario current p=Likely, i=Severe | Level Critical (chip with text "Critical", not color only) | C | FR-RSK-03 |
| UAT-RSK-03 | Spot-check matrix | Analyst | — | (Rare, Severe), (Possible, Moderate), (Almost certain, Negligible), (Unlikely, Minor) | Medium, Medium, Medium, Low | H | FR-RSK-03, LG-20 |
| UAT-RSK-04 | Not rated | Analyst | — | Leave residual impact "--" | Residual level "--" | M | FR-RSK-03 |
| UAT-RSK-05 | Residual above current warning | Analyst | — | Current = Low, residual = High; save | Saved with visible warning | M | FR-RSK-04 |
| UAT-RSK-06 | Live preview equals saved | Analyst | — | Change selects; watch chip; save | Preview chip matches server value after save | H | §18.6 |
| UAT-RSK-07 | Link threats, assets, existing vs additional controls | Analyst | seeded | Edit scenario links | Saved in correct lists | M | FR-RSK-02 |
| UAT-RSK-08 | Gap → control from scenario | Analyst | scenario | "Create control" | New `to_do` control linked as additional control | H | FR-RSK-06 |
| UAT-RSK-09 | Heatmaps | Manager | seeded 8 scenarios | Open risk assessment | Current & residual heatmaps; counts in cells sum to 8; legend text present | H | FR-RSK-05 |
| UAT-RSK-10 | Cell click filters table | Manager | RSK-09 | Click a cell | Table shows exactly that cell's scenarios | M | FR-UI-04 |
| UAT-RSK-11 | Vulnerability with CVE | Analyst | — | Create vuln severity High, reference CVE flagged KEV, link asset | Saved; visible from asset | M | FR-RSK-07 |

## M. Analytics (F-21)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-RPT-01 | Scoped numbers — analyst | Analyst | seeded | Open Analytics; compare with `analytics_expected.json` for analyst | All cards equal expected values | C | FR-RPT-01 |
| UAT-RPT-02 | Scoped numbers — reader | Reader | seeded | Same as RPT-01 for reader | Only Cloud Platform data; equals expected | C | FR-RPT-01 |
| UAT-RPT-03 | Drill-down consistency | Analyst | seeded | Click Overdue controls card (3) | Opens `/applied-controls?overdue=true` with 3 rows | H | FR-RPT-02 |
| UAT-RPT-04 | Domain filter | Analyst | seeded | Switch domain to Corp IT | All cards recompute to that domain | H | FR-RPT-01 |
| UAT-RPT-05 | Live update | Analyst | seeded | Mark an overdue control Active; reload dashboard | Overdue count decreases by 1 | H | §1.2 honest state |
| UAT-RPT-06 | High risks list | Manager | seeded | "Risks above tolerance" card (named "High risks" until 2027-01-02) | 3 scenarios (2 High + 1 Critical), Critical first | M | LG-21 |

## N. Onboarding & demo (F-22)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-ONB-01 | First-run wizard | Admin | **FRESH** | After AUTH-07: create domain + perimeter; click "Load demo data" | Lands on Analytics with demo numbers and a "Next step" card | H | FR-UI-04, FR-PLT-10 |
| UAT-ONB-02 | Seed idempotent | Ops | seeded + 1 non-demo control | `make seed` twice | Same demo counts; the non-demo control still exists | H | FR-PLT-10 |
| UAT-ONB-03 | Demo disabled | Admin | `DEMO_DATA_ENABLED=False` | Look for Load demo data on the first-run demo step (`/first-run?step=3`); call the endpoint | Button absent; API refuses | M | FR-PLT-10 |

## O. Operations & security (F-23)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-OPS-01 | 15-minute setup | New developer | clean machine with Docker | Follow README only, time it | Running with demo data ≤ 15 min | H | SC-01 |
| UAT-OPS-02 | Security headers | Ops | running | `curl -I https://host:8443/` and `/api/health/` | HSTS, nosniff, Referrer-Policy same-origin, X-Frame-Options DENY, CSP | H | NFR-SEC-03 |
| UAT-OPS-03 | Persistence | Analyst/Ops | data created | `docker compose restart`; reload | All data & files present | C | NFR-OPS-02 |
| UAT-OPS-04 | Production config | Ops | prod env | Start without `DJANGO_SECRET_KEY`; open `/api/schema/swagger/` with DEBUG=False | Startup fails clearly; Swagger unavailable | H | NFR-SEC-04, 07 |

## P. Accessibility & responsive (F-24)

| ID | Title | Persona | Preconditions | Steps | Expected result | Pri | Trace |
|---|---|---|---|---|---|---|---|
| UAT-A11Y-01 | Keyboard-only audit flow | Analyst | seeded | No mouse: skip link → audit → tree → RA → set result → save → close modal with Esc | All reachable with visible focus; focus trapped in modals | H | NFR-A11Y-01 |
| UAT-A11Y-02 | Screen reader labels | Analyst | NVDA/VoiceOver | Navigate a form and autocomplete | Inputs announced with labels; combobox announces options | M | NFR-A11Y-01 |
| UAT-A11Y-03 | Color not sole signal | Any | risk pages | View heatmap in grayscale | Levels readable by text labels | M | NFR-A11Y-02 |
| UAT-A11Y-04 | Responsive | Any | — | 360, 768, 1280 px widths on dashboard, list, audit detail | No content overflow; sidebar becomes drawer below 1024 px | M | NFR-UX-04 |

---

## Summary

| Area | Cases | Critical | High |
|---|---|---|---|
| A Auth | 12 | 8 | 4 |
| B Org/IAM | 10 | 3 | 4 |
| C RBAC | 8 | 7 | 1 |
| D UI | 9 | 0 | 4 |
| E Platform | 6 | 0 | 3 |
| F Libraries | 10 | 2 | 5 |
| G Compliance | 15 | 5 | 4 |
| H Assignments | 12 | 8 | 3 |
| I Controls | 8 | 2 | 3 |
| J Evidence | 8 | 4 | 2 |
| K Assets | 6 | 0 | 2 |
| L Risk | 11 | 1 | 5 |
| M Analytics | 6 | 2 | 3 |
| N Onboarding | 3 | 0 | 2 |
| O Ops | 4 | 1 | 3 |
| P A11y | 4 | 0 | 1 |
| **Total** | **132** | **43** | **49** |

## Sign-off

| Role | Name | Decision | Date |
|---|---|---|---|
| Product owner | | ☐ Accept ☐ Accept with conditions ☐ Reject | |
| Security reviewer | | | |
| QA lead | | | |
