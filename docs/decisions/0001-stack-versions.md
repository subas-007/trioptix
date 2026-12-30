# ADR-0001 — Stack versions for R1

- **Status:** Accepted (tech lead), 2026-12-21. Resolves OQ-02.
- **Spec:** §3 ("use the latest stable patch of each major version listed … check every version against the package registry … if a listed major doesn't exist or isn't stable, use the newest stable major, record it in an ADR, and don't mix major versions").

## Context

§3 names minimum majors (Django 5.2+, SvelteKit 2+, Python 3.12+, PostgreSQL 16+). It also notes that the source product uses Django 6.x and SvelteKit 3.x. Phase 0 task 0.2 requires checking every entry against its registry before Phase 1.

Versions were read on **2026-12-21** from PyPI (`/pypi/<pkg>/json`), the npm registry (`dist-tags.latest`, `engines`, `peerDependencies`) and endoflife.date (runtimes). The supported framework versions of the Django add-ons come from their PyPI `Framework :: Django ::` classifiers.

## Decision

Use the majors below. Lockfiles (`uv.lock`, `pnpm-lock.yaml`) pin exact patches when the scaffold is created in S1. During R1, Renovate (or manual updates) may move **patch and minor versions only** within these majors. Changing a major needs a new ADR.

### Runtimes and infrastructure

| Component | Major chosen | Latest patch on 2026-12-21 | End of support | Why |
|---|---|---|---|---|
| Python | **3.14** | 3.14.11 | 2030-10 | Spec says 3.12+; the source uses 3.14. 3.15 (3.15.3) is stable and wheels exist for `psycopg-binary` and `argon2-cffi-bindings`, but it is only 2 months old. Revisit at G1. |
| PostgreSQL | **18** | 18.7 | 2030-11 | Spec says 16+. 19.0 came out 2026-11-19 and is still at .0; 18 is the newest mature major. |
| Node.js | **26 LTS** | 26.15.1 | 2029-04 | Active LTS since 2026-10-28. Satisfies SvelteKit 3 (`>=22.17`), Vitest 5 and ESLint 10. |
| Caddy | **2** | 2.11.9 | — | As specified. |
| uv | 0.14 | 0.14.0 | — | Pre-1.0: pin the exact version in CI. |
| pnpm | **12** | 12.30.1 | — | Newest major. Pin it with `packageManager` in `package.json`. |

### Backend (PyPI)

| Package | Major chosen | Latest | Django support declared | Notes |
|---|---|---|---|---|
| Django | **6.1** | 6.1.4 | — | Spec says 5.2 LTS or newer; the source uses 6.x. 6.1 is supported until 2027-12-31, after R1 ends. Upgrade to 6.2 LTS (April 2027) after R1 sign-off. |
| djangorestframework | 3.18 | 3.18.3 | 5.2, 6.0, 6.1 | Spec says 3.16+. |
| drf-spectacular | 0.30 | 0.30.0 | up to 6.0 | ⚠ It does not declare 6.1 yet. S1 must run `spectacular --validate --fail-on-warn` on 6.1 before going further (see Consequences). |
| django-filter | 26 | 26.2 | 5.2, 6.0, 6.1 | |
| django-rest-knox | 6 | 6.0.0 | 5.2, 6.0, 6.1 | Needs DRF ≥ 3.16. |
| argon2-cffi | 25 | 25.1.0 | — | |
| django-auditlog | 3 | 3.4.3 | 4.2 … 6.1 | |
| python-magic | 0.4 | 0.4.27 | — | Needs the system `libmagic1` in the image. Windows hosts develop through Docker. |
| structlog | 26 | 26.1.0 | — | |
| django-structlog | 12 | 12.0.0 | 5.2, 6.0, 6.1 | |
| gunicorn | 27 | 27.0.1 | — | |
| psycopg (with `[binary]`) | 3.3 | 3.3.10 | — | PostgreSQL driver (not named in §3; needed for PostgreSQL). |
| huey | 3 | 3.5.5 | — | R2 only. Not installed in R1. |
| webauthn | 3.1 | 3.1.0 | — | R3-1 security keys. BSD-3-Clause; brings cbor2 (MIT), pyOpenSSL (Apache-2.0), pyasn1 (BSD-2-Clause). |
| segno | 1.6 | 1.6.6 | — | R3-1 QR code for authenticator apps. BSD-3-Clause, no dependencies. |
| PyJWT (with `[crypto]`) | 2.15 | 2.15.1 | — | R3-1 OpenID Connect ID-token checks. MIT. |
| signxml / lxml | 5.6 / 6.2 | 5.6.1 / 6.2.1 | — | R3-1 SAML. Apache-2.0 / BSD-3-Clause; signxml brings tsp-client (Apache-2.0) and certifi (MPL-2.0, already present through httpx). |
| anthropic | 2.25 | 2.25.0 | — | R3-7 AI assistant. Apache-2.0, the official SDK; brings pydantic (MIT), httpx2 (BSD-3-Clause), jiter (MIT), opentelemetry-api (Apache-2.0). Off until an administrator sets a key. |
| kafka-python | 3.0 | 3.0.13 | — | R3-7 event publishing. Apache-2.0, pure Python. Imported only when `KAFKA_BOOTSTRAP_SERVERS` is set. |
| mcp (tools/mcp-server only) | 2.4 | 2.4.1 | — | R3-7 MCP server, a separate program. MIT, the official SDK. Not a backend dependency. |
| pytest / pytest-django / pytest-cov | 9 / 4 / 7 | 9.2.0 / 4.14.0 / 7.1.0 | pytest-django declares up to 6.0 | ⚠ Same check as drf-spectacular: the S1 test run on 6.1 is the evidence. |
| ruff / mypy | 0.17 / 2 | 0.17.8 / 2.5.0 | — | Pin ruff exactly (pre-1.0). |
| django-stubs / djangorestframework-stubs | 6.1 / 3.18 | 6.1.3 / 3.18.2 | 6.1 | Keep these matched to the Django and DRF minors. |
| pip-audit / pre-commit | 2 / 4 | 2.10.1 / 4.7.0 | — | |
| PyYAML / jsonschema | 6 / 4 | 6.0.5 / 4.26.0 | — | The library loader uses `yaml.safe_load` only (§8.7). |

### Frontend (npm)

| Package | Major chosen | Latest | Constraint that decided it |
|---|---|---|---|
| @sveltejs/kit | **3** | 3.5.3 | Spec says "2+". 3.0.0 has been stable since 2026-10-01, and the source uses 3.x. Newest stable major. |
| svelte | **5** (runes) | 5.63.0 | Kit 3 needs `^5.57.1`. |
| @sveltejs/adapter-node | 6 | 6.0.7 | Peer `@sveltejs/kit ^3`. |
| @sveltejs/vite-plugin-svelte / vite | 7 / **8** | 7.3.3 / 8.4.5 | Kit 3 needs `vite ^8.0.12`. |
| typescript | **6.0** | 6.0.3 (7.1.2 is the newest) | ⚠ Kit 3 accepts `^6.0.0 \|\| ^7.1.0`, but typescript-eslint 8.76 accepts `<6.1.0`. **6.0.x** is the only range that satisfies both. Move to 7.x only when typescript-eslint supports it. |
| tailwindcss / @tailwindcss/vite | **4** | 4.3.5 | Accepts vite 8. |
| bits-ui | 2 | 2.24.3 | Needs svelte `^5.33`. |
| sveltekit-superforms / zod | 3 / **4** | 3.1.0 / 4.6.7 | Superforms 3 accepts Kit 3 and zod 4. |
| echarts | 6 | 6.1.0 | |
| @lucide/svelte | 1 | 1.94.0 | The Svelte 5 package (the older `lucide-svelte` is the legacy name). |
| @inlang/paraglide-js | 3 | 3.5.1 | |
| svelte-sonner / sveltekit-flash-message | 1 / 3 | 1.2.3 / 3.0.0 | Flash-message 3 accepts Kit 3. |
| sanitize-html | 2 | 2.19.0 | Needs Node ≥ 22.12. |
| vitest / @testing-library/svelte | 5 / 5 | 5.1.2 / 5.4.2 | Vitest 5 accepts vite 8. |
| @playwright/test / @axe-core/playwright | 1 / 4 | 1.66.1 / 4.14.1 | |
| marked | 18 | 18.4.5 | Build time only: turns the user guide into a PDF (`pnpm run guide:pdf`). MIT. |
| eslint / typescript-eslint / eslint-plugin-svelte | **10** / 8 / 3 | 10.17.0 / 8.76.0 / 3.24.1 | All accept ESLint 10. |
| prettier / prettier-plugin-svelte / svelte-check | 3 / 4 / 4 | 3.10.3 / 4.2.0 / 4.8.1 | svelte-check accepts TS 6. |

### CI actions and tools

| Tool | Pinned tag on 2026-12-21 |
|---|---|
| actions/checkout | v7.0.1 |
| actions/setup-node | v7.2.0 |
| astral-sh/setup-uv | v10.4.2 |
| pnpm/action-setup | v6.1.1 |
| gitleaks | v8.30.1 (container image) |
| actionlint | v1.7.12 (local and CI lint of the workflow) |
| bandit | 1.9.4 (P3-1, Python code scan; Apache-2.0; run with uvx, not a dependency) |
| Trivy | 0.69.1 (P3-1, container image scan; Apache-2.0; container image) |

## Consequences

- **No mixed majors.** The frontend is SvelteKit 3, Vite 8, Svelte 5, Tailwind 4 and ESLint 10. The pack's "SvelteKit 2+" wording is still true, but code and docs should say SvelteKit 3.
- **Two declared-support gaps to close in S1** (drf-spectacular and pytest-django don't declare Django 6.1 yet). The first S1 slice must run the test suite and `manage.py spectacular --validate --fail-on-warn` on Django 6.1. If either fails because of the library, fall back to **Django 6.0** (supported to 2027-04-30). Don't use 5.2: that would change majors. Record the fallback in a follow-up ADR.
- **TypeScript is held at 6.0.x** by typescript-eslint. This is the one place where we don't use the newest major.
- Django 6.1 support ends 2027-12-31. The upgrade to 6.2 LTS is a post-R1 task, not R1 scope.
- Re-run this check at each phase gate (G1–G3) and update the "latest patch" column if patches have shipped.
