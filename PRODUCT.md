# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Organisations that install and run Trioptix themselves, one organisation per installation. Inside
each, seven roles use it, and no role comes first: when their needs conflict, the design must work
for each of them rather than favour one.

- **Administrator:** sets up the workspace: domains, users, roles, libraries, settings.
- **Domain manager (CISO, GRC lead):** runs audits and risk assessments in their domains, assigns
  the work and reviews it.
- **Analyst:** fills in assessments, controls, evidence and risks, often across many records a day.
- **Approver:** approves risk acceptances and security exceptions.
- **Reader or auditor:** views records within their scope and exports them.
- **Auditee or respondent:** an occasional user who answers only the requirements assigned to them
  and submits them.
- **Automation client:** scripts and tools using the API with a personal access token.

People outside the organisation also reach a few pages without an account: vendors answering a
questionnaire by link, people uploading evidence by link, and an external auditor with a read-only
link to an audit.

## Product Purpose

A self-hosted, API-first governance, risk and compliance (GRC) platform. It brings an
organisation's compliance audits, risk assessments, controls and evidence, assets, third parties,
incidents and resilience work into one place, so the people responsible can see where they stand,
assign what is missing and prove what is done.

## Positioning

- **All in one:** compliance, risk (including FAIR quantification), controls and evidence, assets,
  vulnerabilities, third parties, incidents, business impact analysis and EBIOS RM studies in one
  product.
- **Self-hosted:** it runs on the organisation's own servers, installed from a package that needs
  only Docker; the data does not leave the organisation. The optional AI assistant is off until an
  administrator adds a key.
- **API-first:** everything the screens do is also in the API: webhooks, Kafka, Jira and
  ServiceNow, data feeds for Power BI, and an MCP server for AI tools.
- **Free frameworks:** NIST CSF 2.0, SP 800-53 Rev. 5, SP 800-37, SP 800-61, CMMC 2.0, the HIPAA
  Security Rule, GDPR, NIS2 and DORA are bundled at no cost. Copyrighted standards (ISO/IEC 27001,
  SOC 2, PCI DSS and others) come as templates to fill from a licensed copy.

## Operating Context

- Used in a browser at work, on desktop screens most of the time; auditees may answer their
  assignments on a phone.
- Work follows audit and assessment cycles: campaigns, assignments with due dates, reviews,
  sign-off, then reports exported as CSV, Excel and PDF for management and auditors.
- Several people work on the same audit or assessment, each seeing only what their role and
  domains allow: the screens hide what the API would refuse.

## Capabilities and Constraints

- The feature set is in `README.md`; requirements in `docs/01-SRS.md`; the user guide in
  `docs/user-guide/`.
- Stack fixed by the specification: SvelteKit frontend, Django REST API, PostgreSQL, behind Caddy.
- English only (French dropped on the owner's decision, 2026-12-24); every string still goes
  through the translation mechanism.
- Licensing: original code and branding only; bundle only standards whose licence allows it;
  EBIOS RM follows the method's public structure only.

## Brand Commitments

- Name: Trioptix. Logo: `frontend/static/brand/logo.png` (dark scheme: `logo-dark.png`); the
  favicons are the wordmark's "X".
- Original branding: never present it as, or borrow the name or look of, another GRC product.
- The approved UI baseline is `docs/12-UI-Design-Baseline.md`.

## Evidence on Hand

- A synthetic demo data set (`DEMO_DATA_ENABLED`), with users such as `analyst@demo.local`.
- The user guide, with screenshots taken from the demo data, and its PDF.
- No customers, testimonials, case studies, pricing or benchmarks exist: do not invent them.

## Product Principles

1. Every role can do its job without help: no screen is designed for one role at the others'
   expense.
2. Show people only what they may act on, and make the next action obvious.
3. What the screen does, the API does too: no feature lives only in the interface.
4. The organisation owns its data: nothing leaves the installation unless an administrator turns it
   on.
5. Prove it: every status can be traced to its evidence, owner and history.

## Accessibility & Inclusion

WCAG 2.1 AA (NFR-A11Y-01): no serious or critical axe findings on the main pages in light and dark
schemes, and full keyboard operation of trees, tables, dialogs and comboboxes.
