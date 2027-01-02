# Trioptix

Self-hosted, API-first governance, risk and compliance (GRC) platform: domains, roles and teams,
framework libraries, audits with assignments and evidence, applied controls, assets, risk assessments
with heatmaps, vulnerabilities, patches and threat intelligence, third-party governance (vendors,
reviews, findings), an API integration hub, customisable forms, and a dashboard with an executive
overview.

- **Sign-in:** two-step sign-in (authenticator app or security key, with recovery codes), single
  sign-on with OIDC or SAML, and SCIM to provision users from your identity provider.
- **People:** invitations, password reset by email, teams that can own controls and take
  assignments; in-app and email notifications, and webhooks for other tools.
- **Risk:** risk acceptances, security exceptions, incidents with a timeline, findings assessments.
- **Resilience:** business impact analysis (the impact of an outage over time for each primary
  asset, the maximum tolerable downtime, recovery objectives) and EBIOS RM studies, following the
  method's public structure.
- **Third parties:** questionnaires sent by link, answered by the vendor without an account, with a
  computed score; a read-only link that lets an external auditor see an audit before fieldwork.
- **Compliance:** questions with a computed score, assessment reviews, campaigns, and audit reports
  in CSV, Excel and PDF (results per section, gaps with their controls).
- **Libraries:** updates that carry existing results across, and mapping sets that infer results
  from one framework to another; a library builder to write or copy a library in the app, publish
  it as a new version and export it as YAML.
- **Controls and evidence:** policies, a Kanban board, a calendar of due dates, upload links for
  people without an account, and a zip of evidence files.
- **Quality checks:** records that look done but miss something, such as a compliant requirement
  with no evidence or a control with no owner.
- **Dashboard:** one reading order (what needs you first, then compliance, risk and controls, then
  the executive trends), shown by role and permission; every count opens its list, filtered, and a
  heatmap cell opens the scenarios it counts.
- **Metrics:** custom metrics with a daily history and dashboard tiles, and data feeds that Power BI
  and other tools read with a personal access token.
- **Integrations:** Jira and ServiceNow tickets raised from controls, incidents and findings; every
  webhook event can also be published to Kafka.
- **AI:** an optional assistant that answers questions about your records, reading only what the
  person asking may see. It is off until an administrator adds an Anthropic API key; once on, each
  question and the records read to answer it are sent to Anthropic. An MCP server in
  [`tools/mcp-server`](tools/mcp-server/README.md) lets AI tools use the API with a personal
  access token.
- **Language:** English only. The French translation was removed on the owner's decision
  (2026-12-24).

**Frameworks:** NIST CSF 2.0, SP 800-53 Rev. 5 (with its baselines, for FISMA), SP 800-37 (RMF),
SP 800-61, CMMC 2.0, the HIPAA Security Rule, GDPR, NIS2 and DORA are bundled. Copyrighted standards
(ISO/IEC 27001 and 27701, SOC 2, CIS Controls, CSA CCM, PCI DSS, COBIT, HITRUST, NERC CIP) come as
spreadsheet templates to fill from your licensed copy and upload. Risk scenarios can also be
quantified with a FAIR analysis (expected annual loss and a loss exceedance curve).

**Status:** on `main`: release 1 (phases 1–3), the seven product-owner requests, release 3
(frameworks, import kit, FAIR), the specification's release 2, phases R2-1…R2-7
([plan](docs/13-R2-Plan.md)), its release 3, phases R3-0…R3-7 ([plan](docs/14-R3-Plan.md)), and the
hardening phases P1–P3 and P5 ([plan](docs/15-Hardening-Plan.md)): production readiness, encrypted
backups, a security review and an offensive security test. Also on `main`: the user reference
guide, the installation package, and the dashboard redesign (two design critiques, their fixes and a
polish pass). Release 1 acceptance is recorded in
[`docs/uat/r1-signoff.md`](docs/uat/r1-signoff.md): accepted by the product owner on 2026-12-24.
See [`docs/CHANGELOG.md`](docs/CHANGELOG.md).
The engineering documents are in [`docs/`](docs/00-INDEX.md) and the API reference in
[`docs/api.md`](docs/api.md). Who the product is for and the principles it is designed by are in
[`PRODUCT.md`](PRODUCT.md); the design system (colours, type, spacing, components and their rules)
is in [`DESIGN.md`](DESIGN.md).

## Install from the package

To install Trioptix on a server or a computer without building it, download the installation
package (`trioptix-<version>.tar.gz` for Linux and macOS, `.zip` for Windows), unpack it and run
`./install.sh` (Windows: `install.ps1`). It needs only Docker. The installer asks how people will
reach Trioptix: this computer only, the office network, a public host name with a free
certificate, your own certificate, or behind a load balancer. Then it writes the settings with new
secrets, starts Trioptix and creates the first administrator. A `trioptix` command starts, stops,
backs up, restores and upgrades it. The package carries its own guide,
[`INSTALL.md`](packaging/bundle/INSTALL.md). To build the package: `sh packaging/build-bundle.sh`
([packaging/README.md](packaging/README.md)).

## Run it (a few minutes)

To run it you need only Docker with Compose v2 and `make`. For development you also need Python 3.14
with [uv](https://docs.astral.sh/uv/) and Node 24+ with pnpm.

```sh
git clone https://github.com/subas-007/trioptix.git && cd trioptix
make up     # creates .env with random secrets, then PostgreSQL, API, web app and Caddy on https://localhost:8443
```

`make up` returns once every service is healthy. On a first run most of the time goes into
downloading the base images (about 0.5 GB) and building the two app images. Measured on
2026-12-23 from a fresh clone, with nothing cached but the base images: 53 seconds from
`make up` to a healthy stack.

Open <https://localhost:8443>. Your browser warns about the certificate: Caddy issues a local one
(`tls internal`). The first visit opens **First run**:

1. create the administrator;
2. create the first domain and perimeter;
3. **Load demo data** (or skip it).

Instead of step 1 you can set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` before `make up`.

Demo data can also be loaded or reset from the command line: `make seed`. It needs
`DEMO_DATA_ENABLED=True` and a `DEMO_PASSWORD`, which is the password of the five demo users
(`manager@demo.local`, `analyst@demo.local`, …). Demo data lives in its own **Demo –** domains;
reloading replaces it and leaves everything else alone.

**Email.** With `EMAIL_HOST` empty (the default) no mail is sent; notifications still appear in the
app, and invitation and upload links are shown once on screen. To read mail locally, set
`EMAIL_HOST=mailpit` and start with `docker compose --profile dev up -d`: mail then shows at
<http://localhost:8025>.

**Using it.** The [user reference guide](docs/user-guide/README.md) walks through every page,
step by step, with screenshots.

## Commands

| Command | What it does |
|---|---|
| `make env` | create `.env` from `.env.example` with random secrets (`make up` and `make setup` run it; an existing `.env` is kept) |
| `make setup` | install backend and frontend dependencies for development; create `.env` |
| `make up` / `make down` / `make logs` | full stack behind Caddy on https://localhost:8443 |
| `make seed` | load or reset the demo data in the running stack |
| `make db` / `make migrate` | PostgreSQL only (port 5432 on localhost), then migrations, for local development |
| `make dev` | API on :8000 and the web app with hot reload on :5173 (after `make db migrate`) |
| `make test` | backend tests with the coverage gate, then frontend unit tests |
| `make e2e` | the Playwright flows (23, the axe accessibility suite among them) against the stack; set `E2E_ADMIN_EMAIL` and `E2E_ADMIN_PASSWORD` to an administrator |
| `make uat` | the UAT dry run of docs/10 on a fresh, separate stack (`https://localhost:9443`, removed afterwards); writes `docs/uat/uat-log.md` |
| `make backup` | the running stack's database, evidence files and a manifest, in `backups/<UTC time>/`; encrypted when `BACKUP_PASSPHRASE` or `BACKUP_PASSPHRASE_FILE` is set ([docs/16](docs/16-Operations.md) §4) |
| `make restore BACKUP=backups/<dir>` | checks a backup, then **replaces** the stack's data with it (asks first; refuses a damaged backup, one from a newer version, or a wrong passphrase) |
| `make test-backup` | back up, wipe, restore and compare, on a separate stack |
| `make lint` | ruff, mypy, prettier, eslint, svelte-check |
| `make schema` | export and validate the OpenAPI schema to `docs/openapi.yaml` |

## Layout

```
backend/    Django 6 + DRF API: iam (users, domains, roles), library, core (audits, controls,
            evidence, assets, risk, analytics, reports), governance (risk acceptances, exceptions,
            incidents), notifications (in-app, email, webhooks, Kafka), secops (patches, threat
            intelligence), vendors, questionnaires (forms by link, vendor portal), resilience
            (business impact analysis), ebios (EBIOS RM studies), integrations (API hub, Jira,
            ServiceNow), reporting (metrics, data feeds), assistant (AI assistant), customization
            (form schemas), global_settings; a Huey worker runs the background jobs
frontend/   SvelteKit web app; the browser talks only to it, and it proxies the API (/fe-api);
            its text is in messages/en.json
packaging/  the installation package: installer, management command, build script
tools/      mcp-server (a separate program that exposes the API to AI tools over MCP), and
            libraries (builds the bundled framework libraries from the publishers' files)
docs/       specification pack, ADRs, API reference, changelog, user guide
PRODUCT.md  who the product is for, and its design principles
DESIGN.md   the design system: tokens and the rules that govern them
```

## Configuration

Every setting is in `.env` (see `.env.example`). Production checklist: `DJANGO_DEBUG=False`
(the default), a long random `DJANGO_SECRET_KEY`, real `POSTGRES_PASSWORD`, `APP_URL`/`ORIGIN` and
`CADDY_SITE` set to the public host name, `DEMO_DATA_ENABLED=False`, and `EMAIL_HOST` with its
`EMAIL_*` settings and `DEFAULT_FROM_EMAIL` pointed at your mail server. `E2E_CLOCK_ENABLED` must stay
off outside test stacks. Set `INTEGRATIONS_KEY` so the API hub's stored secrets do not depend on
`DJANGO_SECRET_KEY`, and leave `INTEGRATIONS_ALLOW_PRIVATE_NETWORKS=False` unless the hub must reach
internal scanners.

To publish events to Kafka, set `KAFKA_BOOTSTRAP_SERVERS`, plus `KAFKA_TOPIC` and the
`KAFKA_SECURITY_PROTOCOL` and SASL settings your broker needs; `docker compose --profile kafka up -d`
starts a local broker. Single sign-on, SCIM, Jira, ServiceNow and the AI assistant are set up in
the app, under **Settings**, by an administrator. Their passwords and keys are stored encrypted
with `INTEGRATIONS_KEY`; SCIM tokens are stored only as a hash.

Going live is covered in [docs/16-Operations.md](docs/16-Operations.md): certificates
(`CADDY_TLS`), running behind a load balancer, backups, upgrades, and monitoring
(`/api/health/ready/`, plus Prometheus metrics with `METRICS_TOKEN`). At start, `check --deploy`
warns about a setting that is unsafe in production. Set `BACKUP_PASSPHRASE_FILE` so backups are
encrypted, and keep the passphrase apart from them: a backup cannot be restored without it.

Failed sign-ins are limited for each address and account together, and also, over 15 minutes, to
`LOGIN_MAX_FAILURES_PER_CLIENT` (30) from one address across all accounts and
`LOGIN_MAX_FAILURES_PER_ACCOUNT` (20) on one account from all addresses. If many people sign in
from one shared address, such as an office network, raise the first. The API schema needs a
sign-in.

The security review, including the offensive test of 2026-12-30 (attacks as an outsider and as
users with few rights; no critical or high findings, the medium and low ones fixed or accepted with
a reason), is in [docs/17-Security-Review.md](docs/17-Security-Review.md).

## Licence

Apache License 2.0: see [`LICENSE`](LICENSE). Bundled frameworks and third-party components keep
their own terms, listed in [`NOTICE.md`](NOTICE.md).
