# Release 1 — acceptance and sign-off (WBS 4.4)

Prepared 2026-12-24 against [07-Success-Criteria](../07-Success-Criteria.md) SC-01…SC-18, on `main`
at the merge of releases 2 and 3 (`72efeca`) plus the sign-off changes. Releases 2 and 3 were
built after Gate G3 at the product owner's request; every check below was run on the code that
includes them.

**Status: accepted by the product owner (subas-007) on 2026-12-24.** The human tester pack run
(WBS 4.2) and the screen reader session were waived by the owner; acceptance rests on the
automated evidence below. The demo library was approved with five added texts (§2).

## 1. Success criteria

| ID | Criterion | Evidence | Result |
|---|---|---|---|
| SC-01 | Clean clone → running with demo data ≤ 15 min | §3: fresh clone from GitHub, app images built with no layer cache, README steps → **65 s** | Pass |
| SC-02 | Every R1 MUST requirement has a passing test or UAT case | [02-Features-and-Traceability](../02-Features-and-Traceability.md); UAT dry run 130/132 automated pass, 2 manual (§2) | Pass |
| SC-03 | Authorization correctness | `backend/iam/tests/test_access_oracle.py` (randomized worlds) and `test_role_matrix.py` (role × model × verb × scope): green | Pass |
| SC-04 | Single access path | CI step `scripts/check_single_access_path.sh` (repo hygiene): green on PR #3 and #4 | Pass |
| SC-05 | Workflow correctness (30 transition cells) | `backend/core/tests/test_assignments.py` (every transition cell, auditee gate, `missing` list) | Pass |
| SC-06 | Computation correctness | Matrix, quadrant and metrics fixtures in pytest; shared fixtures in vitest (frontend preview = backend) | Pass |
| SC-07 | Honest dashboard | `test_analytics`, `test_seed_analytics.py` (pinned per persona); UAT-RPT-01…03 | Pass |
| SC-08 | File security | Evidence upload/download tests (polyglot, SVG, HTML, oversize, 404, headers); UAT-EVD-03/04/06/07 | Pass |
| SC-09 | API contract | `spectacular --validate --fail-on-warn` in CI: green | Pass |
| SC-10 | Coverage ≥ 85 % on `iam/`, `core/`; ≥ 75 % overall | pytest --cov, 2026-12-24 (613 tests): `core/` 97.8 %, `iam/` 93.4 %, overall 95 % (7211 statements, 377 missed) | Pass |
| SC-11 | Accessibility | axe suite light + dark: 0 violations on 20 screens; keyboard-only flows (UAT-A11Y-01). Screen reader (UAT-A11Y-02): waived by the owner, not performed (§2) | Pass (automated) |
| SC-12 | Responsive 360 / 768 / 1280 | UAT-A11Y-04: no overflow at 360, 768 and 1280 px; sidebar in a drawer below 1024 px | Pass |
| SC-13 | Security hygiene | pip-audit and pnpm audit: 0 findings; gitleaks clean (all 50+ commits); DEBUG off in images; startup refuses a missing secret key. CI green on PR #3 and #4 | Pass |
| SC-14 | Persistence | §3: data present after `docker compose restart`; UAT-OPS-03 pass | Pass |
| SC-15 | UX states | UAT-UI-08 pass; NFR-UX-01 checklist in the UI review | Pass |
| SC-16 | Licensing | `LICENSE` = Apache-2.0 (canonical text); NOTICE.md lists every bundled framework with its source and terms, and every third-party licence; no source branding (repo hygiene) | Pass |
| SC-17 | Honest reporting | [11-Risks-and-Open-Questions](../11-Risks-and-Open-Questions.md) (OQ-01…25), CHANGELOG per phase and release | Pass |
| SC-18 | UAT sign-off by business users | Automated: all Critical/High cases pass; 0 open Sev-1/2 ([defects.md](defects.md), 18 fixed). Signed by the product owner (§4). The human run of [tester-pack.md](tester-pack.md) was **waived by the owner**, not performed | Pass (human run waived) |

## 2. Product owner items (decided 2026-12-24)

| Item | Decision | Where |
|---|---|---|
| Business acceptance (WBS 4.2, SC-18) | **Waived**: accepted on the automated UAT (132 cases) without the human run | [tester-pack.md](tester-pack.md) |
| Screen reader (UAT-A11Y-02) | **Waived**, with the pack | [tester-pack.md](tester-pack.md) |
| Demo library content (OQ-11) | **Approved**, with descriptions added to RC-MFA, RC-ARV and T-CRED and typical evidence to RC-MFA, RC-ARV, ACC-1 and ACC-2 (library version 2) | `backend/library/demo/demo-security-baseline.yaml` |

The tester pack stays in the repository: a later human run logs failures in
[defects.md](defects.md), fixed with a test as usual. A waived check is not evidence: if a release
needs a screen-reader claim, session 7 has to be run first.

## 3. Clean-clone timing run (UAT-OPS-01, SC-01, SC-14)

Run 2026-12-24 on the development PC (Windows 11, Docker Desktop). `make` is not installed there,
so the Makefile's `env` and `up` recipes were run as written. To come as close as possible to a
clean machine, the app images were built with `--no-cache --pull`; the base images were already
on disk, so their first download (about 0.5 GB) is not in the time. Over a 50 Mbit/s line that
adds roughly 1–2 minutes.

```
[0s]  git clone https://github.com/subas-007/trioptix.git      (72efeca)
[3s]  .env created with random secrets                          (make env)
[39s] images built, no layer cache
[62s] stack healthy; GET /login -> 200                           (make up)
[63s] first run: administrator created                           (README step 1)
[63s] domain created                                             (README step 2)
[65s] demo data loaded: 2 domains, 5 users, 2 audits, 12 controls, 8 evidences,
      8 assets, 8 risk scenarios, 6 vendors, ...                (README step 3)
[77s] docker compose restart: domains still listed               (persistence)
```

The perimeter step of the script sent the root folder by mistake (a parsing bug in the test
script, not the app) and got the expected 400; creating a perimeter in a new domain was then
checked separately: 201.

Not covered by this run: a developer who did not build the app (SC-01 asks for one). The README
was followed literally, with nothing from outside it.

## 4. Signature

| | Name | Decision (accept / accept with remarks / reject) | Date |
|---|---|---|---|
| Product owner | subas-007 | Accept | 2026-12-24 |
