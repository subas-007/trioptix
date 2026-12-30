# 17 — Security review (P3-2)

**Scope.** The whole application on branch `p-hardening` (Release 3 plus P1 and P2), read against each
area in [15-Hardening-Plan.md](15-Hardening-Plan.md) §P3-2. Each area was tried by a test, by hand
in a browser run, or both. The automated scans (P3-1) run in CI and are not repeated here.

**Result.** One medium finding (DNS rebinding) and one low finding (shared address space) were
found and fixed. The planned CSP change is done. No critical, high or medium finding is open.
Two low findings are accepted, with reasons.

**Offensive test (P5, 2026-12-29).** The application was then attacked from outside and as signed-in
users with few rights, with scanners and by hand ([below](#offensive-test-p5)). It found one medium
finding (password spraying) and three low ones, all fixed (SR-08 to SR-11), and four low ones
accepted with reasons (SR-12 to SR-15). No critical or high finding was found.

| Severity | Open | Fixed | Accepted |
|---|---|---|---|
| Critical | 0 | 0 | 0 |
| High | 0 | 0 | 0 |
| Medium | 0 | 3 | 0 |
| Low | 0 | 6 | 6 |

## Findings

| # | Severity | Area | What was seen | Decision |
|---|---|---|---|---|
| SR-01 | Medium | Outbound | The SSRF guard resolved a host name, checked the addresses, then let httpx resolve it again to connect. A name with a short TTL could answer with a public address to the check and an internal one to the connect (DNS rebinding). Webhooks, the integration hub, Jira and ServiceNow, and SSO metadata were all affected. | **Fixed.** `integrations.client.guarded_transport()` resolves at connect time, refuses if any answer is internal, and connects to the address it checked. TLS still verifies the certificate against the host name. Proxies from the environment are ignored, because a proxy would bypass the check. All three outbound modules use the guard. Test: `integrations/tests/test_rebinding.py`. |
| SR-02 | Medium | Browser | The CSP allowed `script-src 'unsafe-inline'`, so an injected inline script would have run. | **Fixed.** SvelteKit now sends the page CSP (`csp.mode: 'auto'` in `frontend/vite.config.ts`) with a fresh nonce on each rendered page. `script-src` is `'self'` plus that nonce, and `object-src 'none'` was added. Caddy sets the same policy, with no inline scripts allowed at all, only on responses that carry no CSP (`header ?Content-Security-Policy`). Test: UAT-OPS-02 now requires the nonce on `/login` and fails if `unsafe-inline` appears in `script-src`. |
| SR-03 | Low | Outbound | `_ip_allowed` refused private, loopback, link-local, reserved, multicast and unspecified addresses. It did not refuse shared address space (100.64.0.0/10, carrier-grade NAT), which `is_private` does not cover. | **Fixed.** An address must also be `is_global`. The private-network switch (`INTEGRATIONS_ALLOW_PRIVATE_NETWORKS`) still opts in to internal targets, and cloud metadata stays refused even then. Test: a parametrised case for `100.64.0.1`. |
| SR-04 | Low | Operations | The images carried tools the application never uses: pip, ensurepip and a setuptools copy in the backend image, and npm with its bundled node-tar in the frontend image. They held known CVEs. | **Fixed in P3-1.** These tools are removed from the final images, and Trivy now fails the build on fixable high and critical findings. |
| SR-05 | Low | Browser | `style-src` keeps `'unsafe-inline'`. Svelte transitions and the charts set `style` attributes, and nonces cannot cover attributes. | **Accepted.** Injecting a style cannot run code. Scripts, the vector that matters, are locked down (SR-02). We will revisit this if the chart library drops inline styles. |
| SR-06 | Low | Public links | The per-link throttle counts calls per address *and* token. Someone trying many different tokens is counted once per token. | **Accepted.** Tokens are 256-bit (`secrets.token_urlsafe(32)`) and stored only as SHA-256 digests, so guessing one is not feasible. The throttle protects a link someone already holds, which is its purpose. |
| SR-07 | Low | Operations | Backups were not encrypted by the scripts. | **Fixed (2026-12-29).** With `BACKUP_PASSPHRASE` or `BACKUP_PASSPHRASE_FILE`, the dump and the files are encrypted as they are written, using AES-256-GCM in authenticated chunks and a key from scrypt (`core/backup_crypto.py`). Nothing unencrypted reaches the disk. A restore decrypts both files in full as a check before it changes anything. Without a passphrase a backup is still written in clear (`umask 077`) and the script says so. [16-Operations.md](16-Operations.md) §4. Tests: `core/tests/test_backup_crypto.py` (wrong passphrase, changed byte, reordered or cut-short chunks) and the encrypted round of `make test-backup`. |
| SR-08 | Medium | Sign-in | The lockout counted failures per client address *and* email. One address could try a common password on every account (password spraying): 30 accounts tried, none refused. Many addresses could share out the guesses on one account. | **Fixed.** Two more counters in the same 15-minute window: `LOGIN_MAX_FAILURES_PER_CLIENT` (30) from one address over all emails, and `LOGIN_MAX_FAILURES_PER_ACCOUNT` (20) on one email from all addresses. A successful sign-in does not clear them. Unknown emails count the same, so a refusal does not reveal accounts. Wrong current passwords in `change-password` count against the account, so a stolen session cannot guess its way to the password. Tests: `iam/tests/test_auth.py` (spraying, shared-out guesses, change-password). |
| SR-09 | Low | Access | `GET /api/third-party/overview/` answered visitors who were not signed in. Its `permission_classes` named only the feature-flag check, which replaced the default sign-in check. It returned only zeros, since the visibility filter gives a visitor nothing, but it showed whether the module was on. | **Fixed.** The view requires a sign-in. A new test (`core/tests/test_anonymous_access.py`) calls every documented route with every method as a visitor and fails on any answer but 401, 403, 404 or 405. It also fails if a view becomes public without being added to its list. It found this route when run against the old code. |
| SR-10 | Low | Reconnaissance | `GET /api/schema/` gave anyone the full map of the API (429 paths, 1.6 MB). | **Fixed.** The schema needs a token (`SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"]`). Help in the web app links to it through `/fe-api`, which adds the token. Test: `test_the_api_schema_needs_a_sign_in`. |
| SR-11 | Low | Supply chain | The CI workflow used actions by tag (`actions/checkout@v7.0.1`). Whoever controls an action's repository could move the tag to other code. | **Fixed.** Each action is pinned to the commit its tag named on 2026-12-29, with the version as a comment. |
| SR-12 | Low | Information | `GET /api/health/ready/` is public and says which checks pass (database, migrations, evidence storage, worker). | **Accepted.** Load balancers and orchestrators need it without a token. It shows true or false only: no versions, names or addresses. |
| SR-13 | Low | Information | Every signed-in user can list all accounts' names and emails, including people in other domains. | **Accepted, by design.** Owner and assignee pickers need it. Users without the right to manage users get the directory form (id, email and names only); a user with no role sees only itself. |
| SR-14 | Low | Availability | The limits of SR-08 can block people who did nothing wrong. Anyone who knows an email can lock that account's password sign-in for 15 minutes. People who share one public address (an office behind NAT) share the client limit, so 30 failures among them block them all, correct passwords included. | **Accepted.** It is the usual price of stopping spraying and shared-out guessing. The window is short, and single sign-on is not affected. Both limits can be raised (`LOGIN_MAX_FAILURES_PER_ACCOUNT`, `LOGIN_MAX_FAILURES_PER_CLIENT`). |
| SR-15 | Low | Outbound | When a webhook or connection is refused by the SSRF guard (SR-01), the delivery error names the internal address the host resolved to. | **Accepted.** Only administrators, who set those addresses, see it, and it tells them why the call was refused. |

## Areas checked

### Sign-in
- **Sessions and cookies.** The session and CSRF cookies are `Secure` whenever `DEBUG` is off. The
  frontend's token cookie is `httpOnly` and `SameSite=Lax`, and `Secure` follows the request protocol.
  API tokens (knox) expire after `AUTH_TOKEN_TTL` and stop refreshing at
  `AUTH_TOKEN_AUTO_REFRESH_TTL`. Checked by tests and in the browser.
- **CSRF.** Django checks CSRF against `CSRF_TRUSTED_ORIGINS = [APP_URL]`. SvelteKit's form-action
  origin check is on, with no trusted cross-origin hosts. The BFF (`/fe-api`) forwards only to the
  API's own origin.
- **Passwords.** Hashed with Argon2, with PBKDF2 kept only to read old hashes. Validators require at
  least 12 characters and reject common, all-numeric and too-similar passwords. A reset link lasts one
  hour and is single-use (Django's token), with at most 5 requests an hour. The reset response is the
  same whether or not the address exists.
- **Lockout.** After 5 failures in 15 minutes, sign-in for that address and client is refused. Since P5 there are also limits per client over all accounts and per account over all clients (SR-08). The
  counters live in the shared database cache, so every gunicorn worker sees them (ADR-0003).
- **Two-step sign-in.** A TOTP code cannot be replayed: the last accepted step is stored. A challenge
  allows only a few attempts. WebAuthn uses a 64-byte challenge.
- **Single sign-on.** OIDC uses PKCE, `state` and `nonce`, and checks the audience and issuer. SAML
  checks the signature, issuer, audience, time window and `InResponseTo`, with a replay key per
  assertion. Metadata is fetched through the guarded transport (SR-01).
- **SCIM and personal access tokens.** Both are random and stored only as SHA-256 digests, shown
  once and revocable. Personal access tokens last at most `PAT_MAX_DAYS` (365).

### Access
- **The single access path.** Every list and object goes through `rbac.viewable_ids`. The role
  matrix and the access oracle tests (SC-04) cover every model, including those P1 added.
- **Enclaves.** P1-3 made the rule stricter: only roles inherited from the root can manage an
  enclave's role assignments, groups and folder. Tests cover the refusal paths.
- **Assignee access and object-level checks.** Every custom action re-checks the object through the
  same path. Related ids in requests are scoped, so an id the user cannot see is refused as if it did
  not exist.
- **Query counts** (P2-4) found no N+1 queries. Their fixes keep the visibility filters
  (`visible_acceptances(user)`).

### Public links
Evidence requests, invitations, questionnaires and auditor pre-reads all use the same pattern:
- a 256-bit token, shown once and stored as a SHA-256 digest;
- an expiry, and revocation by the owner;
- a per-link throttle (`SHARED_LINK_CALLS_PER_HOUR`, see SR-06);
- one link reaches only its own object: the view looks the link up by digest and never takes an
  object id from the visitor.

### Input
- **Uploads.** The type comes from the file's bytes (libmagic), not the client's header. The kinds
  are allow-listed; executable headers and HTML are refused. Size limits are
  `ATTACHMENT_MAX_SIZE_MB` and `EVIDENCE_ZIP_MAX_MB`. File names are sanitised on the way in and in
  `Content-Disposition`. Downloads are `nosniff`, carry a `sandbox` CSP, and open inline only for
  raster images.
- **Spreadsheets.** The declared sizes inside the archive bound what is read (zip-bomb guard), and
  imports stop at `MAX_ROWS`.
- **YAML.** Libraries are read with `yaml.safe_load` only.
- **Rendering.** The frontend has no `{@html}`: every value is text-escaped by Svelte. The assistant
  is told to answer in plain text, and its answer is rendered as text.
- **CSV export.** Cells that start with `=`, `+`, `-`, `@`, a tab or a carriage return are neutralised
  (`csv_cell`).
- **Search filters.** Filter fields are declared per view (django-filter), and search and ordering
  use DRF's backends over declared or serialised fields only, so no arbitrary field lookups come
  from the query string. Every filtered list still goes through the single access path.

### Outbound
| Path | SSRF guard | Timeouts | Secret at rest | In logs |
|---|---|---|---|---|
| Webhooks | guarded transport, no redirects, size cap | `INTEGRATIONS_TIMEOUT_SECONDS` | signing secret sealed | redacted |
| Integration hub, Jira, ServiceNow | guarded transport, no redirects, size cap (`INTEGRATIONS_MAX_RESPONSE_KB`) | same | credentials sealed (`integrations/crypto.py`) | redacted |
| SSO metadata and token endpoints | guarded transport | same | client secret sealed | redacted |
| Assistant | fixed Anthropic host from the SDK; no address taken from users | 120 s, 2 retries | API key sealed (`assistant.models`) | not logged |
| Kafka | broker list set by the operator in `.env`, not by users | `KAFKA_TIMEOUT_SECONDS` | `.env` only | not logged |

The log redaction processor (`config/logging.py`) masks any key containing `password`, `token`,
`secret`, `authorization` or `cookie`, at every depth.

### The browser
- **Headers.** HSTS (one year, sub-domains), `nosniff`, `Referrer-Policy: same-origin`,
  `X-Frame-Options: DENY` and `frame-ancestors 'none'`, so the app cannot be framed (clickjacking).
  UAT-OPS-02 checks these on the app, the login page and the API.
- **CSP.** See SR-02 and SR-05.
- **The proxy (`/fe-api`).** It refuses cross-origin writes (`isProxyAllowed`) and unsafe paths
  (`isProxyPathSafe`). It always prefixes the path with the configured API address, so it never
  follows a URL from the request and cannot be used as an open proxy. The session token stays on the
  server and is added to the forwarded request there.

### Operations
- **Secrets.** They live in `.env`, which git ignores and gitleaks scans for. `check --deploy`, run by
  `startup.sh`, warns about a default or short `SECRET_KEY`, `DEBUG` on, wildcard hosts and missing
  TLS settings (W001–W007, P2-2).
- **Defaults.** `DEBUG` is off and demo data is disabled unless the operator turns them on.
  `/api/health/metrics/` returns 404 until `METRICS_TOKEN` is set.
- **Containers.** They run as non-root users on read-only root filesystems, with writable volumes
  only for data. Build tools are removed from the final images (SR-04).
- **Backups.** Encrypted with a passphrase (SR-07). The passphrase is read from the environment or a file, never from the command line.
- **Proxy trust.** Caddy trusts `X-Forwarded-For` only from `CADDY_TRUSTED_PROXIES` and passes the
  resolved client address on. The throttles therefore count the real client, and a visitor cannot
  set their own address.

## Offensive test (P5)

**When and what.** 2026-12-29, on a fresh stack built from `p-hardening` (`https://localhost:9443`,
production settings, `DEBUG` off), with the UAT data and three accounts made for the test: a Reader
and an Analyst in their own domain, and a user with no role. Everything else lived in domains those
accounts must not see.

**Static.** Bandit at every severity, Semgrep (Django, Python, OWASP Top 10, TypeScript,
JavaScript, secrets, Docker and Compose rules), pip-audit, `pnpm audit` and gitleaks over the whole
git history (110 commits). Only SR-11 came out of them. The other hits were checked and are not
problems: SHA-1 is the TOTP algorithm RFC 6238 names, `random` drives simulations, `escape` writes
XML rather than reading it, and the "passwords" are messages. Pillow's open advisory is the one
already accepted (no fixed version yet).

**Dynamic.** Scripts in the style of an attacker, kept outside the repository, against the running stack:

| Attack | Result |
|---|---|
| Every route and method called as a visitor | Refused, except the public sign-in and link routes, the schema (SR-10) and the third-party overview (SR-09) |
| Every object of 50 collections, as the Reader, the Analyst and the user with no role: read, change, delete and each object action, on objects of other domains | All refused (404), none leaked |
| Writing as a Reader; creating in, or moving an object to, another domain; setting `id` or `created_at` | Refused or ignored |
| Raising one's own rights: `is_superuser`, groups, role assignments, domains, SCIM tokens, global settings | Refused |
| Brute force with a forged `X-Forwarded-For` | The forged hop is ignored, so the lockout holds |
| Password spraying and shared-out guessing | Not refused: SR-08. After the fix, the same client was refused (429) once its failures reached the limit |
| Telling accounts apart by sign-in time, the reset form or invitations | Same answer and time (42 ms either way) |
| Open redirect after sign-in (`//host`, `/\host`, encoded forms, a tab) and on logout | Each goes to an internal page |
| Host header and `X-Forwarded-Host` on password reset | The link always uses `APP_URL` |
| CORS from another origin, `TRACE`, admin pages, `.env`, `.git`, source maps, Swagger | None served |
| Cross-site form posts and proxy writes | 403 |
| Proxy paths: `..`, `%2e%2e`, `//host`, `http://host`, CRLF | Refused |
| Uploads: HTML, HTML named `.png`, SVG with script, a PNG polyglot, XHTML, an executable, `../` and quote tricks in the name | Refused by content type; names cleaned; downloads have `nosniff`, `sandbox` and `attachment` |
| `javascript:`, `data:` and `vbscript:` links in every URL field, the references list and evidence links | Refused |
| SSRF from webhooks and connections: metadata address, loopback, `0`, hex and decimal forms, IPv6-mapped, DNS names that point inside, container names, shared address space, `file:` and `gopher:` | All refused when sending |
| A YAML alias bomb as a library | Refused before parsing |
| CSV formula injection in exports | Neutralised |
| Tokens after logout, password reset and deactivation | Refused (401) |
| Personal access token lifetimes of 0, -1 and 100000 days; a token in the query string | Refused |
| Second sign-in step: a garbage challenge, reusing an enrolment challenge to skip a step the account already has | Refused |
| Session cookie | `HttpOnly`, `Secure`, `SameSite=Lax` |
| SAML: XML entities and network loads; a second or unsigned assertion | The parser resolves no entities and no network; only the one signed assertion is read |

**Left for live checks (P4).** Single sign-on against a real identity provider, and the outbound calls
to Jira, ServiceNow, Anthropic and Kafka, need those accounts. Their code paths were read and their
guards tested here.
