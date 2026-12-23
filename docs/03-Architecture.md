# 03 — Architecture & Design

Diagrams are Mermaid (render on GitHub/GitLab, VS Code, or mermaid.live).

## 1. System context (C4 level 1)

```mermaid
flowchart LR
  subgraph Users
    A[Administrator]
    M[Domain manager]
    AN[Analyst]
    R[Reader / auditor]
    AU[Auditee]
    AP[Approver]
  end
  BOT[Automation client<br/>PAT]
  SYS[(Trioptix GRC Platform)]
  LIBF[/Library files<br/>YAML/JSON/]
  S3[(S3-compatible bucket<br/>optional)]
  SMTP[[SMTP server — R2]]
  A & M & AN & R & AU & AP -- HTTPS browser --> SYS
  BOT -- HTTPS REST, Token PAT --> SYS
  LIBF -- upload --> SYS
  SYS -- private objects --> S3
  SYS -. notifications R2 .-> SMTP
```

## 2. Containers (C4 level 2)

```mermaid
flowchart TB
  B[Browser] -- HTTPS :8443 --> C[Caddy 2<br/>TLS, security headers, single origin]
  C -- "/api/*" --> D[Django + DRF<br/>gunicorn :8000]
  C -- "/*" --> F[SvelteKit SSR<br/>node :3000]
  F -- "server-side fetch<br/>Authorization: Token (internal network)" --> D
  D --> P[(PostgreSQL 16+)]
  D --> FS[(Private file storage<br/>volume db/attachments or S3)]
  H[Huey worker — R2] -.-> P
  H -.-> FS
```

| Container | Responsibility | Never does |
|---|---|---|
| Caddy | TLS, routing, HSTS/CSP/nosniff/XFO/Referrer headers | Business logic |
| SvelteKit (BFF) | SSR pages, form actions, holds token in httpOnly cookie, `fe-api` proxy with Origin check | Authorization decisions, computing business values (preview only) |
| Django API | All business rules, validation, RBAC resolver, computations, file streaming | Serve uploaded files from a public path |
| PostgreSQL | System of record | — |
| File storage | Private blobs named by UUID | Public access |

## 3. Backend components (C4 level 3)

```mermaid
flowchart LR
  subgraph config
    SET[settings.py env-driven]
    URL[urls.py]
  end
  subgraph iam
    RBAC[rbac.py RESOLVER<br/>effective_assignments · allowed_folder_ids<br/>is_access_allowed · get_iam_folder · viewable_ids]
    IAMM[Folder · User · UserGroup · Role<br/>RoleAssignment · PAT]
    AUTHV[login · logout · current-user<br/>first-run · change-password]
    PERM[RBACPermissions<br/>BaseModelViewSet]
  end
  subgraph library
    LDR[YAML loader + JSON Schema]
    LIBM[StoredLibrary · LoadedLibrary]
    DEMO[demo library + seed_demo]
  end
  subgraph core
    REF[Framework · RequirementNode<br/>ReferenceControl · Threat · RiskMatrix]
    OPS["ComplianceAssessment · RequirementAssessment<br/>RequirementAssignment + Event<br/>AppliedControl · Evidence + Revision<br/>Asset · RiskAssessment · RiskScenario · Vulnerability"]
    SVC[services: metrics · levels · quadrant<br/>state machine · gap→control · ref_id]
    ANA[analytics overview]
    FILES[file validation + streaming]
  end
  subgraph global_settings
    GS[GlobalSettings · FeatureFlags]
  end
  PERM --> RBAC
  OPS --> SVC
  ANA --> RBAC
  FILES --> RBAC
  LDR --> REF
```

**Layering rule:** viewset → serializer (validation, link-field scoping via resolver) → service functions (pure business rules, unit-tested) → models. Only `iam/` touches `RoleAssignment.objects` (CI grep).

## 4. Frontend components

```mermaid
flowchart TB
  HOOK[hooks.server.ts<br/>handle: cookie→current-user→locals.user<br/>handleFetch: add Token + Accept-Language]
  PROXY["routes/fe-api/[...path]/+server.ts<br/>Origin check → forward → stream"]
  REG[lib/utils/crud.ts — model registry]
  ZOD[lib/utils/schemas.ts — zod]
  NAV[SideBar/navData.ts]
  GEN[ModelTable · DetailView · ModelForm<br/>CreateModal · DeleteConfirmModal]
  SPEC[Specialized pages: first-run, audit detail,<br/>RA panel, assignments, my-assignments,<br/>risk assessment, scenario editor, libraries, analytics]
  I18N[Paraglide messages/en.json, fr stub]
  REG --> GEN
  ZOD --> GEN
  GEN --> PROXY
  SPEC --> GEN
  NAV --> HOOK
```

## 5. Key sequences

### SEQ-01 Login (BFF pattern)
```mermaid
sequenceDiagram
  participant B as Browser
  participant S as SvelteKit
  participant D as Django
  B->>S: POST /login (form action, email, password)
  S->>D: POST /api/iam/login/
  alt valid & not throttled
    D-->>S: 200 {token, expiry}
    S-->>B: 303 → next; Set-Cookie token (httpOnly, secure, lax)
  else bad credentials
    D-->>S: 400 "Invalid credentials."
    S-->>B: form error (same text)
  else 6th failure in 15 min
    D-->>S: 429
    S-->>B: "Too many attempts" message
  end
```

### SEQ-02 Client data call through the proxy
```mermaid
sequenceDiagram
  participant B as Browser JS
  participant P as fe-api proxy
  participant D as Django
  participant R as Resolver
  B->>P: PATCH /fe-api/applied-controls/{id}/ (cookie)
  P->>P: method state-changing? Origin == APP origin?
  alt Origin mismatch
    P-->>B: 403
  else ok
    P->>D: PATCH /api/applied-controls/{id}/ + Token
    D->>R: viewable_ids → object in queryset?
    alt not viewable
      D-->>P: 404
    else viewable
      D->>R: is_access_allowed(change, folder)
      D-->>P: 200 / 403 / 400
    end
    P-->>B: stream response
  end
```

### SEQ-03 Library upload & import
```mermaid
sequenceDiagram
  participant A as Admin
  participant D as Django
  participant DB as PostgreSQL
  A->>D: POST stored-libraries/upload/ (file ≤10 MB)
  D->>D: yaml.safe_load → JSON Schema → urn/version checks
  D->>DB: insert StoredLibrary (is_loaded=false)
  A->>D: POST stored-libraries/{id}/import/
  D->>DB: BEGIN
  D->>D: resolve dependencies (missing → 400, ROLLBACK)
  D->>DB: create referential objects, build tree by parent_urn, order_id
  D->>DB: LoadedLibrary, is_loaded=true; COMMIT
  D-->>A: 201 objects_meta
```

### SEQ-04 Assignment round-trip
```mermaid
sequenceDiagram
  participant M as Manager
  participant API as Django
  participant U as Auditee
  M->>API: POST requirement-assignments/ (draft)
  M->>API: POST /{id}/start/  → in_progress (+event)
  U->>API: GET requirement-assignments/mine/
  U->>API: PATCH requirement-assessments/{ra}/ (gate LG-04)
  U->>API: POST /{id}/submit/
  alt some RA not_assessed
    API-->>U: 400 missing [ref_ids]
  else all assessed
    API-->>U: 200 submitted (+event)
  end
  M->>API: POST /{id}/request-changes/ {notes} → changes_requested
  U->>API: PATCH … then POST submit → submitted
  M->>API: POST /{id}/close/ → closed
```

### SEQ-05 Gap → control
```mermaid
sequenceDiagram
  participant AN as Analyst
  participant API as Django
  AN->>API: POST requirement-assessments/{id}/create-applied-control/ {name, owner[], eta, priority}
  API->>API: require add_appliedcontrol on audit folder
  API->>API: BEGIN; create AppliedControl(status=to_do, folder=audit.folder, ref AC-n); link to RA; COMMIT
  API-->>AN: 201 control
```

### SEQ-06 Evidence upload & download
```mermaid
sequenceDiagram
  participant U as User
  participant API as Django
  participant FS as Storage
  U->>API: POST evidence-revisions/ (multipart)
  API->>API: size ≤ max? python-magic MIME in allow-list? not SVG/HTML?
  API->>FS: write <uuid> (no extension, private)
  API-->>U: 201 {version, hash, size, content_type}
  U->>API: GET evidence-revisions/{id}/attachment/
  API->>API: viewable? (else 404)
  API->>FS: read stream
  API-->>U: 200 attachment; nosniff; CSP sandbox
```

## 6. Deployment view

```mermaid
flowchart LR
  subgraph host [Docker host]
    subgraph net_public [published 127.0.0.1:8443 in dev]
      CAD[caddy]
    end
    subgraph net_internal [internal network]
      FE[frontend<br/>node, non-root, ro rootfs]
      BE[backend<br/>migrate → gunicorn, non-root, ro rootfs]
      PG[(postgres<br/>volume, pg_isready)]
      VOL[(attachments volume)]
      MP[mailpit — dev profile]
    end
  end
  CAD --> FE
  CAD --> BE
  FE --> BE
  BE --> PG
  BE --> VOL
```

Container hardening for every app service: `user: non-root`, `read_only: true`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, `tmpfs: /tmp`. Health-gated start order: postgres → backend (`/api/health/`) → frontend → caddy.

## 7. Cross-cutting design decisions

| Concern | Decision | Ref |
|---|---|---|
| Folder hierarchy queries | Closure table `FolderAncestor(ancestor, descendant, depth)` maintained on save; recursive CTE kept as test oracle | ADR-0002 |
| Login throttle store | Django DB cache table (no Redis in R1) so multiple gunicorn workers share counts | ADR-0003 |
| Auditee scoping | Assignment-scope helper lives **inside** `iam/rbac.py`; Auditee role does not carry `change_requirementassessment` | ADR-0004 (accepted), OQ-03 resolved |
| ref_id generation | `max(n)+1` per (model, folder) under `select_for_update` on the folder row (not count+1) | ADR-0005, OQ-06 |
| Computed values | Levels, progress, score, quadrant, overdue computed server-side in service functions; frontend preview shares JSON fixtures with backend tests | §18.6 |
| Time | All "today" via one `core.clock.today()` (patchable) so E2E/date tests are deterministic | ADR-0006, OQ-08 |
| Error format | DRF standard shapes §9.1; 409 for transitions/draft-only edits; 403 `Audit is locked.` for locked audits | §9.1, OQ-04 |
