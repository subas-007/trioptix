# 04 — Data Flow Diagrams

Notation (Yourdon/DeMarco, drawn in Mermaid): **rectangle** = external entity, **rounded/circle** = process, **cylinder** = data store, arrows = labelled data flows. Every process that reads or writes operational data passes through **P2 Authorize** — that is the single authorization path (§6.3) made visible.

## Data store dictionary

| ID | Store | Contents |
|---|---|---|
| D1 | Identity store | Folder, FolderAncestor, User, UserGroup, Role, Permission, RoleAssignment |
| D2 | Token store | knox AuthToken (hashed), PersonalAccessToken |
| D3 | Library store | StoredLibrary (raw content, hash), LoadedLibrary |
| D4 | Referential catalog | Framework, RequirementNode, ReferenceControl, Threat, RiskMatrix |
| D5 | Compliance store | ComplianceAssessment, RequirementAssessment, RequirementAssignment, RequirementAssignmentEvent |
| D6 | Controls & evidence store | AppliedControl, Evidence, EvidenceRevision (metadata) |
| D7 | File blob store | Private attachment bytes named by UUID |
| D8 | Asset & risk store | Asset, RiskAssessment, RiskScenario, Vulnerability |
| D9 | Platform store | GlobalSettings, FeatureFlags, FilteringLabel |
| D10 | Audit log | django-auditlog LogEntry |
| D11 | Throttle cache | login failure counters (IP+email, 15 min) |

---

## DFD Level 0 — Context

```mermaid
flowchart LR
  ADM[Administrator]
  USR[Domain user<br/>manager · analyst · approver · reader]
  AUD[Auditee]
  BOT[Automation client]
  SYS((0<br/>Trioptix GRC<br/>Platform))
  ADM -- credentials, org structure, users/roles, library files, settings --> SYS
  SYS -- tokens, audit log, validation errors, catalogs --> ADM
  USR -- credentials, audits, assessments, controls, evidence files, assets, risks --> SYS
  SYS -- scoped lists, metrics, heatmaps, CSV exports, file downloads --> USR
  AUD -- credentials, answers on assigned requirements, evidence, submit --> SYS
  SYS -- my assignments, reviewer notes --> AUD
  BOT -- PAT + REST requests --> SYS
  SYS -- JSON responses --> BOT
```

---

## DFD Level 1 — Major processes

```mermaid
flowchart TB
  ADM[Administrator]
  USR[Domain user]
  AUD[Auditee]
  BOT[Automation client]

  P1((1.0<br/>Authenticate &<br/>manage sessions))
  P2((2.0<br/>Authorize<br/>RBAC resolver))
  P3((3.0<br/>Administer org<br/>& IAM))
  P4((4.0<br/>Manage libraries<br/>& catalog))
  P5((5.0<br/>Run compliance<br/>audits & assignments))
  P6((6.0<br/>Manage controls<br/>& evidence))
  P7((7.0<br/>Manage assets<br/>& risk))
  P8((8.0<br/>Compute analytics<br/>& exports))
  P9((9.0<br/>Platform services<br/>audit log · settings · health))

  D1[(D1 Identity)]
  D2[(D2 Tokens)]
  D3[(D3 Libraries)]
  D4[(D4 Catalog)]
  D5[(D5 Compliance)]
  D6[(D6 Controls & evidence)]
  D7[(D7 File blobs)]
  D8[(D8 Assets & risk)]
  D9[(D9 Platform)]
  D10[(D10 Audit log)]
  D11[(D11 Throttle)]

  ADM & USR & AUD -- email+password --> P1
  BOT -- PAT --> P1
  P1 <--> D2
  P1 <--> D11
  P1 -- lookup user --> D1
  P1 -- authenticated principal --> P2
  P2 -- read assignments, folder closure --> D1
  P2 -- allowed folder ids / decision --> P3 & P4 & P5 & P6 & P7 & P8

  ADM -- domains, users, groups, roles --> P3
  P3 <--> D1
  ADM -- library file --> P4
  P4 <--> D3
  P4 -- referential objects --> D4
  USR & AUD -- audit data, results, transitions --> P5
  P5 <--> D5
  P5 -- framework tree --> D4
  P5 -- link / create control --> P6
  USR & AUD -- controls, evidence, files --> P6
  P6 <--> D6
  P6 <--> D7
  USR -- assets, scenarios, ratings --> P7
  P7 <--> D8
  P7 -- matrix --> D4
  P7 -- link / create control --> P6
  P8 -- read scoped --> D5 & D6 & D8
  P8 -- dashboards, CSV --> USR
  P3 & P5 & P6 & P7 -- change records --> P9
  P9 <--> D9
  P9 --> D10
```

| Process | Inputs | Outputs | Spec |
|---|---|---|---|
| 1.0 Authenticate | credentials, PAT, cookie | token, current-user, 401/429 | §4.1, §8.1–8.3 |
| 2.0 Authorize | principal, perm codename, object/folder | allowed folder set, allow/deny, viewable id queryset | §6.3 |
| 3.0 Administer IAM | folder/user/group/role payloads | persisted IAM objects, builtin groups | §6.1 |
| 4.0 Libraries | YAML/JSON file | stored & loaded library, referential objects, errors | §6.4 |
| 5.0 Compliance | audit, RA, assignment payloads | RAs, metrics, events, tree, CSV | §6.5, §7.1–7.7 |
| 6.0 Controls & evidence | control/evidence payloads, files | controls, revisions, blobs, downloads | §6.6, §7.9–7.10 |
| 7.0 Assets & risk | asset, scenario payloads | computed levels, warnings, matrix cells | §6.7, §7.8 |
| 8.0 Analytics | `?folder=`, principal | overview JSON, CSV | §12 |
| 9.0 Platform | change events, settings | audit log entries, flags, health | §6.8, §8.11 |

---

## DFD Level 2

### DFD-2.1 — Process 2.0 Authorize (the single access path)

```mermaid
flowchart LR
  REQ[/API request<br/>user, method, object or payload/]
  P21((2.1<br/>Map verb → perm<br/>GET→view · POST→add<br/>PUT/PATCH→change · DELETE→delete))
  P22((2.2<br/>Effective assignments<br/>direct ∪ via groups<br/>∅ if inactive))
  P23((2.3<br/>Allowed folder ids<br/>perimeter folders<br/>+ descendants if recursive<br/>+ root for view_referential))
  P24((2.4<br/>Resolve IAM folder<br/>obj.folder or IAM_SCOPE_FIELD))
  P25((2.5<br/>Decide<br/>queryset filter · object check<br/>create-in-folder · link fields · move))
  P26((2.6<br/>Assignment scope<br/>auditee gate))
  D1[(D1 Identity)]
  D5[(D5 Compliance)]
  OUT[/allow · 404 · 403 · 400 link error/]
  REQ --> P21 --> P23
  REQ --> P22
  D1 -- RoleAssignment, UserGroup, Role perms --> P22
  P22 --> P23
  D1 -- FolderAncestor closure --> P23
  REQ --> P24 --> P25
  P23 -- folder id set --> P25
  D5 -- assignments where user is assignee --> P26 --> P25
  P25 --> OUT
```

### DFD-2.2 — Process 4.0 Manage libraries

```mermaid
flowchart LR
  ADM[Administrator]
  P41((4.1<br/>Receive upload<br/>≤10 MB))
  P42((4.2<br/>Parse<br/>yaml.safe_load))
  P43((4.3<br/>Validate<br/>JSON Schema · keys ·<br/>urn lowercase · matrix grid))
  P44((4.4<br/>Version check<br/>urn,version new & not lower))
  P45((4.5<br/>Import<br/>deps first · create objs ·<br/>build tree · order_id))
  P46((4.6<br/>Unload<br/>in-use check))
  D3[(D3 Libraries)]
  D4[(D4 Catalog)]
  D5[(D5 Compliance)]
  D8[(D8 Assets & risk)]
  ADM -- file --> P41 --> P42 --> P43 --> P44
  D3 -- existing urn/versions --> P44
  P44 -- StoredLibrary --> D3
  ADM -- import id --> P45
  D3 -- content, dependencies --> P45
  P45 -- frameworks, nodes, controls, threats, matrices --> D4
  P45 -- LoadedLibrary --> D3
  ADM -- unload id --> P46
  D5 -- audits using framework --> P46
  D8 -- risk assessments using matrix --> P46
  P46 -- delete objects --> D4
  P43 & P44 & P45 & P46 -- 400 errors list --> ADM
```

### DFD-2.3 — Process 5.0 Compliance audit lifecycle

```mermaid
flowchart LR
  MGR[Manager / Analyst]
  P51((5.1<br/>Create audit<br/>validate perimeter, framework,<br/>name+version, due_date))
  P52((5.2<br/>Generate RAs<br/>one per node, selected by IG,<br/>optional baseline copy))
  P53((5.3<br/>Assess requirement<br/>result · score · observation ·<br/>links))
  P54((5.4<br/>Compute metrics<br/>progress · distribution · score))
  P55((5.5<br/>Change IG selection<br/>recompute selected))
  P56((5.6<br/>Lock / unlock · status<br/>done rule))
  P57((5.7<br/>Gap → control))
  D4[(D4 Catalog)]
  D5[(D5 Compliance)]
  D6[(D6 Controls)]
  MGR -- audit payload --> P51
  D4 -- framework, scores --> P51
  P51 --> P52
  D4 -- requirement nodes --> P52
  P52 -- RAs --> D5
  MGR -- RA patch --> P53 <--> D5
  D5 --> P54 -- metrics --> MGR
  MGR -- IG list --> P55 <--> D5
  MGR -- lock/status --> P56 <--> D5
  P54 -- progress --> P56
  MGR -- name, owner, eta --> P57
  P57 -- new AppliedControl --> D6
  P57 -- link --> D5
```

### DFD-2.4 — Assignment workflow (part of 5.0)

```mermaid
flowchart LR
  MGR[Transition holder]
  AUD[Auditee]
  P61((5.8<br/>Create / edit assignment<br/>draft only · no overlap))
  P62((5.9<br/>Transition<br/>state machine LG-13))
  P63((5.10<br/>Submit check<br/>all assessed?))
  P64((5.11<br/>Record event))
  P65((5.12<br/>Auditee edit gate<br/>LG-04))
  D5[(D5 Compliance)]
  MGR -- assignees, RA ids --> P61 <--> D5
  MGR -- start/request-changes/close/reopen --> P62
  AUD -- submit --> P63 --> P62
  D5 -- RA results --> P63
  P62 -- new status --> D5
  P62 --> P64 -- event --> D5
  AUD -- RA patch --> P65
  D5 -- assignment status, assignees --> P65
  P65 -- allowed fields only --> D5
  D5 -- my assignments, notes --> AUD
```

### DFD-2.5 — Process 6.0 Evidence & files

```mermaid
flowchart LR
  U[User]
  P61((6.1<br/>Create evidence))
  P62((6.2<br/>Validate file<br/>size · magic MIME ·<br/>deny SVG/HTML))
  P63((6.3<br/>Store blob<br/>UUID name · sha256))
  P64((6.4<br/>Create revision<br/>version = max+1 · immutable))
  P65((6.5<br/>Authorize & stream<br/>download headers))
  P66((6.6<br/>Expiry on read))
  D6[(D6 Evidence)]
  D7[(D7 Blobs)]
  U -- name, status, expiry --> P61 --> D6
  U -- file / link --> P62 -- accepted bytes --> P63 --> D7
  P63 -- hash, size, type --> P64 --> D6
  U -- download request --> P65
  D6 -- revision meta --> P65
  D7 -- bytes --> P65 -- attachment stream --> U
  D6 --> P66 -- status=expired view --> U
```

### DFD-2.6 — Process 7.0 Risk

```mermaid
flowchart LR
  AN[Analyst]
  P71((7.1<br/>Manage assets<br/>cycle check · DRO order ·<br/>objectives inheritance))
  P72((7.2<br/>Create risk assessment<br/>matrix immutable))
  P73((7.3<br/>Rate scenario<br/>range-validate p,i))
  P74((7.4<br/>Compute levels<br/>grid lookup ×3 · warning))
  P75((7.5<br/>Build heatmap cells))
  D4[(D4 Matrices)]
  D8[(D8 Assets & risk)]
  AN -- asset --> P71 <--> D8
  AN -- RA payload --> P72 --> D8
  D4 -- matrix --> P72
  AN -- p,i ×3, treatment, links --> P73 --> P74
  D4 -- grid --> P74
  P74 -- levels --> D8
  P74 -- warnings --> AN
  D8 --> P75 -- cells with scenario ids --> AN
```

### DFD-2.7 — Process 8.0 Analytics

```mermaid
flowchart LR
  U[Any user]
  P81((8.1<br/>Scope<br/>viewable ids per model<br/>∩ ?folder subtree))
  P82((8.2<br/>Aggregate<br/>audits · requirements ·<br/>controls · risks · evidence ·<br/>assignments))
  P83((8.3<br/>Attach drill-down<br/>filters))
  D5[(D5)]
  D6[(D6)]
  D8[(D8)]
  U -- folder filter --> P81
  P81 --> P82
  D5 & D6 & D8 -- scoped rows --> P82
  P82 --> P83 -- overview JSON --> U
```

## Trust boundaries (for threat modelling)

| Boundary | Crossing flows | Controls |
|---|---|---|
| Internet ↔ Caddy | all browser and PAT traffic | TLS, headers, single origin |
| Browser JS ↔ BFF | fe-api calls | httpOnly cookie, Origin check, csrf.checkOrigin |
| BFF ↔ API | server fetch with Token | internal network only |
| API ↔ file store | blobs | UUID names, no public path, streamed after RBAC |
| Library file ↔ parser | untrusted YAML | safe_load, JSON Schema, size limit |
