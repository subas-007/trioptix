# NOTICE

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

No copyrighted framework (ISO, CIS, CSA CCM, PCI DSS, …) is bundled. A library added later must
record its `copyright` and `provider`, and its licence must allow redistribution, before it ships.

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

Apache ECharts' own notice, reproduced as its licence asks:

> Apache ECharts
> Copyright 2017-2026 The Apache Software Foundation
>
> This product includes software developed at
> The Apache Software Foundation (https://www.apache.org/).

## Project licence

The licence of Trioptix itself is chosen by its owner and is not yet set: until a `LICENSE` file
is added, all rights are reserved. Tracked in `docs/11-Risks-and-Open-Questions.md`.
