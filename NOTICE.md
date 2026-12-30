# NOTICE

Trioptix
Copyright 2026 the Trioptix authors

Licensed under the Apache License, Version 2.0 (see [`LICENSE`](LICENSE)). The licences of the
bundled content and of the third-party components are listed below; they keep their own terms.

Trioptix is an original implementation. Its behaviour follows the project's build specification;
**no source code was copied or adapted from another GRC product** (Spec §2). If that ever changes,
each copied file, its origin and its copyright notice are recorded here, and the licence terms of
the origin apply (for AGPL-3.0 code: the whole application is distributed under AGPL-3.0 and its
source is offered to network users).

## Bundled content

| Content | Where | Status |
|---|---|---|
| Demo security baseline (framework, reference controls, threats, 5×5 risk matrix) | `backend/library/demo/demo-security-baseline.yaml` | Synthetic, written for this project. No standard's text is reproduced. |
| Demo data (`seed_demo`) | `backend/core/demo.py` | Synthetic organisations, people (`@demo.local`), files and risks. |

### Framework libraries (release 3)

Built by `tools/libraries/build.py` from the publishers' own files. Each YAML file records its
`provider`, its `copyright` line, the source URL and the SHA-256 of the file it was built from.
Only text that may be redistributed is bundled:

| Library | File in `backend/library/bundled/` | Source | Status |
|---|---|---|---|
| NIST Cybersecurity Framework 2.0 | `nist-csf-2.0.yaml` | NIST CSF 2.0 Reference Tool export | U.S. Government work, public domain in the U.S. (17 U.S.C. 105) |
| NIST SP 800-53 Rev. 5 (with the LOW, MODERATE, HIGH and PRIVACY baselines) | `nist-sp-800-53-r5.yaml` | NIST OSCAL content, catalog and baseline profiles | as above |
| NIST SP 800-37 Rev. 2 (RMF tasks) | `nist-sp-800-37-r2.yaml` | NIST publication (PDF) | as above |
| NIST SP 800-61 Rev. 3 (incident response) | `nist-sp-800-61-r3.yaml` | NIST publication (PDF) | as above |
| CMMC 2.0 Levels 1–3 | `cmmc-2.0.yaml` | FAR 52.204-21, 32 CFR 170.14 (eCFR) and NIST SP 800-171 Rev. 2 | as above |
| HIPAA Security Rule | `hipaa-security-rule.yaml` | 45 CFR Part 164 Subpart C (eCFR) | U.S. federal regulation, public domain. The eCFR is not an official legal edition of the CFR |
| GDPR (EU) 2016/679 | `eu-gdpr.yaml` | EUR-Lex | © European Union. Reused under Commission Decision 2011/833/EU; only the Official Journal text is authentic |
| NIS2 Directive (EU) 2022/2555 | `eu-nis2.yaml` | EUR-Lex | as above |
| DORA Regulation (EU) 2022/2554 | `eu-dora.yaml` | EUR-Lex | as above |

No endorsement by NIST, the U.S. Department of Defense, HHS or the European Union is implied.

**Not bundled:** copyrighted standards (ISO/IEC 27001 and 27701, SOC 2 / AICPA Trust Services
Criteria, CIS Controls, CSA CCM, PCI DSS, COBIT, HITRUST CSF, NERC CIP). Trioptix ships, for each, a
spreadsheet template with the numbering only (identifiers and their nesting, no titles and no
requirement text); an organisation fills in the text from its own licensed copy and imports it.
FAIR analysis uses only the method's general concepts (loss event frequency, threat event frequency,
vulnerability, loss magnitude); no FAIR Institute or Open Group material is reproduced.

A library added later must record its `copyright` and `provider`, and its licence must allow
redistribution, before it ships.

## Third-party components

Distributed in the container images. Licences as declared by each package at the time of writing;
check them with a licence scanner before a commercial release.

| Component | Licence |
|---|---|
| Django, Django REST framework, drf-spectacular, django-filter | BSD-3-Clause |
| django-rest-knox, django-auditlog, django-structlog, argon2-cffi, gunicorn, PyYAML, jsonschema, python-magic | MIT |
| structlog | MIT or Apache-2.0 |
| psycopg | LGPL-3.0 |
| libmagic (file) | BSD-2-Clause |
| PostgreSQL | PostgreSQL Licence |
| Caddy | Apache-2.0 |
| Svelte, SvelteKit, Tailwind CSS, bits-ui, sveltekit-superforms, sveltekit-flash-message, svelte-sonner, zod, sanitize-html | MIT |
| Lucide icons | ISC |
| Inter, Space Grotesk (via Fontsource) | SIL Open Font License 1.1 |
| Paraglide JS (inlang) | see its package licence |
| httpx, httpcore | BSD-3-Clause |
| cryptography | Apache-2.0 or BSD-3-Clause |
| driver.js (product tour) | MIT |
| Apache ECharts (dashboard charts) | Apache-2.0 |
| ZRender (ECharts' renderer) | BSD-3-Clause |
| tslib (ECharts dependency) | 0BSD |
| openpyxl (library spreadsheets) | MIT |
| et-xmlfile (openpyxl dependency) | MIT |
| defusedxml (safe XML parsing of uploaded spreadsheets) | PSF-2.0 |
| huey (background jobs: email, webhooks, daily tasks; R2-1) | MIT |
| webauthn (security keys; R3-1) | BSD-3-Clause |
| cbor2 (webauthn dependency) | MIT |
| pyOpenSSL (webauthn dependency) | Apache-2.0 |
| pyasn1, pyasn1-modules (webauthn dependencies) | BSD-2-Clause |
| segno (QR codes for authenticator apps; R3-1) | BSD-3-Clause |
| PyJWT (OpenID Connect ID tokens; R3-1) | MIT |
| signxml (SAML signature checks; R3-1) | Apache-2.0 |
| lxml (SAML XML parsing) | BSD-3-Clause |
| tsp-client (signxml dependency) | Apache-2.0 |
| certifi (already used through httpx; signxml dependency) | MPL-2.0, used unmodified |
| anthropic (the AI assistant's model calls; R3-7) | Apache-2.0 |
| pydantic, pydantic-core, annotated-types, typing-inspection (anthropic dependencies) | MIT |
| httpx2, httpcore2 (anthropic dependencies) | BSD-3-Clause |
| jiter, docstring-parser, anyio, h11, truststore (anthropic dependencies) | MIT |
| opentelemetry-api (anthropic dependency) | Apache-2.0 |
| kafka-python (event publishing; R3-7) | Apache-2.0 |

The MCP server in `tools/mcp-server` (R3-7) is a separate program. It uses the MCP Python SDK and
mcp-types (MIT), httpx (BSD-3-Clause), Starlette, uvicorn, sse-starlette and click (BSD-3-Clause),
python-multipart (Apache-2.0), jsonschema and its helpers, attrs, PyJWT and pydantic (MIT). The
compose profile `kafka` runs the apache/kafka image (Apache-2.0) for checks by hand only.

Used only in CI to scan the code and the images, not distributed: pip-audit, bandit and Trivy
(Apache-2.0), gitleaks (MIT).

Used only to build the user guide PDF (`frontend/scripts/user-guide-pdf.mjs`), not distributed:
marked (MIT), with the Playwright Chromium already used by the end-to-end tests (Apache-2.0).

Used only to build the bundled libraries, not distributed: pdfplumber and pdfminer.six (MIT), pypdf
(BSD-3-Clause), Beautiful Soup (MIT).

Apache ECharts' own notice, reproduced as its licence asks:

> Apache ECharts
> Copyright 2017-2026 The Apache Software Foundation
>
> This product includes software developed at
> The Apache Software Foundation (https://www.apache.org/).

## Project licence

Trioptix itself is licensed under the Apache License, Version 2.0 (`LICENSE`), chosen by its owner
on 2026-12-24 (OQ-24 in `docs/11-Risks-and-Open-Questions.md`). The components above keep their
own licences.
