# UAT dry run — defect log (WBS 4.3)

Defects found while automating [docs/10](../10-UAT-Test-Cases.md) as a dry run (`make uat`), before the persona testers' run. Every one is fixed, with a test that would catch it again. The run's per-case results are in [uat-log.md](uat-log.md).

Severity: **H** = wrong data or a module rule not enforced; **M** = a feature incomplete or misleading, or an accessibility fault; **L** = polish.

| ID | Found by | Defect | Sev | Fix and regression test |
|---|---|---|---|---|
| D-01 | UAT-LIB-01 | Counts were not pluralised: "1 matrices", "Results of 1 requirements", "1 scenarios are not rated yet." | L | Plural variants (Paraglide) for both sentences; the library's objects read "Requirements 16 · Controls 10 · Threats 6 · Matrices 1". `tests/messages.test.ts` |
| D-02 | UAT-ORG-02 | A second top-level domain with the same name returned **500**: the sibling check ran only when a parent was sent. "acme" beside "Acme" was accepted. | H | The check uses the root when no parent is sent and ignores case: 400 on `name`. A new exception handler turns any unique-constraint error that validation misses into **409**, never 500. `iam/tests/test_api_gates.py` |
| D-03 | UAT-ORG-03, UI-04 | Breadcrumbs did not show the domain path: "Domains / Payroll"; a requirement showed "Audits / audit / requirement". | M | A shared `domainTrail()` builds the path from the API, stopping at a domain the user cannot view: Domains › Finance › Payroll; Domain › Audit › Requirement. |
| D-04 | UAT-RBAC-05 | Creating in a domain the user cannot see answered 400 "Object not found…" on `folder`, not the create gate's 403 (FR-IAM-14). | M | The create gate checks a payload folder before validation; out of scope, unknown and malformed all get the same 403, so existence does not leak. Role-matrix oracle and gate tests; docs/05 LG-06 and docs/api.md state the order. |
| D-05 | UAT-PLT-05 | Feature flags were stored but not enforced: with risk switched off, its menu and API still worked (FR-PLT-04). | H | The base viewset checks the module's flag first (403 "This module is disabled."); the compliance, risk, assets, vulnerabilities and evidence viewsets name their flag; the sidebar hides a switched-off module. `core/tests/test_platform.py`, `tests/nav.test.ts` |
| D-06 | UAT-PLT-02 | The audit log page had no actor or object filter, though the API has both (FR-PLT-02). | M | User and Object filters in the page toolbar; a filter with no match says so. |
| D-07 | UAT-UI-06 | Lists had no page-size control. | L | Rows per page (25/50/100/200) in the shared list footer; a size set in the URL is kept. |
| D-08 | UAT-UI-01 | A reader's sidebar showed Users: every role holds `view_user` for the owner pickers (ADR-0008). | M | The Users item also needs `view_usergroup`; LG-23 updated. `tests/nav.test.ts` |
| D-09 | UAT-UI-06 | Searching controls for "MFA" found nothing: the control is "Multi-factor authentication" (from RC-MFA). | L | Control search also matches the reference control's ref_id and name. `core/tests/test_controls.py` |
| D-10 | UAT-UI-08 | A list emptied by a search offered no way back. | L | The filtered empty state has a Clear filters button (search and every filter). |
| D-11 | UAT-UI-08 | With the API down, every page redirected to Sign in, as if the user had been signed out. | M | The session hook keeps the session; a real 401 still signs out. `tests/hooks.test.ts` |
| D-12 | UAT-CMP-05, CMP-11 | **Saving implementation groups twice deselected requirements.** After a save the form reset showed every box unticked while the page kept the saved list, so the next save sent `[]`. | H | No form reset after that save. UAT-CMP-05 checks the boxes after each save and the stored groups. |
| D-13 | UAT-UI-08 | With the API down the page showed SvelteKit's bare fallback (message only, no Retry): a 503 raised in the hook skips `+error.svelte`. | M | The hook flags the outage; the `(app)` layout raises the 503, so the error page renders with Retry. `tests/hooks.test.ts` |
| D-14 | UAT-CTL-06 | A control's page did not list the risk scenarios using it. | M | `control` filter on `/risk-scenarios/` (existing or additional); a "Risk scenarios using this control" table. Related tables carry their module's flag and are left out while it is off. `core/tests/test_risk.py` |
| D-15 | UAT-CTL-01 | Choosing a reference control did not prefill the form; the values arrived only after Save. | L | Picking one fills the empty Name, Category and CSF function, still editable; the server-side fill stays for API callers. |
| D-16 | UAT-EVD-04 | A DOS/PE stub was accepted as evidence: libmagic calls `MZ` + padding `text/plain`. It was served only as an attachment (nosniff, sandbox CSP). | L | Executable headers (PE/DOS, ELF, Mach-O) are refused before libmagic is asked. `core/tests/test_evidence.py` |
| D-17 | UAT-RSK-08 | **Dialog fields shared ids with the page form behind them** (`f-name`, `f-owner`): on a risk scenario, the gap dialog's labels pointed at the scenario's own fields, so its Name and Owners had no accessible name. | M | Every field component's id includes `$props.id()`, unique per instance and stable across SSR and hydration. UAT-RSK-08, CTL-08 |
| D-18 | UAT-RPT-04 | Choosing a domain on the dashboard did not recompute it until a reload: the layout read the domain from the cookie only, and a cookie does not rerun a load. | M | The layout takes `?folder=` (set by the switcher) first, then the cookie. `tests/app-layout.test.ts` |

## Documentation corrections

| ID | Where | Correction |
|---|---|---|
| DOC-01 | docs/10 UAT-LIB-01 | The demo library is listed as *Built-in*, not *Bundled*. |
| DOC-02 | docs/10 UAT-RSK-01 | The demo manager holds Corp IT only: the case uses *Office network*, not *Production cluster* (Cloud Platform). |
| DOC-03 | docs/09, docs/10 M | `analytics_expected.json` was named but did not exist. It is now pinned by `core/tests/test_seed_analytics.py`, and UAT-RPT-01/02 read it. |
| DOC-04 | docs/10 UAT-AST-05 | 1-4 is the default display scale; the case switches to another scale (FIPS-199) and back. |
| DOC-05 | docs/10 UAT-ONB-03 | The demo-data button lives on the first-run demo step (`/first-run?step=3`, administrators). |
