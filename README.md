# Trioptix

Self-hosted, API-first governance, risk and compliance (GRC) platform: domains, roles and teams,
framework libraries, audits with assignments and evidence, applied controls, assets, risk assessments
with heatmaps, vulnerabilities, patches and threat intelligence, third-party governance (vendors,
reviews, findings), an API integration hub, customisable forms, and a dashboard with an executive
overview.

- **People:** invitations, password reset by email, teams that can own controls and take
  assignments; in-app and email notifications, and webhooks for other tools.
- **Risk:** risk acceptances, security exceptions, incidents with a timeline, findings assessments.
- **Compliance:** questions with a computed score, assessment reviews, campaigns, and audit reports
  in CSV, Excel and PDF (results per section, gaps with their controls).
- **Libraries:** updates that carry existing results across, and mapping sets that infer results
  from one framework to another.
- **Controls and evidence:** policies, a Kanban board, a calendar of due dates, upload links for
  people without an account, and a zip of evidence files.
- **Quality checks:** records that look done but miss something, such as a compliant requirement
  with no evidence or a control with no owner.
- **Languages:** English and French.

**Frameworks:** NIST CSF 2.0, SP 800-53 Rev. 5 (with its baselines, for FISMA), SP 800-37 (RMF),
SP 800-61, CMMC 2.0, the HIPAA Security Rule, GDPR, NIS2 and DORA are bundled. Copyrighted standards
(ISO/IEC 27001 and 27701, SOC 2, CIS Controls, CSA CCM, PCI DSS, COBIT, HITRUST, NERC CIP) come as
spreadsheet templates to fill from your licensed copy and upload. Risk scenarios can also be
quantified with a FAIR analysis (expected annual loss and a loss exceedance curve).

**Status:** on `main`: release 1 (phases 1–3), the seven product-owner requests, release 3
(frameworks, import kit, FAIR) and the specification's release 2, phases R2-1…R2-7
([plan](docs/13-R2-Plan.md)). Release 1 acceptance is recorded in
[`docs/uat/r1-signoff.md`](docs/uat/r1-signoff.md): accepted by the product owner on 2026-12-24.
See [`docs/CHANGELOG.md`](docs/CHANGELOG.md).
The engineering documents are in [`docs/`](docs/00-INDEX.md) and the API reference in
[`docs/api.md`](docs/api.md).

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
| `make e2e` | the Playwright flows (16, the axe accessibility suite among them) against the stack; set `E2E_ADMIN_EMAIL` and `E2E_ADMIN_PASSWORD` to an administrator |
| `make uat` | the UAT dry run of docs/10 on a fresh, separate stack (`https://localhost:9443`, removed afterwards); writes `docs/uat/uat-log.md` |
| `make lint` | ruff, mypy, prettier, eslint, svelte-check |
| `make schema` | export and validate the OpenAPI schema to `docs/openapi.yaml` |

## Layout

```
backend/    Django 6 + DRF API: iam (users, domains, roles), library, core (audits, controls,
            evidence, assets, risk, analytics, reports), governance (risk acceptances, exceptions,
            incidents), notifications (in-app, email, webhooks), secops (patches, threat
            intelligence), vendors, integrations (API hub), customization (form schemas),
            global_settings; a Huey worker runs the background jobs
frontend/   SvelteKit web app; the browser talks only to it, and it proxies the API (/fe-api);
            its text is in messages/en.json and messages/fr.json
docs/       specification pack, ADRs, API reference, changelog
```

## Configuration

Every setting is in `.env` (see `.env.example`). Production checklist: `DJANGO_DEBUG=False`
(the default), a long random `DJANGO_SECRET_KEY`, real `POSTGRES_PASSWORD`, `APP_URL`/`ORIGIN` and
`CADDY_SITE` set to the public host name, `DEMO_DATA_ENABLED=False`, and `EMAIL_HOST` with its
`EMAIL_*` settings and `DEFAULT_FROM_EMAIL` pointed at your mail server. `E2E_CLOCK_ENABLED` must stay
off outside test stacks. Set `INTEGRATIONS_KEY` so the API hub's stored secrets do not depend on
`DJANGO_SECRET_KEY`, and leave `INTEGRATIONS_ALLOW_PRIVATE_NETWORKS=False` unless the hub must reach
internal scanners.

## Licence

Apache License 2.0: see [`LICENSE`](LICENSE). Bundled frameworks and third-party components keep
their own terms, listed in [`NOTICE.md`](NOTICE.md).
