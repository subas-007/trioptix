# 14 — Release 3 plan

Spec §1.4 lists an R3 column per area, marked *optional*. The rule for R2/R3 asks for a phase plan
with scope and exit gate per row before any of it is built. This is that plan.

**Start condition.** Release 1 is accepted (2026-12-24, [uat/r1-signoff.md](uat/r1-signoff.md)) and
release 2 is on `main`. On the owner's instruction (2026-12-24) R3 is planned and built in one go,
without questions; decisions are recorded here, in ADRs and in the CHANGELOG.

**Already delivered** (requested by the owner after Gate G3, see release 3 in the CHANGELOG):
quantitative risk (FAIR analysis, the R3 "CRQ" item), the generic API integration hub (the base
for the R3 Jira/ServiceNow item), third-party governance (vendors, reviews, findings: the base for
the third-party portal).

**Rules that hold for every phase**
- Licences (§2): write the code; no AGPL code, nothing from `enterprise/`. New libraries only under
  MIT, BSD, Apache-2.0, PSF or similar, each recorded in `NOTICE.md` and ADR-0001's table.
- The single access path (§6, SC-04): every new object is read through `rbac.viewable_ids` and
  checked by the role matrix and the access oracle. Public links (tokens) give access to one
  object only, expire, can be revoked, are stored hashed and throttled.
- Off by default: anything that sends data out of the host (SSO, connectors, the assistant, Kafka)
  does nothing until an administrator configures it.
- Each phase: model → API → tests → UI → E2E, a CHANGELOG entry (done / not done / checks), the
  full backend and frontend checks and a browser run, committed on branch `r3-advanced`.

## Order

| Phase | Area (§1.4 row) | Scope |
|---|---|---|
| R3-0 | Hardening (carry-over) | Visitor IP to the API, server text in French, notification choices per event |
| R3-1 | IAM | Two-factor sign-in (TOTP, security keys/passkeys), SSO (OIDC, SAML), SCIM provisioning |
| R3-2 | Compliance | Quick forms, third-party portal, auditor pre-read |
| R3-3 | Risk | Business impact analysis (BIA), EBIOS RM studies |
| R3-4 | Controls | Jira and ServiceNow tickets on the integration hub |
| R3-5 | Reporting | Custom metrics, Power BI data feed |
| R3-6 | Libraries | Library builder |
| R3-7 | Platform | MCP server, AI assistant, Kafka events |

The order puts what fixes or secures the present first (R3-0, R3-1), then what extends modules
that exist (third parties, risk, connectors, reporting), and last what adds the most new moving
parts (R3-7).

## R3-0 Hardening

**Scope**
- **Visitor IP.** The web app's server sends the visitor's address to the API
  (`X-Forwarded-For` from `event.getClientAddress()`; adapter-node reads it from Caddy with
  `ADDRESS_HEADER=X-Forwarded-For`, `XFF_DEPTH=1`). The API is not published outside the compose
  network, so only Caddy and the web app can set the header. Login, password-reset, invitation and
  upload-link throttles then count per visitor.
- **Server text in French.** Django i18n for what the server writes: its own API error messages,
  the emails and the report files (XLSX/PDF headings, CSV headers stay machine-stable in English).
  The language comes from `Accept-Language` (the web app already sends the chosen language) for
  requests, and from the recipient's saved language for emails and worker jobs. Switching the
  language in the account menu saves it to the user's preferences.
- **Notification choices.** Per event kind, a user chooses in-app and email separately
  (preferences); defaults keep today's behaviour.

**Exit gate**
1. Through the web app, two visitors with different addresses have separate login throttles; a
   header sent by a browser to the web app cannot choose the address (`XFF_DEPTH=1`).
2. An API error, an email and an XLSX report come out in French for a French user; a test fails
   if a French catalogue entry is missing.
3. Turning off email for one event stops that email only; in-app stays.

## R3-1 Sign-in (IAM)

**Scope**
- **TOTP.** A user enrols an authenticator app (secret shown as a QR code and text, confirmed
  with a code) and gets ten single-use recovery codes (stored hashed). Sign-in then asks for a
  code after the password: the password step answers with a short-lived, single-use challenge,
  never a token. Codes are checked with a ±1 step window, each code used once, attempts throttled.
- **Security keys and passkeys (WebAuthn)** as a second factor, registered and removed by the user.
- **Policy.** An administrator can require two-factor sign-in for everyone: a user without it is
  sent to enrolment after the password and can do nothing else. An administrator can reset a
  user's second factors (audit-logged).
- **SSO, OIDC.** Authorization code flow with PKCE and a nonce, against one configured provider
  (issuer discovery, client id, secret stored encrypted like the hub's). The ID token is verified
  (signature from the provider's keys, issuer, audience, expiry, nonce). Users are matched by
  verified email; optional creation on first sign-in into a chosen group. SSO users skip the local
  second factor (the provider owns it); local password sign-in can be turned off for everyone but
  administrators.
- **SSO, SAML 2.0.** Service provider with signed assertions required, audience and recipient
  checked, replay refused; metadata exported for the identity provider.
- **SCIM 2.0.** `/api/scim/v2/` Users and Groups (Groups map to teams), filtering on `userName`
  and `displayName`, PATCH, deactivation instead of deletion; a dedicated bearer token created by
  an administrator.

**Exit gate**
1. With TOTP on, the password alone never returns a token; a wrong, reused or late code is
   refused; a recovery code works once.
2. With the policy on, a user without a second factor can reach only enrolment.
3. OIDC: a valid sign-in works; a bad signature, wrong audience, expired token, wrong nonce or
   reused state is refused (tests with a local key set). SAML: a valid signed response works; an
   unsigned, altered, expired or replayed one is refused.
4. SCIM: create, find by filter, patch and deactivate a user; group membership follows; the
   token can do nothing outside `/scim/v2/`.
5. Role matrix and oracle green; axe clean on the new screens.

## R3-2 Third parties and audits (Compliance)

**Scope**
- **Quick forms.** A short questionnaire (the R2-4 question types) built in the app, sent to
  anyone by a link; answers come back with the computed score. Reusable as templates.
- **Third-party portal.** From a vendor review, send a questionnaire to the vendor contact. The
  vendor opens the link without an account, answers, attaches files, saves a draft and submits.
  The review shows the answers and score; the analyst can send it back for changes. Links expire
  and can be revoked.
- **Auditor pre-read.** From an audit, create a read-only link for an external auditor: summary,
  results per section, requirements with observations, and (if chosen) evidence downloads. Every
  view and download is logged; the link expires and can be revoked.

**Exit gate:** a link opens only its own form, review or audit; after expiry or revocation it
answers 404; submitted answers are read-only for the sender; the pre-read shows exactly what the
audit page shows for that audit and nothing else; every access is logged.

## R3-3 Resilience and EBIOS RM (Risk)

**Scope**
- **BIA.** An analysis per perimeter: for each primary asset, the impact at each time point
  (1 h, 4 h, 1 day, 3 days, 1 week, 1 month; configurable) on the matrix's impact scale. The
  maximum tolerable downtime is the last point before impact reaches the tolerance. Compared with
  each asset's recovery objectives (RTO, RPO, MTD): a gap shows when the objective is longer than
  the tolerable downtime. Report as XLSX.
- **EBIOS RM.** A study in five workshops, using the method's public structure (ANSSI, open
  licence); no guide text is copied: 1) scope, business values, supporting assets, feared events
  with severity, security baseline; 2) risk origins and target objectives, rated and selected;
  3) ecosystem stakeholders (dependency, penetration, maturity, trust → threat level) and
  strategic scenarios; 4) operational scenarios with likelihood; 5) treatment: the study creates a
  risk assessment with one risk scenario per operational scenario, linked back.

**Exit gate:** the tolerable downtime and gaps equal hand-computed fixtures; an EBIOS study's
workshop 5 produces the risk scenarios with the severity and likelihood of the study; both pass
the role matrix and oracle.

## R3-4 Connectors (Controls)

**Scope:** Jira (Cloud and Data Center REST) and ServiceNow (Table API) as hub connection types.
From an applied control, a finding or an incident: *Create ticket* (summary, description, link
back); the ticket's key, link and status show on the object, refreshed by the worker every
15 minutes and on demand. Optional rule per connection: when the ticket is done, set the control
to *Active*. Same address guard, timeout and encrypted secrets as the hub.

**Exit gate:** create and refresh against recorded responses; a failure is shown and never loses
the object's change; nothing is sent until a connection is configured; the address guard holds.

## R3-5 Reporting

**Scope**
- **Custom metrics.** A metric is a count, sum or average over one of a fixed list of objects,
  with filters chosen from that object's fields, a target and a direction (higher or lower is
  better). Computed for the viewer's scope; a daily snapshot keeps the history; shown as tiles
  with a trend on the dashboard.
- **Power BI feed.** Read-only datasets (audits, requirement results, applied controls, risk
  scenarios, vendors, metric history) as flat JSON and CSV at `/api/feeds/…`, authenticated with a
  personal access token and scoped like every list. A guide with the Power Query to paste.

**Exit gate:** a metric equals the same count from the list with the same filters; a reader sees
only their scope in metrics and feeds; the feed works with a PAT and refuses without one.

## R3-6 Library builder (Libraries)

**Scope:** a draft library edited in the app: metadata, requirement tree (add, move, delete,
reorder), reference controls, threats, links between them, implementation groups, and an optional
risk matrix. Start from scratch or from a copy of a stored library. Validated with the same
schema as an upload; publishing stores it as the next version (and offers the update of R2-5).
Export as YAML.

**Exit gate:** a published draft equals the same library uploaded as YAML; an invalid draft cannot
be published and says why; publishing a new version keeps the results of audits that use it.

## R3-7 MCP server, AI assistant, events (Platform)

**Scope**
- **MCP server.** A small separate program (`tools/mcp-server`, Python, the official MCP SDK) that
  speaks MCP over stdio or HTTP and calls the Trioptix REST API with the user's personal access
  token: search and read objects, dashboard and X-ray, create and update applied controls and
  evidence links. It holds no data and sees only what the token's user sees.
- **AI assistant.** A chat panel in the app that answers questions about the user's own data. Off
  until an administrator sets an API key; the screen says that questions and the data the
  assistant reads are sent to the model provider. Read-only tools only, each going through the
  same access rules as the API; answers link to the objects they cite.
- **Kafka.** When `KAFKA_BOOTSTRAP_SERVERS` is set, every event that can go to a webhook is also
  published to a topic, from the worker, with the webhook's JSON body.

**Exit gate:** the MCP server's tools return only what the token can see (tested against the API);
the assistant cannot read outside the user's scope and cannot change anything (tests with a
scripted model); with Kafka configured an event arrives on the topic (test against a fake
producer; a real broker in a compose profile for manual checks).
