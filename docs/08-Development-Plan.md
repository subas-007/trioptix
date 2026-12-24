# 08 — Development Plan (R1)

## 1. Approach

- **Release → phase → vertical slice** (§0.2, §18.2). Each slice: model + migration → serializer + validation → viewset + permissions → API & IAM tests → UI → E2E. No UI ahead of a working API.
- **Gate-driven:** a phase starts only after the previous gate (07 §2) passes.
- **Test-first for rules:** each LG table (05) is written as a parametrized test before its implementation.
- **Sprints:** 2 weeks. Estimates below assume one developer supervising an AI coding agent; they are planning figures, not commitments, and are re-estimated at each gate.

## 2. Timeline (proposed)

```mermaid
gantt
  title Trioptix R1 plan (proposed, 2-week sprints)
  dateFormat  YYYY-MM-DD
  axisFormat  %d %b
  section Phase 0 Readiness
  Decisions, versions, scaffold plan     :p0, 2027-01-04, 5d
  section Phase 1 Foundation
  S1 Scaffold, settings, compose, IAM models, resolver, oracle :s1, after p0, 10d
  S2 Auth BFF, proxy, IAM API+UI, shell, platform services      :s2, after s1, 10d
  Gate G1                                                       :milestone, g1, after s2, 0d
  section Phase 2 Libraries & Compliance
  S3 Library loader, demo library, catalog, audits + RA gen     :s3, after g1, 10d
  S4 RA panel, metrics, IGs, controls, gap to control, evidence :s4, after s3, 10d
  S5 Assignments + state machine, My assignments, CSV, E2E 2/3/6 :s5, after s4, 10d
  Gate G2                                                       :milestone, g2, after s5, 0d
  section Phase 3 Assets, Risk, Analytics
  S6 Assets, risk matrices, risk assessments, scenarios, heatmaps :s6, after g2, 10d
  S7 Vulns, analytics, seed_demo, a11y + responsive pass, E2E 1-6 :s7, after s6, 10d
  Gate G3                                                        :milestone, g3, after s7, 0d
  section Acceptance
  UAT execution and fixes                                        :uat, after g3, 10d
  R1 sign-off                                                    :milestone, r1, after uat, 0d
```

Roughly 16 weeks end to end (1 week readiness, 14 weeks build, 2 weeks UAT, overlapping fixes).

## 3. Work breakdown structure

### Phase 0 — Readiness (before any code)
| WBS | Task | Output |
|---|---|---|
| 0.1 | Resolve blocking open questions OQ-01 (name), OQ-03 (auditee scoping), OQ-04 (lock status code) | **Done 2026-12-21**: Triopticks (renamed Trioptix 2026-12-23, to match the logo); assignment-only (ADR-0004); 403 |
| 0.2 | Verify every stack version against registries (Python, Django, DRF, SvelteKit, Svelte, Tailwind, Postgres…) | **Done 2026-12-21**: [ADR-0001](decisions/0001-stack-versions.md) |
| 0.3 | Confirm the workspace is a new repo, not the source repo (§18.1) | **Done 2026-12-21**: [CHANGELOG](CHANGELOG.md) Phase 0 checklist |
| 0.4 | Author the remaining 13 synthetic requirements + 8 reference controls + 5 threats for the demo library | **Drafted 2026-12-21**: `backend/library/demo/demo-security-baseline.yaml` (PO review pending) |
| 0.5 | Set up CI skeleton (lint, type-check, test, coverage, audit, gitleaks, grep rule) | **Done 2026-12-21**: `.github/workflows/ci.yml` (green locally; GitHub run on first push) |

### Phase 1 — Foundation (S1–S2)
| WBS | Slice | Key requirements | Tests |
|---|---|---|---|
| 1.1 | **Done 2026-12-22**: Repo layout §4.2, env settings, structlog redaction, secret-key check | NFR-SEC-04 | AT-SEC-SETTINGS |
| 1.2 | **Done 2026-12-22**: Docker Compose, Caddy, hardened containers, Makefile, health/build | FR-PLT-01, NFR-SEC-03/05 | AT-PLT-HEALTH, AT-SEC-HEADERS |
| 1.3 | **Done 2026-12-22**: Folder + closure, Perimeter, User (Argon2), Group, Role, RoleAssignment, PAT; builtin roles/groups seeding | FR-IAM-01…09 | AT-IAM-FOLDER, AT-IAM-GROUPS |
| 1.4 | **Done 2026-12-22**: **Resolver `iam/rbac.py`** + BaseModelViewSet + RBACPermissions + scope-field startup check | FR-IAM-10…17 | **AT-IAM-ORACLE**, AT-IAM-ROLEMATRIX, AT-IAM-SCOPEFIELD |
| 1.5 | **Done 2026-12-22**: Auth endpoints: login (throttle), logout, current-user, first-run, change-password, PATs | FR-AUTH-01…12 | AT-AUTH-* |
| 1.6 | **Done 2026-12-22**: SvelteKit: hooks, login/logout/first-run pages, fe-api proxy with Origin check | FR-AUTH-04/05, FR-UI-05 | AT-FE-HOOKS, AT-FE-PROXY-CSRF |
| 1.7 | **Done 2026-12-22**: Shell: sidebar navData, top bar, domain switcher, theme, Paraglide en + fr stub, error pages | FR-UI-01/02/06 | AT-FE-NAV, AT-FE-I18N |
| 1.8 | **Done 2026-12-22**: Generic CRUD: crud.ts registry, ModelTable, DetailView, ModelForm, modals, cascade-info, choice endpoints, CSV export | FR-UI-03, FR-PLT-06…08 | AT-FE-CRUD, AT-API-CHOICES |
| 1.9 | **Done 2026-12-22** (E2E-1 by script, Playwright pending): IAM screens via generic CRUD; group members action; deactivate user | FR-IAM-05/07 | E2E-1 (partial) |
| 1.10 | **Done 2026-12-22**: Filtering labels, global settings, feature flags, audit log endpoint, ref_id generator | FR-PLT-02…04, 09 | AT-PLT-* |
| 1.11 | **Done 2026-12-22**: OpenAPI + `docs/api.md` auth & errors | FR-PLT-05 | AT-API-SCHEMA |

### Phase 2 — Libraries & compliance (S3–S5)
| WBS | Slice | Key requirements | Tests |
|---|---|---|---|
| 2.1 | **Done 2026-12-22**: JSON Schema, upload, version rules, import transaction, unload, read-only | FR-LIB-01…08, 12 | AT-LIB-* |
| 2.2 | **Done 2026-12-22**: Demo library (16 reqs) bundled + catalog screens, framework tree | FR-LIB-09…11 | AT-LIB-LOAD, AT-LIB-TREE |
| 2.3 | **Done 2026-12-22** (baseline copies applied controls and evidences once 2.6 and 2.8 add them): ComplianceAssessment create + RA generation + IGs + baseline | FR-CMP-01…04, 07 | AT-CMP-CREATE/IG/BASELINE |
| 2.4 | **Done 2026-12-22** (auditee tree scope joins with assignments in 2.9): RA validation, metrics service, done rule, lock, tree & metrics endpoints | FR-CMP-05/06/08…10/12 | AT-CMP-METRICS/DONE/LOCK |
| 2.5 | **Done 2026-12-22** (controls, evidence and assignment banner join in 2.6–2.9): Audit detail page + requirement panel (Ctrl/Cmd+S, unsaved guard) | FR-UI-04 | AT-FE-RAPANEL |
| 2.6 | **Done 2026-12-22** (baseline copies linked controls; `core.clock` per ADR-0006; list ETA flagged when overdue; detail lists the requirements using the control): AppliedControl (prefill, quadrant, overdue, todo, duplicate) + list screen | FR-CTL-01…06 | AT-CTL-* |
| 2.7 | **Done 2026-12-22** (E2E-3 runs at Gate G2): Gap → control (RA): requirement page links controls and offers "Create control from gap" for (partially) non-compliant results | FR-CMP-13 | AT-CMP-GAP2CTL, E2E-3 |
| 2.8 | **Done 2026-12-22** (libmagic content sniffing with an ODF zip fallback; files under ATTACHMENT_ROOT, never served by URL; downloads stream through the API with attachment, nosniff and sandbox headers; upload from the requirement page; E2E-6 runs at Gate G2): Evidence + revisions + file validation + private storage + download | FR-EVD-01…05 | AT-FILES-*, E2E-6 |
| 2.9 | **Done 2026-12-22** (assignees see an assignment once started; reopening a closed one is refused if it would overlap; analysts see a banner, assignees a field-limited form; login and "/" send auditees to My assignments; E2E-2 runs at Gate G2): Assignments: model, overlap, state machine, events, auditee gate, My assignments, assignments page | FR-ASG-01…10 | AT-WF-*, E2E-2 |
| 2.10 | **Done 2026-12-22** (one row per assessable requirement the caller may view, with its section, links and review flag; formulas neutralised; Export CSV on the audit page): Audit CSV export | FR-CMP-11 | AT-CMP-EXPORT |

**Gate G2 passed 2026-12-22** (see CHANGELOG).

### Phase 3 — Assets, risk, analytics (S6–S7)
| WBS | Slice | Key requirements | Tests |
|---|---|---|---|
| 3.1 | **Done 2026-12-23** (objective values in the configured display scale; recovery objectives entered in hours): Assets: hierarchy, cycle check, objectives + inheritance, DRO, display scale | FR-AST-01…05 | AT-AST-* |
| 3.2 | **Done 2026-12-23** (levels computed on save, checked against the 30-row LG-20 fixture shared with the browser preview): RiskAssessment, RiskScenario, level computation, warning, matrix endpoint, CSV | FR-RSK-01…05 | AT-RSK-* |
| 3.3 | **Done 2026-12-23** (E2E-4 green): Risk assessment page (heatmaps, click-filter, legend) + scenario editor (live preview) | FR-UI-04 | AT-FE-RISKPREVIEW, E2E-4 |
| 3.4 | **Done 2026-12-23** (threat screens shipped with the Phase 2 catalog): Scenario gap → control; vulnerabilities; threats screens | FR-RSK-06/07 | AT-RSK-GAP2CTL, AT-RSK-VULN |
| 3.5 | **Done 2026-12-23** (every card links to its filtered list; numbers asserted for an analyst and a reader): Analytics endpoint + dashboard with drill-down links | FR-RPT-01/02 | AT-RPT-SCOPED-NUMBERS |
| 3.6 | **Done 2026-12-23** (E2E-1 green; first run step 3 loads demo data): `seed_demo --reset` complete + demo-data endpoint + first-run wizard | FR-PLT-10 | AT-SEED-IDEMPOTENT, E2E-1 |
| 3.7 | **Done 2026-12-23** (axe WCAG 2.1 AA: 0 violations on 20 screens, light and dark, in CI; the new pages and the lists spot-checked at 360 and 768 px, which found and fixed a sideways scroll on every list): a11y pass (light/dark), responsive pass, empty/loading/error states audit | NFR-A11Y-01/02, NFR-UX-* | AT-A11Y-AXE |
| 3.8 | **Done 2026-12-23** except the project LICENSE, which is the owner’s decision (NOTICE.md written; README rewritten): DoD checklist, README timing run, NOTICE/LICENSE | SC-01, SC-16 | UAT-OPS-01 |

**Gate G3 passed 2026-12-23** (see CHANGELOG). LICENSE (Apache-2.0) and the clean-host timing run were done on 2026-12-24.

### Acceptance
| WBS | Task | Output |
|---|---|---|
| 4.1 | UAT environment = compose + seeded demo on a clean host | UAT env. **Dry run done 2026-12-23**: `make uat` builds a fresh, separate stack (`triouat`, :9443). **Clean-clone timing run 2026-12-24: 65 s** from `git clone` to demo data (UAT-OPS-01, [uat/r1-signoff.md](uat/r1-signoff.md) §3). |
| 4.2 | Execute 10-UAT-Test-Cases with persona testers | UAT log. **Dry run done 2026-12-23**: all 132 cases scripted; 130 pass, 2 manual (OPS-01 clean-host timing, A11Y-02 screen reader) — [uat/uat-log.md](uat/uat-log.md). The human run is the owner's, with [uat/tester-pack.md](uat/tester-pack.md) (2026-12-24). |
| 4.3 | Triage, fix, regress | Defect log. **Dry run done 2026-12-23**: 18 defects found and fixed with regression tests, 5 doc corrections — [uat/defects.md](uat/defects.md). |
| 4.4 | Sign-off meeting against 07 SC-01…SC-18 | Signed acceptance (owner). **Prepared 2026-12-24**: [uat/r1-signoff.md](uat/r1-signoff.md), SC-01…SC-17 pass, SC-18 waits on the tester pack; signature pending. |

## 4. Dependencies (critical path)

```mermaid
flowchart LR
  R[1.4 Resolver + oracle] --> CRUD[1.8 Generic CRUD]
  R --> AUTH[1.5 Auth]
  AUTH --> BFF[1.6 BFF + proxy]
  BFF --> SHELL[1.7 Shell]
  CRUD --> LIB[2.1 Libraries]
  LIB --> CA[2.3 Audits]
  CA --> RA[2.4 RA rules + metrics]
  RA --> ASG[2.9 Assignments]
  RA --> GAP[2.7 Gap→control]
  CTL[2.6 Controls] --> GAP
  LIB --> RSK[3.2 Risk]
  AST[3.1 Assets] --> RSK
  RSK --> HM[3.3 Heatmaps]
  ASG & GAP & EVD[2.8 Evidence] & HM --> ANA[3.5 Analytics]
  ANA --> SEED[3.6 Seed + wizard] --> G3((G3))
```

The resolver (1.4) is the single most important item: everything else depends on it, and it is where a defect is most costly.

## 5. Branching, commits, CI

- Trunk-based; short-lived feature branches per slice; conventional commits (`feat:`, `fix:`, `test:`, `docs:`).
- CI order (§14): lint → type-check (mypy, svelte-check) → backend tests on Postgres → frontend unit → build images → E2E → a11y → dependency audit → gitleaks → `makemigrations --check` → spectacular validate → RoleAssignment grep.
- Never commit `.env`, tokens or uploads.

## 6. RACI

| Activity | Product owner | Tech lead / supervising dev | AI coding agent | QA / UAT testers |
|---|---|---|---|---|
| Resolve open questions | **A** | R | C | I |
| ADRs | I | **A** | R | I |
| Implementation per slice | I | A | **R** | I |
| Automated tests | I | A | **R** | C |
| Phase gate review | A | **R** | C | C |
| UAT execution | A | C | I | **R** |
| R1 sign-off | **A/R** | C | I | C |

## 7. Agent operating rules (summary of §18, enforced in review)

1. Inspect first; stop if in the source repo. 2. Vertical slices. 3. Test before claiming; paste outputs. 4. No mocks in product. 5. One authorization path. 6. Server computes truth. 7. Small conventional commits. 8. Two failed attempts → OPEN_QUESTIONS, move on. 9. No scope creep. 10. Honest phase report.

## 8. Phase report template (`docs/CHANGELOG.md`)

```
## Phase N — <name> — <date>
Done: …
Not done: …
Known defects: …
Test results: <paste command + summary output>
Gate checks: G N.1 … pass/fail with evidence link
Next step: …
```
