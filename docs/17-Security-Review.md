# 17 — Security review (P3-2)

**Scope.** The whole application on branch `p-hardening` (Release 3 plus P1 and P2), read against each
area in [15-Hardening-Plan.md](15-Hardening-Plan.md) §P3-2. Each area was tried by a test, by hand
in a browser run, or both. The automated scans (P3-1) run in CI and are not repeated here.

**Result.** One medium finding (DNS rebinding) and one low finding (shared address space) were
found and fixed. The planned CSP change is done. No critical, high or medium finding is open.
Two low findings are accepted, with reasons.

| Severity | Open | Fixed | Accepted |
|---|---|---|---|
| Critical | 0 | 0 | 0 |
| High | 0 | 0 | 0 |
| Medium | 0 | 2 | 0 |
| Low | 0 | 3 | 2 |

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
- **Lockout.** After 5 failures in 15 minutes, sign-in for that address and client is refused. The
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
