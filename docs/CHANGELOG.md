# Changelog

## Form customizer, assistant time limit, Administration menu, guide cover — 2027-01-02

- Form customizer: saving failed on Assets ("obj_confidentiality: not a field of this form") and
  on Applied controls ("cost_build …"). Those forms show each key of a JSON field (an asset's
  objectives and recovery objectives, a control's costs) as a field of its own; the customizer now
  stores them under their path (`security_objectives.privacy`), the API accepts a key of one of the
  module's JSON fields and enforces Required and the rule on it, and the form applies the entry.
- Form customizer: after a save the page switched to Assets, so the next save posted the Assets
  form. The save now keeps the module you are editing. All 13 modules save and revert.
- Assistant: the web server stopped any request after 30 seconds, which a question with a few
  look-ups easily passes. It now allows 300 seconds (`GUNICORN_TIMEOUT`), runs 4 threads per
  worker (`GUNICORN_THREADS`) so a long answer doesn't hold up other pages, and keeps idle
  connections for 150 seconds (`GUNICORN_KEEPALIVE`), longer than the frontend and Caddy keep
  theirs. An answer stops after 240 seconds with "That question took too long to answer".
- Menu: Administration holds every page an administrator configures, in three sections:
  Organisation (Domains, Perimeters, Labels), Users & access (Users, User groups, Teams,
  Invitations, Role assignments, Roles) and System (Sign-in & SSO, General settings, Feature
  flags, Form customizer, Assistant settings, API integrations, Webhooks, Audit log). API
  integrations moved there from Security operations; the system pages were reachable only through
  Settings. Settings in the account menu is unchanged.
- Demo data: reloading it failed ("This conflicts with an existing object") when someone had added
  a business impact analysis or an EBIOS study in a demo domain, and whenever the person reloading
  was signed in as a demo account (the reset deleted them while logging it). Both are fixed; the
  person reloading keeps their account.
- First run: a failed step (domain, demo data) now shows its error on that step; it used to fall
  back to step 1, "This instance already has an administrator".
- User guide: a standard cover (the wordmark top left without the screenshot frame, the title in
  the upper third, version and date at the foot), and the menu pages and paths updated.
- Backend tests on Windows: run from Git Bash, they hung on the first file upload, because
  python-magic loaded Git's own `msys-magic-1.dll`. The tests now leave Git's folders out of the
  search, so without a libmagic they fail at once. `backend/scripts/test-in-docker.sh` runs the
  whole suite on Linux with libmagic, as CI does (990 passed).

## Dashboard: the critique's "worth fixing" items — 2027-01-02

- Tiles are for news: a count at 0 leaves the grid for one quiet "At zero:" line (still linked).
  When every count is 0 the page says "Nothing needs your attention in the domains you can see."
  On a phone each tile keeps a dot in its tone.
- Heatmap: only a cell with scenarios wears its level's colour, with a larger count; an empty cell
  is the plain surface with its level named small (also on the risk assessment page).
- Audit status, risk treatment and control status counts open their lists, filtered.
  Requirement results links to the audits.
- "Risks above tolerance" says what tolerance means while Field help is on.
- The executive overview hint no longer assumes a mouse.
- Retry (everywhere) says "Retrying…" while it runs, and "Still unavailable (last tried at …)"
  when the failure comes back, which screen readers announce.
- On a phone the theme choice moves into the account menu, so the top bar stays on one row.
- Charts: other rated risks and vendor tiers are grey (`--chart-context`, `--chart-faint` for not
  rated) instead of a blue close to the logo's. Vulnerability severities keep their one red ramp:
  the chips' green-amber-orange-red was tried and fails colour-blind checks as a stack (DESIGN.md).
- Requirement results cannot yet open a filtered list of requirements: there is no such list page.

## Dashboard critique fixes — 2027-01-02

From a second design critique of the dashboard (26 of 40); the owner chose its two "fix first"
problems.

- The risk trend stacks "Above tolerance" first, from zero, so its red line is the count of risks
  above tolerance; before, it sat on top of the other rated risks and showed the total. The legend
  now reads most severe first, as the description and the table do.
- Choosing a period for the risk trend keeps the page where it was and keeps focus on the link.
  The link used `data-sveltekit-noscroll`, which SvelteKit 3 replaced with
  `data-sveltekit-reset="false"`; the old attribute was ignored, so the page jumped to the top.

## Dashboard polish — 2027-01-02

A final quality pass on the dashboard after the fixes below.

- Tiles lose their coloured side stripe (the icon keeps the tone) and sit two to a row on a phone.
- Count bars are neutral grey and show only the statuses that have items; the rest are named on
  one line ("None: …"). Risk treatment is hidden while there are no risks.
- Audit statuses use the status badge, as on the lists. "View all" links are hidden at zero.
- Empty states say "in the domains you can see" to people who cannot add audits or risks, and
  their headings sit one level under the card's.
- Empty heatmap cells show a dash instead of a bold 0. The heatmap scrolls from the keyboard only
  when it overflows.
- The requirement progress ring is gone: the percentage already says it.
- The period picker sits inside the risk-trend card it changes, and dims the chart while it loads.
  The chart/table switch always reads "Table" and shows when it is on. The trend's date labels no
  longer overlap.
- If the executive overview or the metrics fail to load, the dashboard says so where they would be.
- The top bar lines up with the page content on wide screens.

## Dashboard design fixes — 2027-01-02

From a design critique of the dashboard (Impeccable skill, 26 of 40); the owner chose its seven
"fix first" problems. The product description and design system it measures against are in
`PRODUCT.md` and `DESIGN.md`.

**Changed**
- **One reading order:** what needs attention, then requirement results and audits, then risks and
  controls; the executive overview's charts moved to the bottom.
- **"High risks" is now "Risks above tolerance"** (tile, card, list filter and risk trend), in a
  status colour instead of the "high" severity colour: it counts risks above their tolerance, and
  one of them may be Critical.
- **Requirement results use the status colours** of the result badges (compliant green, partly
  amber, non-compliant red) instead of the risk severity colours.
- **The dashboard follows the person:** an auditee who opens it goes to their assignments; tiles
  and sections show only what the user may view; "My open assignments" comes first while there
  are any.

**Added**
- **Heatmap cells open their scenarios:** `/risk-scenarios?cell=<matrix>:<probability>:<impact>`,
  shown as a "Heatmap cell" chip; the API filter `cell` on risk scenarios.
- **Phones:** the heatmap becomes the list of its cells with scenarios, most severe first, and
  recent audits are stacked rows, so nothing is cut off.

**Removed**
- The "Overdue controls" card at the bottom, a copy of its tile (the tile opens the same list).
  The "Risks above tolerance" card stays: UAT-RPT-06 checks it.

## Installation package — 2026-12-31

On the owner's request (2026-12-31: "make a complete package of this application where users can
install and use it as per their requirements"). Branch `release-bundle`.

**Added**
- **An installation package** (`packaging/`): `trioptix-<version>.tar.gz` and `.zip`, with the app
  images built in, so installing needs only Docker. An `-offline` variant also carries PostgreSQL and
  Caddy, for servers without internet access.
- **An installer** for Linux and macOS (`install.sh`) and Windows (`install.ps1`). It asks how people
  reach Trioptix: this computer only, the office network, a public host name with a Let's Encrypt
  certificate, your own certificate, or behind a load balancer. It also asks about demo data and
  mail. Then it writes `.env` with new random secrets (an `INTEGRATIONS_KEY` among them), starts the
  stack and creates the first administrator without writing the password to `.env`. All of it also
  works without questions, from options, for automated installs.
- **A management command** (`trioptix`, `trioptix.ps1`): start, stop, status, logs, the production
  check, backup and restore (encrypted with a passphrase), upgrade (backs up first), a new password
  for a locked-out account, and uninstall.
- **`INSTALL.md`**, the administrator's guide in the package: requirements, choosing a mode, first
  sign-in, backups, upgrades, settings, troubleshooting (trusting the local certificate among them).

**Fixed**
- **A server set up with only its public name in `ALLOWED_HOSTS` never became healthy:** the API's
  own health check calls it as `127.0.0.1`. `docs/16-Operations.md` said to list only the public
  name and `backend`; it now keeps `localhost` and `127.0.0.1` too, and so do the installers.

## Offensive security test (P5) — 2026-12-29

On the owner's request (2026-12-29): attack the application as an outsider and as an insider, with
static and dynamic testing, and fix what is found. Branch `p-hardening`. Method, attacks and results:
[17-Security-Review.md](17-Security-Review.md#offensive-test-p5).

**Fixed**
- **SR-08 (medium): password spraying.** Sign-in now also limits failures from one address over all
  accounts (`LOGIN_MAX_FAILURES_PER_CLIENT`, 30), and on one account from all addresses
  (`LOGIN_MAX_FAILURES_PER_ACCOUNT`, 20), in the same 15 minutes. Unknown emails count the same.
  Wrong current passwords in `change-password` count against the account.
- **SR-09: the third-party overview answered visitors** who were not signed in (zeros only). It now
  requires a sign-in. A new test calls every route as a visitor and fails on any answer that is not a
  refusal.
- **SR-10: the API schema** needs a token.
- **SR-11: CI actions** are pinned to commits, not tags.

**Accepted** (with reasons in the review): the readiness check stays public (SR-12), the user
directory is visible to signed-in users (SR-13), the account limit can lock an account's password
sign-in for 15 minutes (SR-14), and administrators see the internal address an SSRF refusal names
(SR-15).

## English only; encrypted backups — 2026-12-29

On the owner's request (2026-12-29: "remove French and add backup encryption"). Branch `p-hardening`.

**Done**
- **French removed.** The interface is English only:
  - one locale, and no `messages/fr.json`;
  - no language choice in the account menu or in Preferences, and no default language in General
    settings;
  - the web app sends the API no language.
  
  The API has no `lang` preference and no `default_language` setting (`400` if one is sent), and
  migrations remove the saved values. Library translations still load and are kept, but the API
  shows the library's own text.
- **Encrypted backups.** Encryption is on when `BACKUP_PASSPHRASE` or `BACKUP_PASSPHRASE_FILE` is
  set:
  - `make backup` writes `db.dump.enc` and `attachments.tar.gz.enc`, encrypted inside the backend
    container as they are written: AES-256-GCM in authenticated 64 KiB chunks, with a key derived
    by scrypt (N = 2¹⁷);
  - `make restore` decrypts both files in full as a check before it stops anything, so a wrong
    passphrase or a changed file changes nothing;
  - without a passphrase, backups are written as before, and the script says they are not encrypted.

**Decided**
- Encryption runs in the backend container with `cryptography`, which is already a dependency.
  The host needs no new tool, and the passphrase never appears on a command line.
- `manifest.json` stays readable: it holds only the version and the migrations, which the restore
  checks before decrypting.
- The passphrase is not in `.env.example`. A passphrase kept beside the server would not protect a
  copy taken from it.
- SR-07 in the security review is now fixed.

**Checks**
- backend: 982 passed (20 new tests). No migration changes are pending, the OpenAPI schema is
  valid, and mypy, ruff and bandit are clean.
  - Encryption: round trips at every chunk boundary; a wrong or short passphrase; a changed byte
    anywhere; chunks reordered, added or cut; a plain file; the passphrase required.
  - English only: no `lang` preference, the migration drops a saved one, no `default_language`
    setting, and library translations are kept but not shown.
- frontend: an English-only unit test (one locale, one message file, nothing empty).
  - E2E flow 16 and UAT-UI-09 check that the account menu offers no language.
- `make test-backup`: the plain and the encrypted round trips both pass (168 tables, 9 files).
  - Without the passphrase, or with a wrong one, the restore is refused and the stack keeps working.
  - A short passphrase is refused.
- Browser run on a fresh stack: UAT 131 passed and 2 skipped, E2E 39 passed. The account menu,
  Preferences and General settings were also checked on screen.

## P1–P3 Gaps, production readiness, security pass — 2026-12-25

Plan: [15-Hardening-Plan](15-Hardening-Plan.md). Branch `p-hardening`. API: [api.md §3r, §3s](api.md).
Operations: [16-Operations](16-Operations.md). Security review: [17-Security-Review](17-Security-Review.md).

**Done**
- **P1-1 Risk assessment reviews** (Spec §6.9). These work like audit reviews: each reviewer
  validates or asks for changes with a note. An edit to the risk assessment or its scenarios makes
  the live reviews out of date. `done` waits until every named reviewer has validated. The audit
  page's reviews panel and verdict dialog are now shared components, used by both pages.
- **P1-2 Enclaves** ([ADR-0009](decisions/0009-enclaves.md)). An enclave is a restricted area
  inside a domain: inherited roles see it only as a container, and only roles given on the enclave
  reach its records. Folders gain a Type field and column, and an enclave's page says who sees its
  records. Record forms offer enclaves in their Domain picker.
- **P1-3 Questions in the import kit.** An optional Questions sheet, with one row per choice,
  checked by the same rules as YAML questions.
- **P1-4 Fixes from the browser runs.**
  - The FAIR form checks its ranges before sending, and a refusal keeps what was typed after it.
  - A closed inline drawer always unmounts.
  - E2E flow 4 can be repeated to hunt flakes.
- **P2-1 Backup and restore.**
  - `make backup` writes the database, the evidence files, a manifest and checksums.
  - `make restore` checks the backup and refuses a damaged one, or one from a newer version, before
    changing anything.
  - `make test-backup` (also a CI job) backs up, wipes, restores and compares on its own stack.
- **P2-2 Deployment.**
  - `check --deploy` runs at start and warns about demo data, a weak secret key and similar
    (`trioptix.W001`–`W007`).
  - Caddy's certificates can be internal, from ACME, from files, or off behind a load balancer
    (`CADDY_TRUSTED_PROXIES`). `docker-compose.prod.yml` serves 80/443.
- **P2-3 Monitoring.** `/api/health/ready/`, Prometheus metrics at `/api/health/metrics/`
  (`METRICS_TOKEN`), `X-Request-ID` on every response, and a heartbeat the worker's health check
  reads.
- **P2-4 Load.**
  - `manage.py seed_load --scale N` creates the load data.
  - `scripts/load_test.py` reports p50/p95 against the targets.
  - Query-count tests check that a list page costs the same for 5 rows as for 25. Two N+1 queries
    were found and fixed (risk scenarios, users).
  - CSV exports serialise 500 rows at a time instead of one row at a time. Exporting 10,000
    controls went from 16.7 s to 3.1 s (median). Assets no longer make two queries per row.
- **P3-1 Security scans in CI.**
  - bandit and Trivy now run beside pip-audit, `pnpm audit` and gitleaks, weekly as well as on each
    change.
  - Accepted findings live in `security/accepted-findings.yml`, each with a review date.
  - The images lost their unused pip, setuptools, npm and uv cache.
- **P3-2/P3-3 Security review and fixes.**
  - Outbound requests check the address they connect to, which closes DNS rebinding.
  - The page CSP carries a nonce and allows no inline scripts.
  - Shared address space (100.64.0.0/10) is refused.
  - No critical, high or medium finding is open.

**Decided**
- Only roles inherited from the root manage an enclave's role assignments, groups and folder. This
  is stricter than the plan's first draft, so that a domain manager cannot grant themselves an
  enclave.
- Metrics live at `/api/health/metrics/`, because `/api/metrics/` is the R3-5 custom metrics
  resource. No per-route request counts: with several gunicorn workers each would count only its
  own requests.
- With ACME, Caddy registers without an email (an empty one is refused), and the operator can add one.
- `style-src` keeps `'unsafe-inline'`, because Svelte and the charts set style attributes
  (accepted as SR-05).

**Not done**
- P4, the live checks against a real identity provider, Jira, ServiceNow, Anthropic and Kafka:
  these need the owner's accounts.

**Checks**
- backend: 962 passed (P1–P3 added these tests and more):
  - risk assessment reviews and enclaves, both in the role matrix and the access oracle;
  - import-kit questions;
  - deploy checks W001–W007, readiness, metrics and request ids;
  - load data, plus query counts for 8 lists and 4 exports;
  - DNS rebinding and internal answers refused at connect, including shared address space.
- No migration changes. The OpenAPI schema is valid with `--fail-on-warn`. mypy is clean
  (152 files), and ruff is clean.
- frontend: svelte-check 0/0, eslint and prettier clean, vitest 28 files and 262 tests passed.
  `messages/en.json` was reformatted: layout only, the same content.
- Security scans: pip-audit clean (1 accepted, reviewed by 2027-03-31), bandit with nothing at
  medium or above, `pnpm audit` clean, gitleaks clean, Trivy clean on both images.
- `make test-backup`: 168 tables and 9 files match after back up, wipe and restore. A damaged
  backup and a newer one are refused. The script had never worked before this check:
  - its SQL lost its quotes inside `sh -c`;
  - Git Bash rewrote the in-container paths.
  Both are fixed.
- Load test at scale 1 (10,000 controls, 5,000 evidence, 51,700 requirement assessments), 10 runs
  at 4 at a time: 20 of 20 within target.
  - Lists have p95 of 0.04–0.57 s (target 1 s).
  - Exporting every control has p95 6.1 s, and every evidence record 2.4 s (target 10 s).
- Browser run on a fresh stack:
  - UAT: 129 passed, 2 skipped. UAT-OPS-02 failed once on a fault in its own new check, and passes
    since the fix.
  - E2E: 39 passed.
  - Signing in and opening the dashboards, analytics, lists and settings shows no CSP violation and
    no page error.
  - Flow 4 passed 20 of 20 serially and 30 of 30 at 2 workers.

## R3-7 MCP server, AI assistant, Kafka — 2026-12-25

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3q](api.md).

**Done**
- **MCP server.** `tools/mcp-server`: a separate program on the official MCP Python SDK, over
  stdio or streamable HTTP. It reaches Trioptix with one person's personal access token. Its tools
  are search, get, dashboard, X-ray, create and update an applied control, and link evidence to a
  control. The read tools are marked read-only. The README shows Claude Desktop and Claude Code
  set-ups.
- **AI assistant.** Overview → Assistant answers questions about the records the person may see,
  and links the records it cites. It is off until an administrator switches it on and gives it
  an Anthropic API key in Settings → AI assistant, where they also choose the model and effort.
  The page always says that questions and the records read are sent to the provider.
- **Kafka.** With `KAFKA_BOOTSTRAP_SERVERS` set, every webhook event is also published to a topic
  by the worker, with the webhook's body. The compose profile `kafka` gives a local broker.

**Decided**
- The assistant's loop runs in Trioptix, on the Messages API, not as a hosted agent. Its tools
  must run inside Trioptix under the person's own access rules. A self-hosted install should not
  keep conversations with a hosted service, and nothing is stored here either.
- Two read-only tools only (search and read one record), each the list's own viewset as the asker.
  A record out of scope and a missing record give the same answer. A question takes at most 8
  tool rounds.
- Default model Claude Opus 5.5 at medium effort, with the provider's refusal fallback on the
  models that offer it. The administrator can choose Sonnet 5.5, Haiku 5.5 or Fable 5.2.
- The API key is sealed at rest like the integration secrets and never shown again. Settings are
  for administrators only.
- The MCP server's tool logic imports nothing from MCP, so the backend suite runs it against the
  real API with a real token.
- Kafka publishing is best effort: a broker failure is logged and not retried, as the webhook
  deliveries keep their own retries.

**Checks**
- backend: 881 passed (14 new: an event reaches the topic with the webhook's body, nothing
  without Kafka, a broker failure is not raised; the assistant is off until a key is set, the key
  is sealed and masked, it reads only the asker's scope, a write is refused and changes nothing,
  the request to the model, a refusal and refused conversations, a module switched off; the MCP
  tools against the API with a token: scope for search and get, dashboard and X-ray, writes under
  the same rules, linking evidence, a revoked token). ruff, mypy (145 files) and OpenAPI
  `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 262 unit tests passed (4 new: the
  conversation sent, and error text).
- browser: UAT 131 passed, 2 skipped. E2E 37 passed, with flow23 (the assistant off, switched
  on with a key, the notice; no question is sent). The first run found the assistant's text
  replacing two strings of the auditor pre-read panel (shared `as_` keys), fixed in 484bbee.

## R3-6 Library builder — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3p](api.md).

**Done**
- **Library builder.** Libraries → Library builder: start a library from scratch, or edit a copy
  of a stored one, either as its next version or as a library of its own. The editor covers the
  library's details, the requirement tree (add, move up and down, indent, outdent, remove), the
  reference controls and threats and which requirements use them, implementation groups, and an
  optional 3×3, 4×4 or 5×5 risk matrix to rename.
- **Checks before publishing.** The draft shows the problems the upload would report. Publish is
  allowed once there are none, and stores the draft as the next version. A loaded library is
  then updated from the libraries page, keeping audit results (R2-5).
- **Export.** The draft downloads as the YAML file it would publish.

**Decided**
- Drafts are for administrators only, like uploads: a draft becomes a library everyone can load.
- Publishing goes through the upload's path, so a published draft and the same file uploaded
  can't differ.
- A copy as a new library moves every URN it defines under the new library's key, so it loads
  beside the original without a clash.
- Text left empty is left out of the saved document, as in a file written by hand.

**Checks**
- backend: library drafts 5 passed (a published draft equals the same upload; an invalid draft
  says why and is not stored; a new version keeps audit results through the update; a copy as new
  gets its own URNs and publishes; only administrators). Full suite 867 passed. ruff, mypy (138 files)
  and OpenAPI `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 258 unit tests passed (6 new: the tree
  operations, URNs, the default matrix, and leaving out empty text).
- browser: UAT 131 passed, 2 skipped. E2E 36 passed, flow21 and flow22 included. flow22's first
  run found the editor's run-time error on a new requirement's details (fixed in 90d6b18).

## R3-5 Custom metrics, Power BI feeds — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3o](api.md).

**Done**
- **Custom metrics.** Overview → Metrics: a metric counts the rows of a list, or sums or averages
  one of its number fields, with that list's own filters. The lists are applied controls, risk
  scenarios, findings, incidents, vulnerabilities, assets, evidence, audits, requirement results
  and vendors. A metric has a target and a direction (higher or lower is better) and an optional
  unit, and it covers its domain and the domains under it. Each reader sees the value for what
  they may see. The worker records the value every day, and the metric's page charts that history
  against the target, with a table view.
- **On the dashboard.** The metrics marked for it show as tiles: the value, the target and whether
  it is met, and the change since the start of the history.
- **Power BI feeds.** `/api/feeds/…`: audits, requirement results, applied controls, risk
  scenarios, vendors and the metric history, as flat JSON or CSV. Each is scoped like its list
  and read with a personal access token. Settings → Access tokens lists the addresses and gives
  the Power Query to paste, with the token kept in a parameter.

**Decided**
- A metric runs its list's own viewset and filters, so it can't drift from the list. On the root
  domain it is exactly the list's count with the same query.
- The history is one value a day over the metric's whole domain, so it shows only to those who
  may view that list there. Others see the value for their own scope, without a history.
- Feeds refuse session tokens: a reporting tool gets its own token, which can be revoked on its
  own.
- A metric on a module that is switched off has no value (*Module off*), and its feed answers 403.
- Filters on a related object use the list's search of that object. A saved filter on a related
  object shows its ID until it is chosen again (no label lookup).

**Checks**
- backend: 862 passed (7 new: a metric equals its list under four sets of filters; a reader's
  scope and a subdomain's history; the daily task; sum, average and the target; refused
  definitions and the filter list; feeds with a PAT, refused with a session token or none, scoped,
  flattened and as CSV; the metric history feed). ruff, mypy (136 files) and OpenAPI
  `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 252 unit tests passed (4 new: values,
  the trend, the draft and its payload, and the Power Query).
- browser: UAT 131 passed, 2 skipped. E2E 34 passed; flow21 failed in its own setup (three
  controls with one name, refused as duplicates in a domain) and was fixed with R3-6.

## R3-4 Jira and ServiceNow tickets — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3n](api.md).

**Done**
- **Ticket systems in the API hub.** A new *Ticket systems* card adds a Jira connection (Cloud or
  Data Center, REST API v2) or a ServiceNow connection (Table API). It takes the site's address
  and a project key or a table. Its page has the hub's authentication, headers and TLS settings,
  plus the ticket settings: issue type, done states, and *Set the control to Active when its
  ticket is done*. *Check connection* reads the project or table with those credentials and
  creates nothing.
- **Tickets on controls, findings and incidents.** Their pages have a Tickets panel: choose a
  ticket system, adjust the summary and the description, and *Open ticket*. A link back to the
  record is always added. The panel lists each ticket with its key (a link to it), summary,
  status, when that was read and the last error, and has *Refresh*. The worker reads open
  tickets every 15 minutes.
- Every call goes through the hub's guards: the address check before connecting and on the peer,
  no redirects, the timeout, the response size limit and the encrypted secrets.

**Decided**
- A refused ticket is a `502` with the system's reason. Nothing is created, and the record is
  unchanged. A failed refresh keeps the last known status and shows the error on the ticket.
- Only a ticket opened from an applied control can change anything here, and only with the
  connection's rule. Findings and incidents are never changed by a ticket.
- Opening a ticket needs change on the record, so readers and approvers see tickets but don't
  open them. Ticket connections are set up by administrators, like the rest of the hub.
- Jira is done when its status category is *done*; ServiceNow when the state is one of the done
  states.

**Checks**
- backend: 854 tests passed in the full suite, then the six ticket tests and the iam suite again
  after the connection check was added (363 passed). The ticket tests cover Jira and ServiceNow
  against recorded responses, create and refresh, a refused create (`502`, nothing created, the
  control unchanged), a failed refresh, no connection or a disabled one, the address guard, the
  connection settings, the check, the rule that activates the control, the periodic task, and
  roles. ruff, mypy (129 files) and OpenAPI `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 248 unit tests passed (1 new: the
  ticket settings a save sends).
- browser: UAT 131 passed, 2 skipped; E2E 34 of 34 passed. That includes the new flow20: a Jira
  connection set up and checked in the hub, and a ticket from a control. The stack's own backend
  stands in for Jira, so the address guard refuses it, and the reason shows with no ticket created.

## R3-3 Business impact analysis, EBIOS RM — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3m](api.md).

**Done**
- **Business impact analysis.** Risk → Business impact analyses: an analysis per perimeter,
  on a risk matrix's impact scale. For each primary asset, the impact of an outage is rated at
  each time point (1 h, 4 h, 1 day, 3 days, 1 week, 30 days by default; any list, in hours). The
  maximum tolerable downtime is the last point before the impact reaches the tolerance. The
  analysis then compares it with the asset's RTO, RPO and MTD and marks each objective that is
  longer as a gap. The asset's supporting assets can be listed as dependencies. Ratings can't
  fall over time, and a time point that still carries ratings can't be removed. The XLSX report
  has a summary, the impact over time and the objectives with their gaps.
- **EBIOS RM.** Risk → EBIOS RM studies: a study on a perimeter and a risk matrix, in the
  method's five workshops on one page (its public structure; no guide text copied).
  1. The assets in scope, the audits of the security baseline, and feared events on business
     values with a severity.
  2. Risk origins and their target objectives, with motivation, resources and activity, and
     their pertinence (the rounded-up average).
  3. Stakeholders, with a threat level of (dependency × penetration) ÷ (maturity × trust), an
     optional link to the vendor register, and strategic scenarios. A strategic scenario's
     severity is that of its worst selected feared event.
  4. Operational scenarios through supporting assets, with threats, controls and a likelihood;
     the risk level follows from the matrix.
  5. *Create the risk assessment* makes one risk scenario per selected operational scenario.
     Its current probability is the likelihood, and its impact the strategic scenario's
     severity. It also takes the assets, threats, existing controls and the feared events'
     qualifications, and links back. Running it again updates those scenarios and adds new ones.
     It never deletes one.
  Each part also has its own page, under the study. A part only links to parts of its own study.

**Decided**
- Both live in the Risk module (its feature flag) and are granted like risk assessments
  (administrators, domain managers and analysts change them; approvers and readers view).
- Severities and likelihoods are indexes on the study's own matrix, so they are rated on the
  study page, not in the generic forms. The perimeter and the matrix of an analysis or a study
  can't be changed after it is created.
- The risk origin categories are generic (state-related, organised crime, activist, competitor,
  insider…), and the four-step ratings are Low, Moderate, High, Very high.
- The shared form component takes a per-field options query, so a study's forms only offer the
  study's own feared events, risk origins, stakeholders and strategic scenarios.

**Checks**
- backend: 849 tests passed (16 new: tolerable downtime and gaps against seven hand-computed
  cases, the checks, the XLSX report and roles for BIA; pertinence and threat level, workshop 5's
  scenarios with the study's severity and likelihood, a second run updating them, the checks and
  roles for EBIOS RM); ruff, mypy (126 files), OpenAPI `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 247 unit tests passed (17 new: the time
  point labels, and the registry checks over the eight new resources).
- browser: UAT 131 passed, 2 skipped; E2E 33 of 33 passed. That includes the new flow19: an impact
  analysis rated over time with its tolerable downtime and gap, and an EBIOS study taken to workshop 5.

## R3-2 Quick forms, third-party portal, auditor pre-read — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3l](api.md).

**Done**
- **Quick forms.** Third parties → Questionnaires: a questionnaire is a reusable template (name,
  introduction, the R2-4 question types: single choice, several choices, free text; choices can
  carry a result and a score). From its page, send it to anyone by link. The link is shown once
  and emailed when mail is set up. The person answering needs no account: they can save a draft,
  attach files (at most 20, the evidence upload checks), and submit with their name. Submitting
  computes the result and score and makes the answers read-only.
- **Third-party portal.** From a vendor review, send a questionnaire to the vendor's contact.
  Sending moves a review not started to *questionnaire sent*. Submitted answers move it to
  *under review* and notify the sender and the reviewers. The sent questionnaire's page shows
  the answers, result, score and files. It can be sent back for changes with a message (the
  same link opens again) or withdrawn.
- **Auditor pre-read.** From an audit, *Shared with auditors* makes a read-only link: summary
  metrics, results per section, and the requirements in scope with result, observation, applied
  controls and evidence. Downloading the latest evidence files is an option. Every view and
  download is logged with the visitor's address (the *Log* on each share). The first view
  notifies the person who shared it.
- Links: a random token, stored as a digest, sent in the request body (never in a query string).
  They expire after 1-90 days (14 by default) and can be withdrawn. An unknown, expired or
  withdrawn link answers 404. Calls are limited per visitor and link.
- Two new notification kinds: *questionnaire submitted* and *audit share opened* (with
  in-app and email choices, R3-0).

**Decided**
- Submitting needs every choice question answered; free-text questions may stay empty.
- The questions are copied when a questionnaire is sent, so editing the template later doesn't
  change a form already out.
- The pre-read shows the requirements in scope and the evidence attached to their results, and
  nothing else of the audit (no comments, assignments or history).
- Questionnaires sit in the Third parties menu group.

**Checks**
- backend: 833 tests passed (11 new: forms by link, drafts, files, submit and send back, the
  vendor review steps, expiry and withdrawal, the pre-read's scope, the access log and its
  notification); ruff, mypy, OpenAPI `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 230 unit tests passed.
- browser: UAT 131 passed, 2 skipped; E2E 31 of 31 passed. That includes the new flow18: a form
  answered in a browser without an account, saved as a draft and submitted, and an audit opened
  by link with the view in its log.

## R3-1 Sign-in: two-step sign-in, single sign-on, SCIM — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`. API: [api.md §3k](api.md).

**Done**
- **Two-step sign-in.** Settings → Sign-in security: an authenticator app (QR code, or the key
  typed by hand; TOTP, SHA-1, 6 digits, 30 seconds, a code never accepted twice), security keys
  (WebAuthn: a hardware key or the device's own sign-in) and ten single-use recovery codes, shown
  once with copy and download. Removing a method or making new codes asks for the password.
  At sign-in the password step leads to a code, key or recovery-code page; the step's challenge
  is kept server-side (hashed) for five minutes and allows five wrong codes.
- **Policy** (Settings → Sign-in, administrators): require two-step sign-in for everyone (people
  without one set it up at their next sign-in, then see their recovery codes); password sign-in
  for everyone or administrators only. While it is required, the last method can't be removed.
  An administrator can reset a user's two-step sign-in from the user's page.
- **Single sign-on.** One OpenID Connect provider (authorization code with PKCE, state, nonce;
  the ID token checked against the issuer's published keys) and one SAML 2.0 identity provider
  (signed assertion checked against the pasted certificate; issuer, audience, recipient,
  `InResponseTo`, time window and replay checked; only the signed part is read). The settings
  page shows the redirect URI, entity ID, reply URL and metadata URL to give the provider. A
  first sign-on can create the account and put it in a chosen group. The client secret is stored
  sealed and shown masked.
- **SCIM 2.0** for identity providers: users (create, update, deactivate; filters on
  `userName` and `externalId`) and groups as teams in a chosen domain. Tokens are made and
  revoked on the Sign-in settings page and shown once.
- An accepted invitation sends the person to sign in when two-step sign-in is required.

**Libraries added** (all permissive; NOTICE.md and ADR-0001 updated): webauthn (BSD-3-Clause),
segno (BSD-3-Clause), PyJWT (MIT), signxml (Apache-2.0), lxml (BSD-3-Clause), and their
dependencies cbor2, pyOpenSSL, pyasn1, tsp-client. certifi (MPL-2.0) was already there.

**Checks**
- backend: 822 tests passed (39 new: 11 two-step, 23 single sign-on with a fake OpenID provider and a
  signing SAML identity provider, including forged, unsigned, replayed and wrongly addressed
  responses, 5 SCIM); ruff, mypy (110 files), OpenAPI `--fail-on-warn` clean; pip-audit clean
  (the Pillow ignore as before).
- frontend: svelte-check 0/0, eslint and prettier clean, 228 unit tests passed (3 new: base64url
  both ways for WebAuthn).
- browser: the first run found a real bug: after setting up two-step sign-in at sign-in, the
  page reloaded and hid the recovery codes. Fixed (e9fc12f). The rerun: UAT 131 passed, 2 skipped;
  E2E 28 of 29 passed, both two-step tests among them. The one failure was a race in the
  notifications test (fixed in R3-2: the auditee already lands on My assignments, so the test
  went on before the mark-as-read call had finished).

## R3-0 Hardening: visitor address, notification choices — 2026-12-24

Plan: [14-R3-Plan](14-R3-Plan.md). Branch `r3-advanced`.

**Done**
- **Visitor address.** The web app's server stamps every call to the API with the visitor's
  address (`handleFetch` in `hooks.server.ts`), taken from Caddy's `X-Forwarded-For` by
  adapter-node (`ADDRESS_HEADER`, `XFF_DEPTH=1` in compose), so a header sent by the browser
  can't choose it. The API now reads the **last** forwarded hop (the one our proxy wrote) instead
  of the first, which a client could forge. Sign-in, password-reset, invitation and upload-link
  throttles therefore count per visitor, not per web-app container. This fixes the note in the
  R2 report.
- **Notification choices per event.** Settings → Preferences has a table of every event kind
  with *In the app* and *By email*; `notification_choices` in the user's preferences, merged on
  save, validated (known kinds and channels, booleans only). Unset means on, so nothing changes
  for anyone who doesn't choose. The email master switch still stops every email.

**Decided**
- **No more French** (owner, 2026-12-24). Server text (API errors, emails, report files) stays
  English, and new screens get English messages only. `fr.json` is kept as it is; a message with
  no French falls back to English (checked in the compiled Paraglide output), and
  `tests/i18n.test.ts` now allows that while still checking the French that exists. The one
  English message whose meaning changed (`nt_email_pref_hint`) had its French removed, so it
  falls back rather than saying something no longer true.

**Checks**
- backend: 783 tests passed (7 new: the throttle counts the visitor behind the web app and a
  forged first hop doesn't help; per-event choices for each channel, merged on save, listed by
  `status/`; five refused values); ruff, mypy (105 files), OpenAPI `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint and prettier clean, 225 unit tests passed (4 new:
  `handleFetch` sets the address, replaces one already there, drops a forged one when the address
  is unknown, leaves other hosts alone).
- browser (fresh UAT stack at 1a9fdc2): UAT 131 passed, 2 skipped; E2E 27 of 27 passed (new: a
  user turns off one kind of email and keeps the rest).

## Release 1 accepted — 2026-12-24

- **Signed:** the product owner (subas-007) accepted release 1 on 2026-12-24
  ([r1-signoff.md](uat/r1-signoff.md) §4). SC-18 passes on the automated UAT.
- **Waived, not done:** the human run of the [tester pack](uat/tester-pack.md) and its
  screen-reader session (UAT-A11Y-02). The record says so; the pack stays for a later run.
- **OQ-11 closed:** the demo library is approved. Version 2 adds the texts the Appendix B items
  lacked: descriptions for RC-MFA, RC-ARV and T-CRED, and typical evidence for RC-MFA, RC-ARV,
  ACC-1 and ACC-2. Counts are unchanged (16 requirements, 10 controls, 6 threats). A stack that
  already loaded version 1 offers it as a library update; a new stack loads version 2.

## CI: Pillow advisory without a fix — 2026-12-24

- The backend dependency audit failed on the PR: Pillow 13.0.0, the newest release, has
  GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), a crash in `ImageMath` integer divide/modulo on a
  crafted 32-bit image. No fixed version exists yet.
- Not reachable here: Pillow comes in only through reportlab (PDF reports), which never calls
  `ImageMath`; no code of ours imports Pillow, and uploaded evidence is stored, never decoded.
- [`ci.yml`](../.github/workflows/ci.yml) skips that one advisory (`--ignore-vuln`), with the
  reason beside it; every other finding still fails the build. Remove the ignore when Pillow
  ships a fix.

## R2-7 Reporting & languages: audit report, X-ray, French — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-7. Branch `r2-platform`. API: [api.md](api.md) §3j.

**Done**
- **Audit report**: the audit's Export → Excel and PDF now hold the summary, the results per
  section, and the gaps with their applied controls (status, owners, ETA), before the list of
  requirements. The summary takes its figures from the same calculation as the audit page and the
  dashboard.
- **X-ray**: Overview → Quality checks lists requirements answered compliant without evidence,
  controls without an owner or an ETA, and risk scenarios without treatment. Each finding links to
  its object and leaves the list once fixed.
- **French**: every message of the interface is translated (1,349). A unit test fails when a
  French key is missing or extra, when placeholders differ, or when plural forms differ.

**Decisions**
- The report extends the R2-4 XLSX and PDF exports instead of adding a third file: one place to
  download an audit.
- "Requirements without evidence" counts only requirements answered compliant or partially
  compliant: an unanswered or non-compliant requirement needs work, not proof. Evidence on one of
  its applied controls counts.
- "Scenarios without treatment" includes "mitigate" with no applied control: the decision is
  there, the plan is not.
- French domain terms: *mesure appliquée* (applied control), *référentiel* (framework),
  *exigence* (requirement), *preuve* (evidence), *appréciation des risques* (risk assessment),
  *constat* (finding); RPO, RTO and MTD kept as acronyms.

**Not done**
- Text produced by the server stays in English: API error messages, emails and the report files.
  The web app shows field errors next to the field in French where it has its own message.
- The French copy was written without a native-speaker review; it should get one before release.

**Checks**
- backend: 776 tests passed (4 new for R2-7: report figures equal the metrics and the dashboard; sections sum to the
  totals; gaps with controls, owners and ETA; X-ray findings, links that open, fixes that clear,
  deprecated left out, scope, folder, modules); ruff, mypy, OpenAPI `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint clean, 221 unit tests passed (the French test fails when a key
  is removed: checked).
- browser (UAT stack, commit 6d507ed): UAT 131 passed, 2 skipped. E2E 25 of 26; the one failure
  was flow15 looking for the policy's name as a link (it is the row's View link). With that
  selector fixed, E2E 26 of 26 passed on the same stack, including flow15, the new flow16 (report
  XLSX and PDF download, X-ray link opens the control, French and back) and flow3.

## R2-6 Controls & evidence: policies, Kanban, calendar, upload links, zip — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-6. Branch `r2-platform`. API: [api.md](api.md) §3i.

**Done**
- **Policies**: Controls → Policies lists applied controls of category *policy*, with their own
  page; a control created there is a policy.
- **Kanban**: Controls → Kanban shows applied controls by status. Drag a card, or choose its status
  on the card, to move it. Filter by category. Readers see the board without the controls to move.
- **Calendar**: Overview → Calendar shows a month of ETAs, due dates and expiry dates, with
  overdue ones marked. On a phone it is a list.
- **Upload links**: on an evidence, **New upload link** makes a link for someone without an
  account, valid 1–30 days for up to 20 files, emailed when outgoing mail is set up. What they
  send becomes a new version of that evidence, marked *Sent by …*, and the requester is notified.
  Links can be revoked.
- **Evidence zip**: Evidences → **Export zip** downloads the latest file of each evidence the
  list shows, with a `manifest.csv` (version, link, SHA-256, size).

**Decisions**
- Policies are applied controls with a fixed category, not a new object: they keep owners,
  evidence, ETAs and links to requirements and risks.
- The Kanban saves through the same API call as the form, so rights, workflow and audit log are
  the same.
- An upload link's token is stored as a digest and shown once. The throttle counts per address
  *and* link: the web app's server does not forward the client's address, so per address alone
  would count every visitor together (the same holds for login and password reset today).
- The zip holds the latest version of each evidence, not every version. Above 500 MB of files it
  is refused with a message to narrow the list.

**Checks**
- backend: 772 tests passed (7 new for R2-6: link only into its evidence, expiry, revoke, used up, bad file, rights,
  throttle, zip equals the visible list with the formula guard, zip limit, calendar visibility,
  overdue, modules and range errors); ruff, mypy, `makemigrations --check` and OpenAPI
  `--fail-on-warn` clean.
- frontend: svelte-check 0/0, eslint clean, 217 unit tests passed.
- browser: new flow15 (policies list, Kanban move checked through the API, calendar, a public
  upload through a link, the zip). The first run found three problems, fixed with R2-7: the audit
  log's object filter listed applied controls twice (policies share their model; a unit test now
  guards it), "Files allowed" was also matched as the evidence "File" field (renamed "Uploads
  allowed"), and flow15's ETA fell inside flow3's clock shift.

## R2-5 Libraries: updates, mapping sets, inferred results — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-5. Branch `r2-platform`. API: [api.md](api.md) §3h.

**Done**
- **Library updates**: when a newer version of a loaded library is uploaded, Libraries offers
  **Update** instead of Load. A preview lists the requirements added, changed and removed, the
  other objects that change, and per audit how many requirements are new, archived and kept. It
  also lists anything that blocks the update. Applying it gives the same outcome as the preview.
  Every result is kept:
  - new requirements start as not assessed;
  - removed ones are archived with their results (out of scope, read-only);
  - a later version that brings a requirement back restores its assessment.
- **Mapping sets**: libraries may carry `requirement_mapping_sets` between two frameworks
  (equal, superset, subset, intersect, not related). Library → Mapping sets lists them.
- **Inferred results**: on an audit, **Infer results** takes not-assessed results from another
  audit, of the same framework or of one linked by a mapping set (either direction). You see a
  preview first. Inferred results are marked *Inferred* in the audit and on the requirement page.
  A result set by hand is never overwritten, and setting one by hand removes the mark.

**Decisions**
- Removed objects still in use are kept unpublished, not deleted. That covers a reference control
  of an applied control, a threat of a scenario, an incident or an indicator, and a requirement
  with assessments. A risk matrix in use cannot change its grid through an update (blocker).
- Saving a requirement's page counts as setting its result by hand, so it removes the inferred
  mark.
- Requirements whose questions compute the result are not inferred: their answers decide.
- Partial cover with only non-compliant sources infers nothing (a partial overlap does not prove
  the target fails).

**Not done**
- No mapping-set files are bundled yet: published mappings between frameworks need their licences
  checked (Spec §2.5). A library can carry its own.

**Checks**
- backend: 765 tests passed (15 new for R2-5: update keeps results and preview equals outcome,
  unpublished objects in use, refusals and blockers, mapping-set rule checks, inference rules,
  forward and reverse, manual results kept, rights and locks); ruff, mypy,
  `makemigrations --check` and OpenAPI `--fail-on-warn` all clean.
- frontend: svelte-check 0/0, eslint clean, 211 unit tests passed.
- browser (UAT stack): UAT 131 passed, 2 skipped. E2E 24 of 24 passed, including the new flow14
  (update v1 → v2 from the preview, results kept; infer into another audit, marked) and flow4.

## R2-4 Compliance: questions, reviews, exports, campaigns — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-4. Branch `r2-platform`. API: [api.md](api.md) §3g.

**Done**
- **Questions on requirements**: libraries may carry them (`questions` on a requirement). On a
  requirement's page, an audit's authors can add their own: one choice, several, or free text.
  A choice can carry a result and a score. Then the answers set the requirement's result and score
  (shown read-only, with why), and the server works them out. Assignees answer; only the team
  changes the questions.
- **Audit reviews**: setting an audit to In review asks each reviewer for a verdict. The reviewer
  validates it, or requests changes and says what. The authors are notified either way. Any edit
  makes the reviews out of date. With reviewers named, the audit can be marked done only when
  every reviewer has validated it.
- **Export**: the audit's Export menu offers CSV, Excel (XLSX: a summary sheet and a
  requirements sheet with the answers) and PDF. The summary figures are the ones on the screen.
- **Campaigns** (Compliance → Campaigns): one framework over several perimeters with shared
  dates. Each perimeter gets its audit. The campaign shows their progress and compliance together,
  and lists them.

**Decisions**
- New dependency **reportlab 4.5** (BSD) for PDF; it brings **Pillow 13** (HPND, permissive).
  XLSX uses openpyxl (MIT), already present.
- Waiting for reviewers is not overridable: "done anyway" still applies only to unassessed
  requirements. Other edits sent with `done` void the validations, so an audit cannot be edited and
  closed past its reviewers in one request.
- Questions are added and removed, not edited in place; library questions are read-only.
- Reviews cover audits only. Risk assessment reviews (Spec §6.9) are not built yet. The import
  kit's spreadsheet does not carry questions yet: a YAML library can.

**Checks**
- backend: 750 tests passed (19 new for R2-4: computed-result fixtures, reviews, exports holding
  the screen figures, campaigns summing their audits, plus campaign role-matrix cases); ruff,
  mypy, `makemigrations --check` and OpenAPI `--fail-on-warn` all clean.
- frontend: svelte-check 0/0, eslint clean, 209 unit tests passed.
- browser (UAT stack): UAT 131 passed, 2 skipped. E2E 23 of 23 passed, including the new flow13
  (add a question → answer → the result follows; XLSX and PDF download) and flow4.

## R2-3 Risk governance, incidents, findings — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-3. Branch `r2-platform`. API: [api.md](api.md) §3f.

**Done**
- **Risk acceptances** (Risk → Risk acceptances): an analyst names the scenarios, an approver and
  an expiry date, then submits. Only the named approver can accept or reject, and must give a
  justification. They can also revoke an accepted one. Accepting locks the risk assessments it
  covers. A scenario shows the acceptance that covers it, and when it lapses.
- **Security exceptions**: a recorded deviation, linked to requirements, controls, assets, risks and
  vulnerabilities. Approval is the named approver's own action and needs a future expiry date.
  Approved exceptions past their date become expired at night.
- **Incidents** (Security → Incidents, flag `incidents`): severity, status, detection and
  qualifications, with a timeline. People add detection, mitigation and observation entries.
  Status and severity changes are recorded by the system.
- **Findings assessments and findings** (pentests, audits, bug bounties…): each assessment lists
  its findings and counts the open ones. Findings show when they are overdue.
- Detail pages show workflow buttons only for the actions the API offers the user right now.

**Decisions**
- Deciding is reserved to the named approver, even for administrators. This keeps a clear
  four-eyes record.
- An acceptance can be edited only as a draft. Once submitted it is kept as it is.
- The timeline form stamps entries with the time they are added. The API accepts a past
  `timestamp`, but the page does not offer one yet.

**Checks**
- backend: 718 tests passed and 2 failed on an OpenAPI enum warning. The warning was fixed
  (spectacular exits 0, test_platform 24/24); the full suite has not been re-run since. ruff,
  mypy and `makemigrations --check` are clean. With the new role-matrix cases, 55 passed.
- frontend: svelte-check 0/0, eslint clean, 207 unit tests passed.
- browser (UAT stack): UAT 131 passed, 2 skipped. E2E 21 passed, 1 failed: flow4 (FAIR, unchanged
  code), the second time in a full run. A typed value did not hold under load. Alone it passed
  4 of 4. The test now retypes until the value holds; the cause is not yet found. New flow12
  (acceptance requested → approved; incident timeline) passed.

## R2-2 IAM: password reset, invitations, teams — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-2. Branch `r2-platform`. API: [api.md](api.md) §3e.

**Done**
- **Password reset by email:** "Forgot your password?" on sign-in, shown only where email is set up.
  The request answers the same for every address and is throttled (5 an hour per client and
  address). The emailed link works once, for one hour; saving signs the account out everywhere.
- **Invitations** (Settings → Invitations, also under Administration): an administrator, or a
  domain manager for their own domain's groups, invites an email into a group. The link is shown
  once, and emailed when mail is set up (otherwise it is copied and sent by hand). It expires
  after 7 days; "New link" replaces it; "Revoke" removes it. The invitee chooses a name and a
  password and is signed in, already in the group.
- **Teams** (Administration → Teams): named sets of people in a domain. A team can be an
  assignment's assignee (every member works on it, is notified, and sees only that) and an
  applied control's owner (members get the overdue digest).

**Decisions**
- An email that already has an account cannot be invited: the inviter adds the person to the group
  instead (no account takeover through an invitation).
- Invitation tokens never appear in an API URL (preview and accept take them in the body); only a
  SHA-256 is stored. The page link `/invite/<token>` stays same-origin (`Referrer-Policy`).
- Teams own applied controls only, not evidence, assets or risk scenarios yet.

**Checks**
- backend: 646 tests passed (15 new); ruff, mypy, `makemigrations --check`, OpenAPI `--fail-on-warn`
  clean.
- frontend: svelte-check 0/0, eslint clean, 197 unit tests passed.
- role matrix now includes teams; with the access oracle, 147 passed.
- browser (UAT stack with Mailpit): UAT 131 passed, 2 skipped. E2E 18 passed, 2 failed: flow11 filled
  the sign-in email field while the page was still changing (test race, fixed: it waits for the
  page); flow4 (FAIR, unchanged) timed out once. Both re-run: 2 of 2 passed, the reset email read
  from Mailpit.

## R2-1 Platform: worker, email, notifications, webhooks — 2026-12-24

Plan and exit gate: [13-R2-Plan](13-R2-Plan.md) §R2-1. Branch `r2-platform`.

**Done**
- **Worker:** Huey (MIT) with `SqliteHuey` on a `jobs` volume shared by the backend and a new
  `huey` compose service (same image, hardened like the others). Tests run tasks inline.
- **Email:** sent by the worker through Django's `MAILERS`, filled from the Spec's env names
  (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`,
  `DEFAULT_FROM_EMAIL`). Empty `EMAIL_HOST` means no mail. Plain text and HTML, with a link into
  the app (`APP_URL`).
- **Assignment notifications (§7.6):** start, request changes and close tell the assignees; submit
  tells whoever started it and the audit's reviewers. The actor is never told of their own action.
- **Daily jobs:** 02:00 UTC stores `expired` on evidence past its expiry date and tells the owners
  (ending OQ-19's computed-only stopgap); 06:00 UTC sends each owner one digest of their overdue
  applied controls.
- **In-app notifications:** a bell in the top bar with the unread count (refreshed every minute),
  the latest eight, mark all read; a Notifications page with All / Unread. Owner-only through the
  resolver (`rbac.OWNER_ONLY`, like personal access tokens).
- **Email opt-out:** Settings → Preferences, "Email me my notifications"; the page says when the
  server has no mail.
- **Webhooks:** Settings → Webhooks (administrators). Events to choose, the signing secret shown
  once, Send test, enable/disable, delete, and a delivery log per webhook. Deliveries are JSON
  POSTs signed `X-Trioptix-Signature: sha256=<HMAC>`, through the integration hub's address guard,
  no redirects, retried 4 times in all with doubling waits.

**Decisions**
1. **SQLite for the queue**, not Redis: the Spec allows either, and SQLite adds no service. The
   file lives on its own volume; the backend only enqueues.
2. **`MAILERS`, not `EMAIL_*` settings:** Django 6.1 deprecates the `EMAIL_*` settings and refuses
   both together. The env names stay as the Spec gives them.
3. **A notification never fails the request:** `emit` runs after commit and catches everything;
   the assignment hook is guarded too; email and webhook tasks log their failures.
4. **Who reviews a submission** is whoever last started the assignment, plus the audit's
   reviewers: the assignment has no reviewer field of its own.
5. **Mailpit stays in the `dev` profile.** CI's E2E job turns it on (`--profile dev`,
   `EMAIL_HOST=mailpit`) to read the emails; a plain `make up` sends no mail.

**Not done:** a per-user choice of which events to receive (one switch for email copies only).

**Checks**
- backend: 631 tests passed (18 new); ruff, mypy, `makemigrations --check`, OpenAPI `--fail-on-warn`
  clean.
- frontend: svelte-check 0/0, eslint clean, 195 unit tests passed.
- browser (UAT stack with Mailpit): UAT 131 passed, 2 skipped. E2E first run 18 passed, 1 failed: opening
  the bell showed a 500 (menu heading outside its group). Fixed; flow10 re-run 2 of 2 passed, the
  email checked in Mailpit.

## Release 1 sign-off preparation — 2026-12-24

**Done**
- **Licence (OQ-24 closed):** the owner chose Apache-2.0. `LICENSE` holds the canonical text
  (checked against apache.org's checksum); NOTICE.md, README, `backend/pyproject.toml` and
  `frontend/package.json` say so. The manifests had carried an `AGPL-3.0-only` placeholder.
- **Clean-clone timing run (UAT-OPS-01, SC-01):** fresh clone from GitHub, app images built with no
  layer cache, README steps to demo data in **65 s**; data still present after a restart (SC-14).
  Details and what the run does not cover: [uat/r1-signoff.md](uat/r1-signoff.md) §3.
- **Sign-off record:** [uat/r1-signoff.md](uat/r1-signoff.md), SC-01…SC-18 with evidence.
  SC-01…SC-17 pass; SC-18 waits on the human run.
- **Tester pack:** [uat/tester-pack.md](uat/tester-pack.md), seven role sessions (about 90 minutes)
  on the demo data, each check tied to its UAT case, plus the screen-reader session (UAT-A11Y-02).
- **R2 plan:** [13-R2-Plan.md](13-R2-Plan.md), a scope and exit gate per §1.4 row, as the spec asks
  before R2 starts.

**Waiting on the product owner:** the tester pack, the demo library content review (OQ-11) and
the signature.

## Release 3 — 2026-12-24

The product owner asked for every relevant cybersecurity framework and library: NIST CSF 2.0, RMF (SP 800-37) and SP 800-53, SP 800-61, COBIT, FAIR, ISO/IEC 27001 and 27701, SOC 2, GDPR, CIS Controls v8.1, CSA CCM, PCI DSS 4.0.1, the HIPAA Security Rule, HITRUST CSF, FISMA, CMMC, NERC CIP, NIS2 and DORA. Answers given at the start: for copyrighted frameworks, an **import kit** (no copyrighted text bundled; a spreadsheet importer and structure-only templates); for FAIR, a **quantitative analysis** built on the method's general concepts. Built on branch `release-3`, cut from `release-2`.

**Decision (supersedes SRS line 37, "ship only the synthetic demo library"):** frameworks whose text may be redistributed are now bundled, each with its `provider` and `copyright` (Spec §2.5). U.S. Government works are in the public domain in the U.S.; EU law on EUR-Lex is reused under Commission Decision 2011/833/EU. See `NOTICE.md`.

**1 — Bundled libraries** (`backend/library/bundled/`, built by `tools/libraries/build.py` from the publishers' files; the URL and SHA-256 of each source are in the file)

| Library | Requirements (assessable) | Implementation groups (default) |
|---|---|---|
| NIST CSF 2.0 | 106 subcategories | — |
| NIST SP 800-53 Rev. 5 | 1014 controls and enhancements | low, moderate, high, privacy, none (moderate) |
| CMMC 2.0 | 149 practices | Level 1 (15), Level 2 (110), Level 3 (24) (Level 2) |
| NIST SP 800-37 Rev. 2 (RMF) | 47 tasks | organization, system |
| NIST SP 800-61 Rev. 3 | 106 CSF subcategories for incident response | high, medium, low priority (high and medium) |
| HIPAA Security Rule | 48 standards and implementation specifications | — |
| GDPR | 40 articles | — |
| NIS2 | 14 articles and Art. 21(2) points | — |
| DORA | 23 articles | — |

- **800-53:** a control in no baseline gets the group `none`, because a requirement without groups is always selected. Withdrawn controls are left out. Assignment parameters read `[Assignment: organization-defined …]`.
- **FISMA** is covered by 800-53 with its baselines and by the RMF tasks (800-37); it has no requirement text of its own.
- **CMMC:** Level 1 is the 15 FAR 52.204-21 requirements, Level 2 the 110 SP 800-171 Rev. 2 requirements, Level 3 the 24 SP 800-172 requirements listed in 32 CFR 170.14.
- **HIPAA:** "Required" specifications are mandatory and "Addressable" ones recommended, with a note on 164.306(d)(3). A standard without specifications is assessed itself.
- **GDPR, NIS2, DORA:** articles that put obligations on the organisation are assessable; definitions, scope and articles addressed to authorities are reference only (GDPR Articles 1–4, 23 and 40–43; DORA Article 15, addressed to the ESAs).
- Bundled files are registered on `migrate` and re-registered only when their content changes.

**2 — Import kit for licensed frameworks**
- The Libraries upload accepts an Excel workbook (`.xlsx`) as well as YAML. Sheets: Library (fields; `ref_id`, `name`, `provider` and `copyright` are required), Requirements (one row per heading or requirement), Groups (optional) and Read me. Every problem is listed with its sheet and row. The workbook is read with openpyxl in read-only mode with defusedxml; it is capped at 20,000 rows, 20,000 characters per cell and 60 MB unpacked.
- Templates with the numbering only, no titles or text: ISO/IEC 27001:2022 (clauses 4–10 and the 93 Annex A controls), ISO/IEC 27701 (blank: its numbering depends on the edition), SOC 2 Trust Services Criteria (61, tagged by category), CIS Controls v8.1 (153 safeguards, IG1–IG3), CSA CCM v4 (197), PCI DSS v4.0.1 (1–12 and A1–A3), COBIT 2019 (40 objectives), HITRUST CSF (control categories 00–13), NERC CIP (CIP-002 to CIP-014), and a blank one.

**3 — FAIR quantitative risk analysis**
- On a risk scenario, "Quantitative analysis (FAIR)": for the current and, optionally, the residual risk, give minimum, most likely and maximum for the loss event frequency (or threat event frequency × vulnerability), the loss per event and, optionally, the share of events with a secondary loss and its size. Money is in the workspace currency.
- The API simulates 10,000 years (PERT-distributed ranges, Poisson-distributed events; above 50 events a year the annual loss uses the normal approximation). It returns the expected annual loss, P10/P50/P90/P95/P99, the chance of a year with a loss, and a 26-point loss exceedance curve. The seed is derived from the scenario and its inputs, so the same estimates always give the same numbers.
- The page shows the expected annual loss, the 1-in-10 and 1-in-20-year losses and the chance of a loss, each with the residual value under it, and the loss exceedance curve (current solid in the first chart colour, residual dashed in the second, orange; the light orange is under 3:1 on white, so the chart has a legend and a table view). The qualitative rating is unchanged.
- The risk assessment shows the sum of the expected annual losses now and after treatment, when any scenario is quantified.
- Demo data quantifies three scenarios with **made-up figures**, for illustration only.

**Also:** long requirement descriptions are folded to three lines with "Show more".


The product owner asked for seven changes. Answers given at the start: build minimal registers where a module was missing; the integration hub does configuration, a live test and a manual import (the polling interval is stored, nothing runs on a schedule); build all seven in order on branch `release-2` without stopping, test after each, and record the decisions here.

**1 — Inline forms instead of Add dialogs**
- The generic list, risk scenarios, "create control from gap" and evidence upload open their form inline (`InlineDrawer`). It expands under the toolbar and pushes the rows down. Save and Cancel stay in a sticky bar. One form is open per view; Esc cancels and focus returns to the button. `CreateModal` is removed.
- **Decision (UAT-A11Y-01):** an inline form is part of the page, not a dialog, so it does not trap focus. It moves focus to its first field once it opens, and Tab reaches the rest of the page as usual.

**2 — Form schema engine and Form customizer**
- Each module's Add and Edit form has a JSON definition (`customization` app, `/api/form-schemas/<module>/`). Administrators can relabel, explain, require, hide or reorder built-in fields, and add custom fields: text, number, select, multi-select, date, long text, toggle, URL, email and file.
- Custom values live in the record's `custom_fields`, and the API checks them on every save. Fields are archived, never deleted. A change applies from the next request.

**3 — Field help ON/OFF**
- A switch in the top bar. When on, every field shows its expected type, help text, format with an example, and the checks it must pass. When off, fields show plain labels with an (i) tooltip.
- The choice is kept in the user's preferences (`field_help`) and in local storage. It is on by default.

**4 — API integration and troubleshooting hub** (administrators only)
- Connections for patch, vulnerability, asset, risk and threat-intelligence sources, plus an "other sources" slot (applied controls, perimeters). Each connection holds a URL and method, authentication (none, bearer, API key, basic, or OAuth 2.0 client credentials), headers, TLS checking, a records path, a field mapping with transforms, and a match field.
- **Secrets** are encrypted at rest with Fernet, write-only in the API, shown masked (`••••1234`), and left out of the audit log.
  - The key is `INTEGRATIONS_KEY`. When it is empty, the key is derived from `DJANGO_SECRET_KEY`, so a fresh install works, but changing that key makes saved secrets unreadable. Set `INTEGRATIONS_KEY` to keep the two apart (`.env.example` shows how to generate one).
- **Test** calls the API from the server, so CORS cannot apply; the troubleshooter says so. It shows the status, latency, request and response headers, searchable formatted JSON, and plain-language diagnostics: DNS, blocked address, timeout, TLS, 401/403/404/405/429/5xx, not JSON, schema mismatch, and unmapped required fields.
- **Address guard (SSRF):** private, loopback, link-local, reserved and multicast addresses are refused, and the connected peer is checked again. Cloud metadata addresses are always refused. Redirects are not followed, and responses have a timeout and a size cap.
  - `INTEGRATIONS_ALLOW_PRIVATE_NETWORKS=True` allows internal scanners on a closed network.
  - Single-label hosts such as `http://scanner:8080/` are valid URLs; the guard decides whether they may be called.
- **Import** creates or updates records (at most 1000 per run) through the target module's own API. Permissions, feature flags, references and the form schema therefore apply as if the records were typed in. Choice labels map to their stored values.
- New minimal registers: Patches (PAT) and Threat intelligence (TI). Vulnerabilities gain a CVSS score and a detection date. They sit in a new Security operations menu group, with demo data.

**5 — Product tour**
- Built with driver.js (MIT). It starts once, on the first sign-in, with up to eight steps: welcome, navigation, inline Add, Field help, the Form customizer (administrators), the API hub (with permission), third parties, and the dashboard charts.
  - A step whose target the user cannot see is dropped or shown centred.
  - Skip is on every step. *Restart product tour* is in the account menu and on the Help page.
- **Decision:** "done" is stored on the account (`preferences.tour_completed`), so the tour does not reappear in another browser. It is also stored in local storage (`trioptix.tourDone`), so it does not flash before the account is read. Both Playwright configurations preset the local-storage flag; the tour's own E2E test starts without it.

**6 — Third-party governance**
- Vendors (VEN): category, service, criticality tier, data classification, owners, contract dates, risk score 0–100, and an annual or semi-annual review frequency.
- Vendor reviews (VR) follow a checked workflow: Not started → Questionnaire sent → Under review → Remediation required → Approved / Rejected.
- Vendor findings (VF): severity, owner, due date, and links to risk scenarios.
- `/third-party` shows Total vendors, Overdue reviews, High-risk vendors and Open findings, the tier mix, findings by severity, and alerts: overdue review, contract ended, finding overdue, renewal within 60 days, review due within 30 days.
- **Decisions:**
  - Approving a review needs the evidence it relied on: SOC 2, ISO 27001, pentest, NDA, DPA, questionnaire or other, as a reference or an attached evidence record.
  - An active vendor that was never reviewed counts as overdue.
  - "High risk" means tier critical or high, or a score of 70 or more.
  - The next review date is the last approved review plus 365 or 182 days.

**7 — Design system and charts**
- **Status colours are separate from severity.**
  - New status pairs (success, warning, danger, info; light and dark; text contrast 6.3:1 or more) mark the state of a record: list statuses, audit results, assignment states, errors and the dashboard's attention tiles.
  - The severity scale (low → critical) is now for risk only: risk levels, the heatmap, and the "high risks" tile.
  - Status pills are rounded with a dot, and risk chips stay square, so the two never read alike.
- Elevation tokens (card, raised) replace one-off shadows. Layout follows an 8 px grid. Inter stays the text face. Dark mode re-points every new token.
- **Executive overview** on the dashboard, built with Apache ECharts (Apache-2.0, SVG renderer, loaded on first use):
  - risk trend (stacked areas: high, other rated, not rated) with a 30-day / 90-day / 6-month / 12-month range;
  - vulnerability aging (open vulnerabilities by days since detection, stacked by severity);
  - patch compliance (a donut of deployed, overdue and pending, with the share in the centre);
  - third parties by tier.
  - Each chart has tooltips, legend toggles, transitions (off under reduced motion), an empty state, a description for screen readers, and a table view.
  - The charts follow the domain picked in the top bar.
- **Chart colours** were checked with the data-viz palette validator in each scheme.
  - Severity is a single red hue, ordered from darkest (critical) on light and brightest on dark.
  - The trend uses the severity "high" for high risks and the first categorical blue for the rest.
  - Patch states use green and amber with a context grey.
  - The light amber is under 3:1 against white, so the donut labels its values and has the table view.
- **Risk history:** `RiskSnapshot` stores one row per domain per day.
  - A row is written by the first analytics request of each day; today's point is always counted live.
  - The demo seed backfills a year of synthetic history, so the trend has a shape on a fresh install. It is marked synthetic in `core/demo.py`.
  - New endpoint: `GET /api/analytics/executive/?folder=&days=`, scoped like the rest of the dashboard. A chart whose register the user cannot view is left out.

**Other changes**
- OpenAPI: two enum names were pinned to stop a collision: `VendorCategoryEnum`, and `ControlCategoryEnum` for reference and applied control categories. API clients generated from the old schema see the control category enum under its new name.
- Demo summary counts gain `patches`, `threat_indicators`, `vendors`, `vendor_findings` and `risk_snapshot_days`.
- NOTICE lists httpx, cryptography, driver.js, ECharts, ZRender and tslib, and reproduces the ECharts notice.

**Checks**
- Backend: 584 tests (full suite, including OpenAPI without warnings), ruff, mypy (82 files).
- Frontend: svelte-check (no errors or warnings), eslint, prettier, 185 unit tests.
- On a fresh stack built from the branch: UAT 131 passed and 2 skipped (the manual cases, as on `main`); E2E 16 passed. The E2E flows include the hub (create, dry run blocked by the address guard, mapping, masked secret), the vendor review workflow, the product tour and the executive overview.
- Found and fixed during these runs:
  - at 360 px the top bar's title collapsed once the Field help switch was added (UAT-A11Y-04); the bar now wraps;
  - the hub refused single-label internal hosts as invalid URLs;
  - the "Add connection" button's accessible name had a stray space.

## Merged into main — 2026-12-23

Pull request #1 brought Phases 1–3 and the UI review from `phase-1-foundation` into `main`. A plain clone now gets the whole release, so the README no longer says to check out `phase-1-foundation`.

## UI review — 2026-12-23

The product owner found the menu cluttered and the look plain. The review (sign-in, dashboard, lists, detail pages, audit, create dialog; admin, desktop, light) and its three steps were agreed with the owner.

**Step 1 — menu and frame**
- The sidebar is regrouped: Overview · Compliance · Risk · Controls & assets · Library · Administration ([docs/12](12-UI-Design-Baseline.md)).
  - Every link has an icon.
  - Library and Administration fold away, and each remembers being opened or closed. Administration was below the fold on a 900 px screen; the whole menu now fits.
  - *Collapse menu* leaves an icon rail. Each link keeps its text as its name and shows it as a tooltip.
  - Users & groups and Roles & access are no longer nested: four plain links.
- Settings moved to the account menu; the sidebar footer has Help & docs and Collapse menu.
- Renamed: *Assignments* in the menu is *All assignments*; *Evidences* is *Evidence*.
- The colours follow the logo (blue `#0B5BD3`, navy text `#0C1A3A`). The page background is a shade darker, so cards stand out, and cards have a faint shadow.
- The top bar no longer repeats the page title as a one-step breadcrumb.

**Step 2 — lists** (the shared list, so every list page)
- Status columns show a coloured label with the status text: green when done or healthy, blue when under way, amber when waiting or weakened, red for a problem, grey when not started or retired (`src/lib/utils/status.ts`, `StatusBadge`). An expired evidence no longer reads "Expired (expired)".
- People are shown by name; their email stays on the detail page.
- Row actions are icons (view, edit, delete), each keeping its full name ("Edit AC-1") and a tooltip. Delete turns red only on hover. The actions column stays pinned to the right edge of wide tables.
- A click anywhere on a row opens it; the first column stays the keyboard link.
- The toolbar keeps search and the first two filters. The others open under *More filters*, which counts the ones set and stays open while any is set.
- Short values (dates, numbers, choices) stay on one line; free text keeps room for a few words.

**Decision:** the review proposed moving Edit and Delete into a "⋯" menu. They are icon buttons instead: one click as before, and the same accessible names, so keyboard and screen-reader use is unchanged.

**Checks for steps 1–2:** svelte-check, eslint, prettier, 150 unit tests; UAT on a fresh stack 131 passed, 2 skipped (the manual cases); E2E flows 12 passed.

**Step 3 — detail pages, audit, dashboard, forms**
- Detail pages (the shared detail view):
  - the status shows as a coloured label beside the heading;
  - Edit is the main button and Delete a quiet red one;
  - filled fields run in two columns, with long text across both;
  - empty fields fold under one line ("17 empty fields").
- Audit page:
  - Implementation groups is one line showing the current choice, with *Change* to open the boxes;
  - the requirements are one table with its column headings once, each section a heading row;
  - requirement statuses are coloured labels.
- Dashboard:
  - each *Needs attention* tile has an icon and, while its count is above zero, a colour for its kind of news (red overdue or expired, orange high risk, amber due soon, blue yours);
  - the welcome is a heading, no longer a box.
- Forms: two columns, with short fields side by side and long text, lists and explained fields across. The create dialog is wider; the edit page too.

**Decisions**
1. The audit's own actions (Export CSV, Assignments, Mark as done, Lock) stay buttons, not a "More" menu: they are one click, and the UAT cases use them by name. Edit is now the main button and Delete a quiet one, which takes most of the weight out of the row.
2. The bar lists (audits by status, controls by status) keep one colour: the label names each bar and the bars compare amounts; colours per status would add nothing a reader needs.
3. Forms are not split into titled sections: that needs a grouping for each of the 20 models in the registry. The two columns already halve the length.

**Checks for step 3:** svelte-check, eslint, prettier, 150 unit tests; UAT on a fresh stack 131 passed, 2 skipped; E2E flows 12 passed. The UAT log is still the one from 0b73b19: the results did not change.

## Product name follows the logo — 2026-12-23

**Done**
- The product owner kept the TRIOPTIX logo and renamed the product to match it. The product is now **Trioptix** (OQ-01 updated).
- What changed:
  - the screens' name (page titles, the logo's screen-reader name, *Set up Trioptix*);
  - the API's `/api/build/` product and the OpenAPI title (`settings.PRODUCT_NAME`);
  - the docs;
  - and the internal names: package names `trioptix-backend` and `trioptix-frontend`, CI image tags, the token class `TrioptixTokenAuthentication`, the clock cache key, and the library schema `$id`.
- Not changed:
  - the local folder.
- The repository now lives at `github.com/subas-007/trioptix` (all branches pushed 2026-12-23); the README clones from there. The old `subas-007/triopticks` is left as it was.
- Checks after the rename: backend 531 tests, ruff, mypy; frontend svelte-check, prettier, 144 unit tests. The UAT dry run on a fresh stack of 0b73b19 gave 130 pass, 0 fail and 2 manual; [docs/uat/uat-log.md](uat/uat-log.md) is regenerated and shows `"product":"Trioptix"`.

## Acceptance dry run (WBS 4.1–4.3) — 2026-12-23

**Done**
- Every case of docs/10 is scripted as a Playwright suite (`frontend/uat/`, one file per area A–P). `make uat` builds a fresh stack beside the normal one (project `triouat`, `https://localhost:9443`; :8443 is not touched), runs the 132 cases in order, writes [docs/uat/uat-log.md](uat/uat-log.md) and removes the stack. Each case records how it was checked (UI, API, shell) and what was observed.
- Result on a fresh stack: **130 pass, 0 fail, 2 manual**. UAT-OPS-01 (15-minute setup on a clean machine) and UAT-A11Y-02 (screen reader) need a person. All automated Critical and High cases pass.
- 18 defects found and fixed, each with a test: [docs/uat/defects.md](uat/defects.md). The ones that mattered most:
  - D-12: saving the implementation groups twice silently deselected requirements;
  - D-05: feature flags were not enforced;
  - D-02: a duplicate domain name gave a 500.
  - The others: D-17, dialog fields shared ids with the form behind them (accessibility); D-18, the dashboard ignored the domain switcher until a reload; D-14, a control's page did not list its risk scenarios; D-16, an executable stub could be uploaded as evidence; plus breadcrumbs, the create gate's error code, filters, page size, prefill from a reference control and the page shown while the API is down.
- `backend/core/tests/fixtures/analytics_expected.json`, promised by docs/09, now exists: each demo persona's dashboard numbers, pinned by `test_seed_analytics.py`. UAT-RPT-01/02 compare the dashboard with it.
- Checks: backend 531 tests, ruff, mypy, migrations, OpenAPI (`--fail-on-warn`); frontend svelte-check, prettier, eslint, 144 unit tests; E2E flows (11 passed, first-run skipped on a seeded stack).

**Decisions**
1. The dry run does not replace the persona testers or the sign-off (4.4): it is their starting point, with the defects already out of the way.
2. Fixes follow the case, unless the case was wrong: five doc corrections (DOC-01…05), for example RSK-01 now uses the manager's own perimeter.
3. Related tables on a detail page carry their module's feature flag and are left out while it is off, not shown as failed.

**UI check:** done by the author, against the shared pieces each change reuses (list footer select, toolbar filters, empty state, error page, related table). A separate agent did not check it.

**Open:** LICENSE (OQ-24). A run on a clean host. The persona run and sign-off.

## After Gate G3 — product owner review items — 2026-12-23

**Done**
- OQ-25 resolved: *Compliance → Assignments* (`/requirement-assignments`) lists every assignment the user may view, across audits. It has the shared list's search (audit name or reference, assignee email or name), filters (domain, audit, status, assignee), sort, paging and CSV export. Each row opens on its audit's assignments page, where assignments are still created, started, reviewed and closed. The API list gained `search`, the `folder` filter and ordering by audit name.
- `make env` creates `.env` with random secrets using only a POSIX shell, and `make up`, `make setup` and `make e2e` run it. A clean host needs only Docker and `make`: `git clone … && make up`. `make up` now waits until every service is healthy.
- README timing run. From a fresh clone of GitHub `phase-1-foundation` (6b12674): `.env` from the `make env` recipe, then a build with `--no-cache --pull` and `up --wait`. **53 s** to a healthy stack; `/api/health/` returned `ok` and `/` redirected to sign-in. The base images (about 0.5 GB) were already on the machine, so their download comes on top on a really clean host: about 1–2 minutes at 50 Mbit/s. That is well inside the DoD of 15 minutes. The README now gives this figure, and says that until the merge the work is on `phase-1-foundation` (a plain clone gets `main`, which holds only Phase 0).
- UI items left open earlier:
  - The scenario editor's residual warning is written like the shared banner (border, padding, type) in the high-risk tone.
  - The account menu item that opens Preferences is now called *Preferences*, not *Profile*.
  - A `?folder=` the user can't see no longer shows as a filter chip.
  - The assignment form's requirements group no longer doubles its spacing.
- Brand: the owner's TRIOPTIX wordmark replaces the placeholder triangle mark, in the sidebar and on the sign-in pages. It is cut from the supplied picture with a transparent background (`static/brand/logo.png`); the dark scheme uses a copy with the navy lifted to light blue (`logo-dark.png`). The logo is a theme token (`--logo`), so the dark scheme re-points it like any colour. The product name stays in the heading and link as visually hidden text, so screen readers still announce it. The favicons (32, 192, Apple touch) are the wordmark's "X". axe: 0 violations on sign-in and dashboard, light and dark. The unused `accent-amber` token is removed.

**Decisions**
1. The cross-audit list is the shared generic list. A new registry option `openAt` sends each row to the page that manages it, labelled *Open*, with no Add, Edit, Delete or detail page; `/requirement-assignments/<id>` redirects to the audit's assignments page.
2. Default order: most recently updated first. Status is shown as text like every other list's status column; the coloured badge stays on the assignment cards.
3. The item sits between Audits and Evidence (docs/12) and shows with `view_requirementassignment`, so auditees still see only *My assignments*.

4. Rows of one audit share their link name (the audit's). The UI check noted it; it is kept because those links all open the same page, the audit's assignments page.
5. No framework filter: the audit filter covers it, and the framework is a column.

**UI check** (separate agent): the planted difference was found, and all seven checklist lines passed in the first round.

## Phase 3 — Assets, risk, analytics — 2026-12-23

Branch `phase-1-foundation`: ba968a9 (3.1, 3.2, 3.4 API), 706c7eb (3.5, 3.6 API), d608674 (3.1–3.4 UI), 28c6df2 (3.5–3.7: dashboard, E2E, a11y), and this report (3.7 responsive fix, 3.8 docs).

**Done**
- 3.1 Assets: primary/supporting types, parent links with a cycle check, security objectives on primary assets, inherited by supporting assets as the highest value over their primary assets. Recovery objectives (RPO ≤ RTO ≤ MTD). Objective values are shown in the scale chosen in Settings (`0-3`, `1-4`, `0-4`, `1-5`, FIPS 199).
- 3.2 Risk assessments and scenarios. The matrix is fixed per assessment. Levels are computed on save as `grid[probability][impact]`, and the residual-above-current warning never blocks. Lock/unlock, the matrix endpoint and the scenario CSV are in place. The API and the browser preview are both checked against one shared 30-row fixture.
- 3.3 Risk assessment page: current and residual heatmaps, where a cell filters the scenario list; the legend says levels are qualitative. Scenario editor: inherent, current and residual side by side with live level chips, the residual warning, existing and additional controls, Ctrl/Cmd+S and an unsaved-changes guard.
- 3.4 Scenario gap → control (shared `GapControlModal`). Vulnerabilities with CVE/KEV references (row editor). Assets and vulnerabilities are in the sidebar per docs/12.
- 3.5 `GET /api/analytics/overview/` and the dashboard. The tiles (overdue controls, controls due within 30 days, high risks, expired evidence, evidence expiring within 30 days, my open assignments) each open their filtered list. The dashboard also shows requirement results, audits, current-level heatmaps, high risks, scenarios by treatment and controls by status.
- 3.6 `seed_demo --reset`, the demo-data endpoint, and first-run step 3 *Load demo data*. Demo data lives in two *Demo –* domains with five `@demo.local` users.
- 3.7 axe WCAG 2.1 A/AA suite on 20 screens, in light and dark: 0 violations, and it runs in CI. Fixes: heatmap cells and the account menu are named after their visible text, scrollable heatmaps are focusable regions, and a link inside a sentence is underlined. A responsive check at 360 and 768 px found every list scrolling sideways on phones (screen-reader-only table labels escaped their scroll box). Fixed for all tables.
- 3.8 README rewritten (clone → running app with demo data; every `make` command). `NOTICE.md` written. `make seed` runs in the stack, and `make e2e` turns on the test clock.
- E2E flows 1–6 all run in CI. The `e2e` job turns on `E2E_CLOCK_ENABLED` for its stack only, and compose defaults it to off.
- [`docs/api.md`](api.md) §3b covers the Phase 3 resources.

**Decided without asking (please review)**
1. Vulnerabilities use the same role-matrix row as assets.
2. Display scales map the stored values 0–4 to labels: `0-3` → 0,1,2,3,3; `1-4` → 1,2,3,4,4; `0-4` → 0…4; `1-5` → 1…5; `FIPS-199` → low, low, moderate, high, high.
3. Risk chips and heatmap cells take the theme's Low…Critical colour pairs by each level's position on its own matrix. The level name is always shown.
4. `?folder=` on the analytics endpoint for a domain the caller can't view is `400`, not an empty result.
5. Demo data is marked by the label `demo` and the *Demo –* domain names. Reloading deletes only that.
6. The dashboard always groups risk levels per matrix, even when there is only one.
7. `child_assets` is read-only. Parents are set on the supporting asset.
8. Turning a primary asset into a supporting one clears its objectives. Turning a supporting asset into a primary one clears its parents.
9. Scenario reference ids (`R-n`) count per domain, like the other reference ids.
10. The dashboard follows the domain chosen in the top bar, like every list.
11. New shared pieces: `RiskLevelChip`, `RiskHeatmap`, `CountBars` (one-hue bar list, values in text), `ReferencesField`. `CreateModal` gained `refs` and `onsaved`, and `AuditMetrics` gained `withScore`. The registry gained `showIf`, `shape` (objective/hours) and the column kinds `objectives`, `duration`, `references` and `risk`.
12. Evidence moved from *Controls & assets* to *Compliance* (docs/12). docs/12's *Assignments* item has no cross-audit list yet (OQ-25).
13. Recovery objectives are entered in hours and stored in seconds.
14. The project licence is left to the owner (OQ-24). No AGPL code was copied.

**Not done**
- No `LICENSE` file (OQ-24, owner's decision).
- The README timing run (DoD: ≤ 15 minutes on a clean host): done after G3, see the section above. A run on a really clean host is still for UAT 4.1.
- CI hasn't been confirmed on GitHub from this machine (no `gh`). Every CI step was run locally.

**Known open items** (from the UI check; 2 rounds, calibrated with one planted deviation, which it found)
1. The scenario editor's residual warning is a one-off coloured box (high-risk pair plus text). No other page has a warning box yet.
2. These were left as they are on purpose: rating stages as bordered boxes in a wider page (three columns), Delete in the scenario summary header, the dashboard's *Needs attention* tile row outside a card, right-aligned number columns, `h-14` heatmap cells, and reference rows keyed by position.

**Gate G3**
| Check | Result |
|---|---|
| E2E flows 1–6 | 8 tests green against the compose stack (flow 3 with its dashboard part) |
| a11y suite | 0 axe violations on 20 screens, light and dark |
| Analytics numbers for two scoped users | `test_analytics`: exact values for an analyst and a reader |
| Definition of Done (§17) | Met except: LICENSE (OQ-24) and the clean-host timing run (UAT 4.1) |

**Test results (local, 2026-12-23)**
```
backend$ ruff check, ruff format --check, mypy           -> clean
backend$ makemigrations --check, spectacular --validate --fail-on-warn -> clean
backend$ pytest --cov            512 passed, TOTAL 4727 stmts, 152 missed, 97%
frontend$ svelte-check           0 errors, 0 warnings
frontend$ pnpm run lint          clean
frontend$ vitest                 134 passed
frontend$ playwright (E2E 1-6 + axe light/dark)   12 passed
```

## Phase 2 — Libraries and compliance — 2026-12-22

Branch `phase-1-foundation`: 9577733 (2.1), 669212d (2.2), bf6f8de (2.3), 5278d25 (2.4), 4e59ba1 (2.5), df6fe42 (2.6, 2.7), 8246de6 (2.8), dd94299 (2.9), 9d06500 (2.10), 5ecce04 (E2E), and this report.

**Done**
- 2.1 Libraries: a JSON Schema for library files; upload, version rules (a duplicate or lower version is refused), import in one transaction with dependencies first, unload, and read-only library objects. YAML tags and aliases are refused without being run. Each refusal lists every problem it found.
- 2.2 The demo library *Demo Security Baseline* (16 requirements) is bundled and registered after every migrate. Catalog screens cover libraries, frameworks with their requirement tree, reference controls, threats and risk matrices.
- 2.3 Audits: creating one generates a requirement assessment for every requirement, honouring implementation groups. A baseline audit copies results, observations, linked controls and evidences.
- 2.4 Requirement assessments: validation, the metrics service, the done rule, lock/unlock (`403 Audit is locked.`), and the tree and metrics endpoints.
- 2.5 Audit list, audit page (metrics, requirement tree with result and status, lock), and the requirement page: a result segmented control, status, score, observation and reviewer flag; Ctrl/Cmd+S saves; unsaved changes are guarded.
- 2.6 Applied controls: prefill from a reference control, quadrant, overdue flag (`core.clock`, ADR-0006), a to-do endpoint, duplicate. The list flags an ETA once it has passed.
- 2.7 Gap → control: a (partially) non-compliant requirement offers "Create control from gap", which creates and links the control in one step.
- 2.8 Evidence and revisions. The type comes from the file's content (libmagic, with a fallback for ODF zips). HTML, SVG and HTML-looking content are refused. Files live under `ATTACHMENT_ROOT`, are never served by URL, and download through the API with `attachment`, `nosniff` and a sandbox CSP. Upload works from the requirement page.
- 2.9 Assignments: model, overlap rule, state machine with events, auditee gate, *My assignments*, and the audit's assignments page. See [`api.md` §3a.2](api.md).
- 2.10 Audit CSV export: one row per assessable requirement the caller may view, with section, links and review flag. Formulas are neutralised.
- [`docs/api.md`](api.md) §3a covers the Phase 2 resources, files and the assignment workflow.

**Decided without asking (the PO asked for Phases 2 and 3 to run without questions; please review)**
1. All new models live in `core`, one module per subject (`controls.py`, `evidence.py`, `assignments.py`, …), per Spec §4.2.
2. Requirement assessments are created only by their audit: `POST /api/requirement-assessments/` is 405.
3. Auditees reach evidence through their assignment: `POST requirement-assessments/<id>/upload-evidence/` creates the evidence and its first revision in the audit's domain. Auditees may also add revisions to evidence linked to their assigned requirements.
4. Assignees don't see an assignment while it is a draft; they see it once started.
5. Reopening a closed assignment is refused when one of its requirements is now in another open assignment, so the one-open-assignment rule always holds.
6. Assignees edit only result, score, observation, status, evidences and controls. The review fields are hidden from them, and the API refuses them with a 403 that names the allowed fields.
7. *My assignments* is in everyone's sidebar. Users whose only role is Auditee land on it after login and from `/`.
8. "Open" on an assignment goes to the audit page, which shows an auditee only their assigned requirements (the tree is pruned).
9. Drafts are created and deleted in the UI but not edited there. The API supports `PATCH` on a draft.
10. Shared pieces: `GapControlModal` (reused by risk scenarios in 3.4), `AssignmentCard`, `AssignmentStatusBadge`, `ConfirmModal`, `ResultBadge`, `SegmentedControl`, `AuditMetrics`, and `lib/utils/tree.ts`.
11. The registry gained `ColumnDef.danger`, `FieldDef.path` (JSON members), `ModelDef.duplicate` and `ModelDef.related`, plus static choices (quadrant).
12. Creating a control from a gap, or uploading evidence, no longer reloads the requirement page, so an unsaved result survives. E2E-3 found this.
13. Audit export columns: `ref_id, name, section, selected, result, status, score, observation, applied_controls, evidences, review_state, review_observation, updated_at`.

**Not done**
- E2E flows 1, 4 and 5, and the axe a11y run, belong to Phase 3 (Gate G3).
- CI hasn't been confirmed on GitHub from this machine (no `gh`). The new `e2e` job was run locally against the same compose stack (below).

**Known open items** (from the second UI check; two fix rounds is the limit)
1. On the assignments page, the requirements group's error and hint sit above the checkbox list, not below it. This is on purpose, so the error stays in view above a long list.
2. The requirements fieldset adds `gap-2` on top of its children's own margins, so that spacing is doubled.
3. A revision cell may wrap onto several lines in the evidence revision list. Kept, because a long file name is the information.

**Test results (local, 2026-12-22)**
```
backend$ uv run ruff check . && uv run ruff format --check .
All checks passed!
68 files already formatted
backend$ uv run mypy .
Success: no issues found in 49 source files
backend$ makemigrations --check, spectacular --validate --fail-on-warn   -> clean
backend$ pytest --cov            (Linux image, libmagic present)
354 passed
TOTAL 3566 stmts, 135 missed, 96%
core/assignments.py 100%  core/controls.py 100%  core/compliance.py 99%  iam/rbac.py 92%  core/files.py 92%
frontend$ pnpm run check   -> 0 ERRORS 0 WARNINGS
frontend$ pnpm run lint    -> clean
frontend$ pnpm exec vitest run
Test Files 8 passed (8)   Tests 101 passed (101)
frontend$ pnpm run test:e2e  (against the compose stack at https://localhost:8443)
3 passed (flows 2, 3, 6), 3 runs in a row
```

**Gate G2** (docs/07 §2)

| # | Check | Result |
|---|---|---|
| G2.1 | E2E flow 2: audit → assign → submit (a gap refused) → request changes → resubmit → close | `e2e/flow2-assignments.spec.ts` green, 3 runs in a row |
| G2.2 | E2E flow 3 without the dashboard: gap → control, overdue | `e2e/flow3-gap-control.spec.ts` green |
| G2.3 | E2E flow 6: evidence upload, download (same bytes), HTML-as-PDF refused | `e2e/flow6-evidence.spec.ts` green |
| G2.4 | Every invalid transition → 409, every unauthorised edit → 403/404 | `core/tests/test_assignments.py`: the full 30-cell transition matrix, actor gates, the auditee gate by state, field limits and lock; `iam/tests/test_access_oracle.py` with 30 assignment worlds |
| G2.5 | Library suite: load, schema reject, duplicate, missing dependency, unload in use, read-only | `library/tests/test_library.py` (22 tests), `core/tests/test_compliance.py::test_unload_blocked_while_an_audit_uses_the_framework` |

All five pass. **Gate G2 is passed; Phase 3 starts.**

## Phase 1 — Foundation — 2026-12-22

Branch `phase-1-foundation`: 54690e3 (backend), c2020be (ops), 1edeed7 (OQ-21/22), 27099b2 (frontend), c52e2f9 (UI-check fixes, frontend image, Caddy), b25bdb6 (CSV export, `docs/api.md`), 4c3bfef (Makefile).

**Done**
- 1.1 Repo layout per §4.2, settings from the environment, structlog with redaction of secrets, and a startup refusal of a missing or default `DJANGO_SECRET_KEY` when DEBUG is off.
- 1.2 Compose stack: PostgreSQL 18, backend, frontend and Caddy 2.11. Backend and frontend images run as non-root on read-only filesystems with health checks. Caddy sends CSP, HSTS, `X-Frame-Options: DENY` and `nosniff`. The Makefile provides `setup`, `db`, `migrate`, `up`, `down`, `test` and more. `/api/health/` and `/api/build/`.
- 1.3 IAM models: folders with closure, perimeters, users (Argon2), groups, roles, role assignments and PATs. Every domain gets its builtin roles and groups (for example *Acme - Analyst*).
- 1.4 The resolver `iam/rbac.py` is the single access path. `BaseModelViewSet` and `RBACPermissions` sit on top of it, with a startup check of scope fields. Lists are scoped, out-of-scope detail returns 404, and denied writes return 403. ADR-0008 closes the role-assignment escalation found while building it (OQ-22).
- 1.5 Auth: login with a throttle and identical failures (LG-01), logout, current-user (permissions by folder, LG-23), first-run, change-password, and PATs whose secret is shown once.
- 1.6 SvelteKit 3 BFF: an `HttpOnly`/`Secure` token cookie; the session hook and guard; login, logout and a three-step first run. The `/fe-api` proxy sends a method other than GET/HEAD/OPTIONS only from the app's own origin. It refuses path tricks (`%2e%2e`, `%5C`, `%2F%2F`) and drops `Set-Cookie`. `next` follows only NEXT_SAFE (LG-22).
- 1.7 Shell: the sidebar from `navData.ts` in the docs/12 order, with per-item visibility from permissions (LG-23). Top bar with breadcrumbs, title, domain switcher, theme (light/dark/system) and a user menu. A drawer below 1024 px. Paraglide en, with a fr stub (missing keys fall back to en). Error pages for 403, 404 and 500.
- 1.8 Generic CRUD from the registry in `crud.ts`: ModelTable (search, filters, sort, pagination, row actions by rights, loading/empty/error states), DetailView, ModelForm (superforms + zod; server errors on fields), CreateModal, and DeleteConfirmModal with cascade-info (folders need the name typed). Also choice endpoints and **CSV export** of every list: `GET /api/<resource>/export/csv/` keeps the list's scope and filters and neutralises formulas, and an "Export CSV" button in the list toolbar.
- 1.9 IAM screens through the generic CRUD: domains, perimeters, users (deactivate/activate), user groups (add/remove members), roles, role assignments.
- 1.10 Filtering labels, global settings, feature flags, the audit log (admin), and the `ref_id` generator (`PER-1`, …).
- 1.11 OpenAPI at `/api/schema/` (`spectacular --validate --fail-on-warn` is clean). [`docs/api.md`](api.md) covers authentication, scope rules, list conventions, CSV export and errors.
- UI: theme tokens P1 (Clear Blue) and P2 (dark), and semantic elements P3. All three were agreed with the frontend plan on 2026-12-22.

**Not done**
- **E2E-1 (Playwright) and the axe a11y run, light and dark, are not automated yet.** The exit gate was walked by script over HTTP (below), not in a browser. Contrast in dark mode, the scrim, and the toaster colours have not been checked on screen. The CI comment ties E2E and a11y to the seeded demo (WBS 3.6).
- First run step 3, "Load demo data", offers only *Skip*. The seed endpoint arrives with WBS 3.6.
- French holds only the stub keys; the remaining ~210 messages show in English.
- CI hasn't been confirmed on GitHub from this machine (no `gh`). Every CI command was run locally and passed (below).

**Known defects / open items** (left open after the second UI check; the limit is two fix rounds)
1. Settings → Access tokens: *Revoke* opens a dialog titled "Delete {name}?" with a *Delete* button and a "Deleted" toast. That is two names for one action. Fix: title, confirm and toast props on DeleteConfirmModal.
2. User menu → *Profile* opens `/settings/preferences`, which holds only theme and language. It needs either a real profile page or the label "Preferences".
3. A `?folder=` the user can't see is now ignored (fixed 2026-12-22, b25bdb6), but the active-filter chip still shows the raw id from the URL until the filter is cleared.
- OQ-21 (Analyst creating local reference controls and threats): **resolved 2026-12-22, PO: yes.** Domain managers and Analysts get add/change/delete on ReferenceControl and Threat in their domains; library objects stay read-only. The role matrix carries it now; it takes effect when the models land in WBS 2.1–2.2.
- Kept by decision: the audit log sits under Settings, because the docs/12 sidebar is binding. The Checkbox keeps its inline label.

**Fixed during the phase (worth knowing)**
- Caddy's site default was the bare `:8443`, for which Caddy's internal TLS cannot issue a certificate, so HTTPS failed. It is now `localhost:8443` (`CADDY_SITE` in `.env.example`).
- `make migrate` connected to a database nothing had started, so `make setup migrate up` failed on a fresh clone. `migrate` now depends on `db`, which waits until Postgres is healthy.

**Test results (local, 2026-12-22)**
```
backend$ uv run ruff check . && uv run ruff format --check .
All checks passed!
44 files already formatted
backend$ uv run mypy .
Success: no issues found in 34 source files
backend$ uv run python manage.py spectacular --validate --fail-on-warn --file …   -> exit 0
backend$ uv run pytest --cov
125 passed
TOTAL 1555 stmts, 97 missed, 94%     (gate >= 75)
iam/* + core/*: 94%                  (gate >= 85)    iam/rbac.py 91%
backend$ uv run pytest iam/tests/test_access_oracle.py iam/tests/test_role_matrix.py
46 passed
frontend$ pnpm run check   -> 0 ERRORS 0 WARNINGS
frontend$ pnpm run lint    -> All matched files use Prettier code style! (eslint clean)
frontend$ pnpm exec vitest run
Test Files 4 passed (4)   Tests 74 passed (74)
frontend$ pnpm run build && pnpm audit   -> built; no known vulnerabilities
```

**Gate checks: exit gate, on a fresh clone of the pushed branch, through Caddy at https://localhost:8443**

`make` isn't installed on the test machine, so the `setup`, `migrate` and `up` recipes were run line by line, as written.

| Check | Result |
|---|---|
| Fresh clone runs `make setup migrate up` | Pass: `.env` created with a generated secret, migrations applied, all four services healthy |
| Signed out, `/perimeters` | `303 /login?next=%2Fperimeters` |
| First run creates the admin, then closes | `303 …/first-run?step=2`; then `{"available":false}` |
| Admin creates domain Acme + perimeter "Office network" (and a second domain "Other" with "Other secret") | Pass |
| Analyst and reader put in *Acme - Analyst* / *Acme - Reader* | 200 each |
| Analyst sees only Acme's perimeters | API: `Office network`; UI: 1 row; CSV: 1 row |
| Reader sees only Acme's perimeters | API: `Office network`; UI: 1 row; CSV: 1 row |
| Admin sees both | `Office network, Other secret` |
| Reader PATCH | **403** |
| Analyst PATCH in own domain | 200 |
| Analyst GET of the other domain's perimeter | 404 |
| Cross-origin PATCH through `/fe-api` | 403 |
| `next=//evil.example` | lands on `/analytics` |
| Token cookie | `HttpOnly`, `Secure` |
| CSP, HSTS, X-Frame-Options, X-Content-Type-Options | all 4 present |
| Oracle and role-matrix tests | 46 passed |

**Next step:** start Phase 2 / S3 with WBS 2.1 (library JSON Schema, upload and import). Add Playwright E2E-1 and the axe run when the demo seed lands (WBS 3.6), and fix open items 1–2 alongside.

## Phase 0 — Readiness — 2026-12-21

**Done**
- 0.1 Blocking open questions OQ-01, OQ-03 and OQ-04 were resolved by the product owner (recorded earlier; ADR-0004).
- 0.2 Every stack version was checked against PyPI, npm and endoflife.date on 2026-12-21 and recorded in [ADR-0001](decisions/0001-stack-versions.md). This resolves OQ-02. Main choices: Python 3.14, Django 6.1, DRF 3.18, PostgreSQL 18, Node 26 LTS, **SvelteKit 3** / Svelte 5 / Vite 8, Tailwind 4, TypeScript 6.0, pnpm 12.
- 0.3 The workspace is a new repo, not the source repo (checklist below).
- 0.4 Draft demo library [`backend/library/demo/demo-security-baseline.yaml`](../backend/library/demo/demo-security-baseline.yaml): 4 sections (GOV, ACC, OPS, RES), 16 requirements, 10 reference controls, 6 threats, the 5×5 matrix. The Appendix B objects are kept verbatim. It is checked by `scripts/check_demo_library.py`.
- 0.5 CI skeleton [`.github/workflows/ci.yml`](../.github/workflows/ci.yml): hygiene (gitleaks, the RoleAssignment grep rule, the demo-library check) runs now. The backend job (ruff, mypy, makemigrations check, pytest on Postgres 18 with the coverage gates, spectacular validate, pip-audit) and the frontend job (lint, svelte-check, vitest, pnpm audit) switch on when `backend/pyproject.toml` and `frontend/package.json` exist.
- Wrote ADR-0002 … ADR-0007 in `docs/decisions/`. The pack already referred to them, but the files didn't exist.

**Not done**
- The product owner hasn't reviewed the demo library's synthetic content yet (OQ-11 stays open until then).
- CI hasn't run on GitHub yet; only local runs are recorded below. The CI jobs for building images, E2E and a11y come in S1 (WBS 1.2).
- The real library JSON Schema and loader are Phase 2 (FR-LIB-01). The Phase 0 check is structural only.

**Known defects / risks**
- drf-spectacular 0.30 and pytest-django 4.14 don't declare Django 6.1 support yet. S1 has to prove they work, or fall back to Django 6.0 (ADR-0001).
- TypeScript is held at 6.0.x because typescript-eslint only supports `<6.1`.

**0.3 checklist (§18.1): new repo, not the source repo**
| Check | Result |
|---|---|
| Repo root | `c:\Users\onlys\triopticks`, remote `github.com/subas-007/trioptix.git` (was `subas-007/triopticks`) |
| Not `ciso-assistant-community` | Pass: different name and remote, and the only history is this pack |
| No `enterprise/` directory | Pass: `find . -name enterprise` returns nothing |
| No source branding | Pass: `grep -rli "ciso-assistant\|intuitem"` returns no files |
| No copied source code | Pass: the repo holds only docs, the synthetic library, two check scripts and CI |

**Test results (local, 2026-12-21)**
```
$ uv run --no-project --with pyyaml python scripts/check_demo_library.py
counts: {'sections': 4, 'requirements': 16, 'reference_controls': 10, 'threats': 6, 'matrices': 1}
OK
# negative check: a copy with grid[4][4] changed and a broken parent_urn
FAILED (4 errors)   -> exit 1
$ sh scripts/check_single_access_path.sh
single-access-path: OK
# negative check: a planted backend/core/_probe.py with RoleAssignment.objects -> exit 1
$ docker run rhysd/actionlint:1.7.12 -no-color        -> exit 0 (no findings)
$ docker run ghcr.io/gitleaks/gitleaks:v8.30.1 dir /repo --redact
INF no leaks found
```

**Gate checks**
- G0 "pipeline green on empty repo": green locally; the GitHub run is pending the push.
- No remaining Phase 0 blocking questions (OQ-02 resolved).

**Next step:** have the product owner review the demo-library content (OQ-11). Then start Phase 1 / S1: slice 1.1 (repo layout, env settings, structlog redaction, secret-key check), and the Django 6.1 compatibility proof for drf-spectacular and pytest-django.
