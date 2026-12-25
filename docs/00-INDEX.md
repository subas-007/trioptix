# Trioptix GRC Platform — Engineering Artifact Pack (pre-development)

| Item | Value |
|---|---|
| Product | Self-hosted, API-first GRC platform named **Trioptix** (confirmed, OQ-01 resolved) |
| Source of truth | `# Complete Build Specification Self.txt` (the "Spec"), sections cited as **§n.n** |
| Pack version | 0.1 (baseline for R1) |
| Date | 2026-12-21 |
| Status | Draft for review. No code written yet. OQ-01, OQ-03, OQ-04 resolved 2026-12-21; UI mockups (menu structure + "Clear Blue" palette) approved 2026-12-21 (OQ-20). OQ-02 resolved 2026-12-21 (ADR-0001). Phase 0 complete except PO review of the demo library (OQ-11, non-blocking); see [CHANGELOG](CHANGELOG.md). |

## How to read this pack

| # | Artifact | Purpose | Who signs off |
|---|---|---|---|
| 01 | [Software Requirements Specification](01-SRS.md) | Numbered functional (FR) and non-functional (NFR) requirements derived from the Spec | Product owner |
| 02 | [Feature Catalog & Traceability Matrix](02-Features-and-Traceability.md) | Features → requirements → Spec section → design → tests → UAT. Shows how the application aligns with each feature | Product owner, QA lead |
| 03 | [Architecture & Design](03-Architecture.md) | Context, containers, components, sequences, deployment | Tech lead |
| 04 | [Data Flow Diagrams](04-DFD.md) | DFD level 0, 1 and level-2 for the critical processes | Tech lead, security |
| 05 | [Logic Gates & Decision Tables](05-Logic-Gates.md) | Every business/security rule expressed as boolean gates, truth tables and state machines; these become unit tests 1:1 | Tech lead, QA |
| 06 | [Data Model (ERD)](06-Data-Model.md) | Entity relationships, scoping, invariants | Tech lead |
| 07 | [Success Criteria](07-Success-Criteria.md) | Measurable criteria per phase and for R1 acceptance, KPIs | Product owner |
| 08 | [Development Plan](08-Development-Plan.md) | WBS, phases, sprints, milestones, dependencies, gates, RACI | Delivery lead |
| 09 | [Test Strategy & Plan](09-Test-Strategy.md) | Test levels, environments, entry/exit, coverage gates, defect policy | QA lead |
| 10 | [UAT Test Cases](10-UAT-Test-Cases.md) | Business-facing acceptance scripts per persona | Business users |
| 11 | [Risks & Open Questions](11-Risks-and-Open-Questions.md) | Project risk register + Spec ambiguities that need a decision before or during Phase 1 | Product owner |
| 12 | [UI Design Baseline](12-UI-Design-Baseline.md) | Approved sidebar structure and colour palette | Product owner |
| 13 | [Release 2 plan](13-R2-Plan.md) | Scope and exit gate per R2 area (spec §1.4), in build order | Tech lead |
| 14 | [Release 3 plan](14-R3-Plan.md) | Scope and exit gate per R3 area (spec §1.4), in build order | Tech lead |
| 15 | [After release 3](15-Hardening-Plan.md) | Gaps, production readiness and security pass (P1–P3), in build order | Tech lead |
| 16 | [Operations](16-Operations.md) | Going live, certificates, load balancer, backups, upgrades, monitoring | Operator |
| 17 | [Security review](17-Security-Review.md) | Findings per area, with severity and the fix or accepted risk (P3-2) | Tech lead, security |
| — | [UAT dry-run log](uat/uat-log.md) · [defects](uat/defects.md) | Automated run of 10 (`make uat`): per-case method, evidence, result; defects found and fixed | QA lead, product owner |
| — | [ADRs](decisions/) | Decisions already taken where the Spec is silent | Tech lead |

## ID conventions used across the pack

| Prefix | Meaning | Example |
|---|---|---|
| `FR-<AREA>-nn` | Functional requirement | `FR-IAM-07` |
| `NFR-<CAT>-nn` | Non-functional requirement | `NFR-SEC-03` |
| `F-nn` | Feature (user-visible capability) | `F-12 Assignment workflow` |
| `LG-nn` | Logic gate / decision table | `LG-04 Auditee edit gate` |
| `SC-nn` | Success criterion | `SC-07` |
| `UAT-<AREA>-nn` | UAT case | `UAT-CMP-05` |
| `AT-…` | Automated test suite (pytest / vitest / playwright) | `AT-IAM-ORACLE` |
| `OQ-nn` | Open question | `OQ-03` |
| `ADR-nnnn` | Architecture decision record | `ADR-0002` |

## Release scope reminder (§1.4)

**R1** is planned in detail here. R2/R3 items appear in the requirement list marked *Deferred*; R2 is planned in [13-R2-Plan](13-R2-Plan.md) and R3 in [14-R3-Plan](14-R3-Plan.md) (2026-12-24).
