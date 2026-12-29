# 15 — After release 3: gaps, production readiness, security

Releases 1, 2 and 3 cover every row of Spec §1.4. This plan covers what is left before Trioptix runs
for real:
- the gaps the earlier releases left (P1);
- what an operator needs to run, back up and upgrade it (P2);
- a security pass over the whole application (P3).

**Start condition.** Release 3 is on `main` (PR #7, 2026-12-25). On the owner's instruction
(2026-12-25) P1–P3 are planned and built in one go, without questions. Decisions are recorded
here, in ADRs and in the CHANGELOG.

**Not in this plan**
- **P4, live checks.** These need accounts only the owner can provide: single sign-on and SCIM
  against a real identity provider, Jira and ServiceNow instances, an Anthropic key and a Kafka
  broker. They come after P3, when the accounts exist.
- **Bundled mapping sets** between frameworks. Each published mapping's licence must be checked
  first (Spec §2.5). A library can still carry its own.
- **French.** Frozen on the owner's decision of 2026-12-24.

**Rules that hold for every phase**
- **Licences (§2):** write the code; no AGPL code and nothing from `enterprise/`. New libraries and
  tools are allowed only under MIT, BSD, Apache-2.0, PSF or a similar licence. Each one goes into
  `NOTICE.md` and ADR-0001's table.
- **The single access path (§6, SC-04):** every new object is read through `rbac.viewable_ids`
  and checked by the role matrix and the access oracle.
- **Each phase:**
  - model → API → tests → UI → E2E;
  - a CHANGELOG entry (done / not done / checks);
  - the full backend and frontend checks and a browser run;
  - committed on branch `p-hardening`.

## Order

| Phase | Scope |
|---|---|
| P1-1 | Risk assessment reviews (Spec §6.9) |
| P1-2 | Enclaves (Spec §6.1, folder type `EN`) |
| P1-3 | Questions in the import kit |
| P1-4 | The flow4 E2E flake |
| P2-1 | Backup and restore |
| P2-2 | Deployment: certificates, host name, upgrades |
| P2-3 | Monitoring: health, worker heartbeat, metrics, logs |
| P2-4 | Load test with large data |
| P3-1 | Security scans in CI |
| P3-2 | Security review |
| P3-3 | Fixes from the review |

P1 finishes the product. P2 makes it operable. P3 runs last, so the review covers the whole of it,
P1 and P2 included.

## P1-1 Risk assessment reviews

Spec §6.9: *"ComplianceAssessmentReview / RiskAssessmentReview: states created, submitted,
validated, changes_requested, deprecated. When reviewers are defined, the assessment can be set to
done only after every reviewer has validated it. Editing the assessment deprecates the existing
reviews."*

R2-4 built this for audits only. P1-1 builds it for risk assessments, with the same rules:
- **Going into review.** When a risk assessment goes to `in_review`, each named reviewer gets a
  review waiting for them. A validation from an earlier round stays validated.
- **Deciding.** Only that reviewer decides a review: they validate it, or ask for changes with a
  note.
- **Out of date.** These make the live reviews out of date:
  - any edit to the risk assessment beyond its status;
  - any change to its scenarios: create, edit or delete.
- **Done.** With reviewers named, the risk assessment can be set to `done` only when each reviewer
  has a live, validated review. This can't be forced.
- **Notifications.** New events: `risk_assessment.review_requested` (sent to the reviewers) and
  `risk_assessment.review_decided` (sent to the authors), on the existing channels: in the app,
  by email and to webhooks.
- **UI.** A reviews panel on the risk assessment page, the same as on an audit.

**Exit gate**
- Tests cover:
  - a review round;
  - out of date after an edit, after each kind of scenario change, and after deletion;
  - `done` refused while a validation is missing, with the names;
  - only the reviewer decides;
  - the role matrix row and the oracle.
- An E2E flow covers it.

## P1-2 Enclaves

The spec gives the folder type `EN` ("enclave, R3") and no more. It is designed here.

**An enclave is a restricted area inside a domain.** It holds records whose access is decided on
the enclave itself, for example a sensitive investigation or an M&A project.

**Shape**
- An enclave's parent is a domain.
- An enclave contains no folders: no domains and no other enclaves.
- It holds the same kinds of records as a domain.
- The type is chosen when the folder is created and doesn't change.
- An enclave can move to another domain. Nothing can move under an enclave.

**Access**
- A recursive role assignment made on a domain or on the root doesn't reach the records inside
  the enclaves beneath it. This holds for every role, Administrator included.
- Only a role assignment that names the enclave itself reaches its records.
- An inherited role still reaches the enclave as a container: its name, description and place.
- As built (ADR-0009), stricter than first written: only a role inherited from the root reaches the
  enclave's role assignments, user groups and folder settings. So only an administrator can grant
  access to an enclave, every grant is recorded in the audit log, and a domain manager of the
  parent cannot let themselves in.
- This lives in `rbac._grants`, the one place grants are worked out. Lists, dashboards, metrics,
  feeds, the assistant and the MCP tools follow it with no change of their own.

**UI**
- On the domains page you can create an enclave as well as a domain.
- An enclave is marked as such, with a short line on who can see its records.

**Exit gate**
- Tests cover:
  - an inherited role, Administrator included, sees the enclave but none of its records;
  - a role on the enclave sees its records;
  - the dashboard and metrics totals of the parent domain leave the enclave out for a viewer
    without a role on it;
  - the shape rules (parent, no children, no moving under it);
  - the oracle extended to enclaves.
- An E2E flow covers it.

## P1-3 Questions in the import kit

The R3 import kit reads the Library, Requirements and Groups sheets. A framework that needs
questions must still be written in YAML.

P1-3 adds an optional **Questions** sheet, with one row per choice:

| requirement_ref_id | question_id | text | type | choice_id | choice_label | result | score |
|---|---|---|---|---|---|---|---|

- Rows that share `requirement_ref_id` and `question_id` make one question. Its text and type come
  from the question's first row.
- A `text` question takes one row with the choice columns empty.
- The result is checked by the same rules as YAML questions (`core.questions.validate_questions`).
- Every error gives the sheet and row number.
- The templates the kit downloads gain an empty Questions sheet, explained on the Read me sheet.

**Exit gate**
- Tests cover a workbook with every question type, the error rows, and a round trip: the workbook
  gives the same library as the YAML.

## P1-4 The flow4 E2E flake

flow4 (risk) failed now and then in earlier browser runs, and the cause was never found.

1. Run it repeatedly until it fails, with traces on.
2. Find the cause and fix the test or the app.
3. If it doesn't fail in 20 runs, record that, and keep the trace setting so the next failure
   leaves evidence.

**Exit gate:** 20 runs in a row pass, or the cause is recorded with its fix.

## P2-1 Backup and restore

**What is backed up:** the database, the evidence files (the `attachments` volume) and a manifest.
The manifest gives:
- the date;
- the application version and the last migration;
- a SHA-256 checksum of each file.

The `jobs` volume holds only the queue and isn't needed. Caddy's certificates are issued again.

**Commands**
- `make backup` writes `backups/<UTC timestamp>/`, holding `db.dump` (`pg_dump -Fc`),
  `attachments.tar.gz` and `manifest.json`. The stack stays up.
- `make restore BACKUP=backups/<dir>`:
  1. checks the checksums;
  2. stops the app services;
  3. restores the database into an empty one, and the files;
  4. starts the stack, which runs any newer migrations.

  It refuses a backup whose last migration is newer than the code.
- Both run as POSIX shell scripts (`scripts/backup.sh`, `scripts/restore.sh`), so cron can run
  them.
- The operations guide (P2-2) covers keeping copies off the host and how often to back up.

**Exit gate**
- A round-trip test (`scripts/test_backup.sh`), also run in CI:
  1. seed;
  2. back up;
  3. wipe the volumes;
  4. restore;
  5. compare the row counts of every table and the checksums of every file;
  6. sign in.
- Refusing a newer backup, and a corrupt file, is tested too.

## P2-2 Deployment: certificates, host name, upgrades

- **Certificates.** Caddy takes its certificate setting from `CADDY_TLS`:
  - `internal`: the default, a local certificate as today;
  - an email address: Let's Encrypt, by ACME;
  - a certificate path and a key path: your own certificate.
- **Behind a load balancer.** With `CADDY_TLS=off`, Caddy serves plain HTTP. The trusted proxy is
  then the balancer, with the forwarded-hop rule of R3-0.
- **A production check.** `python manage.py check --deploy`, plus Trioptix's own checks, runs at
  startup when `DJANGO_DEBUG=False` and logs a warning for each of these:
  - demo data on;
  - the test clock on;
  - a default or short secret key;
  - `INTEGRATIONS_KEY` empty;
  - mail not set;
  - `APP_URL` not on HTTPS.
- **The operations guide** (`docs/16-Operations.md`) covers:
  - requirements and sizing;
  - a first install on a server;
  - the production `.env`;
  - certificates;
  - backups;
  - an upgrade: back up, pull, `make up`, migrations run on start, check health;
  - rolling back: restore the backup taken before the upgrade;
  - logs, monitoring and the alerts to set.

**Exit gate**
- The stack starts with each `CADDY_TLS` form; for ACME, the setting is checked with
  `caddy validate`, since there's no public name.
- The production check warns on each item it covers.
- An upgrade from the `main` of release 3 to this branch is run on a copy of the data and
  recorded.

## P2-3 Monitoring

- **`/api/health/`** stays the open liveness check: the database answers.
- **Worker heartbeat.** A periodic job writes the time every minute. `/api/health/ready/` adds
  these checks:
  - the worker is alive (heartbeat under 3 minutes old);
  - migrations are applied;
  - the evidence volume can be written.

  It answers 503 with the failing check named, and no other detail.
- **`/api/health/metrics/`** gives Prometheus text, only with `METRICS_TOKEN` as a bearer token,
  and is off while that's empty. (As built: not `/api/metrics/`, which is the release 3 metrics
  API.)
  - queue length;
  - heartbeat age;
  - readiness, unapplied migrations, active users, webhook deliveries by state, records by kind.

  No personal data and no record names. As built, request counts and durations by route are left
  out: the API runs in several worker processes, so in-process counters would each see a part.
  Caddy's own metrics, or the load balancer's, measure requests better.
- **Logs.** `LOG_FORMAT=json` gives one JSON object per line, for a log collector. Each line
  carries the request id, which is also returned in an `X-Request-ID` header.
- The compose health checks use `/api/health/ready/` for the worker.

**Exit gate**
- Tests cover:
  - ready fails on a stale heartbeat, pending migrations, or a read-only volume;
  - metrics are refused without the token, and their format;
  - JSON logs carry the request id.

## P2-4 Load test

- **`python manage.py seed_load --scale N`** fills a separate **Load –** domain at scale 1 with:
  - 10 000 applied controls;
  - 2 000 assets;
  - 50 audits on NIST SP 800-53 (about 1 000 requirements each, so 50 000 requirement
    assessments);
  - 1 000 risk scenarios;
  - 5 000 pieces of evidence (with no files);
  - 200 users with roles.

  It is refused unless demo data is on. Removing it is one command.
- **`scripts/load_test.py`** (httpx, already a dependency of the tools) times the main screens:
  - every list's first page, filtered and sorted;
  - the dashboard and the executive view;
  - an audit's requirement tree;
  - X-rays, metrics, a report export.

  Each runs as an administrator and as a domain user, 20 times. It records p50 and p95.
- **Targets:** p95 under 1 s for lists, the dashboard and the requirement tree, and under 10 s for
  exports. Slow ones are fixed: indexes, `select_related`/`prefetch_related`, aggregates in SQL.
- **Query counts are pinned in tests,** so a list page makes the same number of queries for 10
  rows and for 1 000.

**Exit gate**
- The results table is in the CHANGELOG, before and after the fixes.
- Every target is met, or the gap is recorded with its cause.
- The query-count tests pass.

## P3-1 Security scans in CI

| Scan | Tool (licence) | Fails the build on |
|---|---|---|
| Python dependencies | pip-audit (Apache-2.0) | any known vulnerability with a fix |
| Python code | bandit (Apache-2.0) | medium severity and above, unless marked with a reason |
| JavaScript dependencies | `pnpm audit` (already in CI) | high and above |
| Secrets in the repository | gitleaks (MIT) | any finding |
| Container images | Trivy (Apache-2.0) | critical and high, with a fix |

- The scans run on every push and pull request, and once a week on `main`.
- An accepted finding is listed in a file with its reason and a review date.

**Exit gate:** every scan runs in CI and passes on this branch, with each accepted finding
explained.

## P3-2 Security review

A written review (`docs/17-Security-Review.md`) of the whole application. It reads the code against
each area below, and each one is tried by hand or by a test:

- **Sign-in:** sessions, cookie flags, CSRF, password rules and reset, lockout and throttles,
  two-step sign-in, single sign-on (signature checks, replay, audience), SCIM tokens, personal
  access tokens.
- **Access:** the single access path, the role matrix, enclaves, assignee access, object-level
  checks on every action, and the ids accepted in requests (scoped related fields).
- **Public links:** evidence requests, invitations, questionnaires, auditor pre-reads. For each:
  token entropy, hashing, expiry, revocation, throttles, and what one link can reach.
- **Input:** uploads (type, size, zip bombs, file names), YAML and spreadsheet imports, markdown
  rendering (XSS), CSV export (formula injection), the search filters.
- **Outbound:** webhooks, the integration hub, Jira and ServiceNow, single sign-on metadata, the
  assistant, Kafka. For each: the SSRF guard, timeouts, and secrets at rest and in logs.
- **The browser:** the security headers, the Content-Security-Policy (today
  `script-src 'unsafe-inline'`), clickjacking, the proxy (`/fe-api`).
- **Operations:** secrets in `.env`, the default settings, the containers (non-root, read-only),
  backups (they hold everything, so they say how to protect them).

Each finding gets:
- a severity (critical, high, medium, low);
- what was seen;
- a fix, or an accepted risk with its reason.

**Exit gate:** the review covers every area above, and every finding has a fix or a recorded
decision.

## P3-3 Fixes

- Fix every critical, high and medium finding.
- Fix a low finding when the fix is small, or record why not.
- Each fix comes with a test that fails without it.
- Planned already: a Content-Security-Policy without `'unsafe-inline'` scripts, using SvelteKit's
  hashes or nonces.

**Exit gate**
- No critical, high or medium finding is open.
- The scans pass.
- The full checks and a browser run pass.
- The review records every fix.
