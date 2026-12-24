# 13 — Release 2 plan

Spec §1.4 lists the R2 column per area, and the R2/R3 rule asks for a phase plan with scope and
exit gate per row before any of it is built. This is that plan.

**Start condition.** The spec says to plan R2 "after R1 is accepted". R1 is ready for signature
([uat/r1-signoff.md](uat/r1-signoff.md)); the human run of the tester pack, the demo library review
(OQ-11) and the signature are with the product owner. On the owner's instruction (2026-12-24) R2
starts now, without waiting. A defect from the tester pack is fixed on `main` first and merged into
the R2 branch in progress.

**Already delivered** by releases 2 and 3 (requested by the owner after Gate G3):
Excel import of libraries (the import kit), the API integration hub (an R3 "integrations" item),
FAIR quantitative risk (R3 "CRQ"), third-party governance (vendors, reviews, findings).

## Order

Platform first: email, the worker and notifications are what password reset, invitations, evidence
requests, risk acceptance and campaigns all send through.

| Phase | Area (§1.4 row) | Scope |
|---|---|---|
| R2-1 | Platform | Huey worker, email, in-app notifications, webhooks |
| R2-2 | IAM | Password reset by email, invitations, teams |
| R2-3 | Risk | Risk acceptances, security exceptions, incidents with timeline, findings assessments |
| R2-4 | Compliance | Questions/answers with computed score and result, assessment reviews, audit export (CSV/XLSX/PDF), campaigns |
| R2-5 | Libraries | Library update with migration, requirement mapping sets and mapping inference |
| R2-6 | Controls & evidence | Policies, Kanban, calendar; evidence request links, bulk zip export |
| R2-7 | Reporting & languages | PDF/XLSX audit reports, X-ray quality checks, a second language (French) completed |

Each phase: its own branch from `main`, vertical slices (model → API → tests → UI → E2E), a
CHANGELOG entry with done / not done and pasted check output, pushed for the owner to merge.

## R2-1 Platform

**Scope**
- **Worker:** Huey, same image and settings as the backend (`huey` service in compose, hardened
  like the others). Storage: `SqliteHuey` on a volume shared by backend and worker (spec §3 allows
  SQLite or Redis; SQLite adds no service). Tasks run inline in tests (`immediate` mode).
- **Periodic tasks (§10):** 02:00 daily, mark expired evidences (`status` stored, ending the
  computed-only stopgap of OQ-19); daily digest of overdue applied controls to their owners.
- **Email:** Django SMTP from env (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`); Mailpit in compose for dev.
  Sent from the worker; a failure is logged and never fails the API request. Plain-text and HTML
  bodies; links use `APP_URL`.
- **Assignment emails (§7.6):** start → assignees; submit → the creator; request changes and close
  → assignees.
- **In-app notifications:** a `Notification` per recipient (kind, title, link, read flag), created
  with each email event and listed under a bell in the top bar with an unread count; mark read /
  all read. Only the recipient sees theirs.
- **Webhooks:** administrators register an endpoint (URL, events, secret). Events: assignment
  transitions, evidence expired, control overdue. Delivered by the worker as JSON, signed
  (`X-Trioptix-Signature: sha256=` HMAC of the body), with the same address guard as the
  integration hub (no private addresses, no redirects, timeout), retried 3 times with backoff; each
  delivery logged with status.
- **Settings:** a user can turn email off for themselves (preferences); the admin sees whether
  mail is configured.

**Exit gate**
1. An assignment started, submitted, sent back and closed produces the right emails (seen in
   Mailpit in E2E) and the right in-app notifications, each only for its recipient.
2. With SMTP unreachable, the transition still answers 200 and the failure is logged.
3. The expiry task marks an evidence past its date as expired; the digest lists only the owner's
   overdue controls.
4. A webhook delivery carries a valid signature; a private address is refused; a failing endpoint
   is retried and logged.
5. Backend and frontend checks green; OpenAPI valid; compose starts with the worker healthy.

## R2-2 IAM

**Scope:** password reset by email (time-limited single-use token, same answer for known and
unknown emails, throttled); invitations (an administrator or domain manager invites an email into
a group; the invitee sets a password through the link; expires after 7 days); teams (named sets of
users usable as owner or assignee; a team member sees what is assigned to the team).

**Exit gate:** reset and invitation flows end to end in E2E via Mailpit; a used or expired token is
refused; reset does not reveal whether an email exists; a team assignment is visible to each
member and to no one else; role matrix and oracle green with teams.

## R2-3 Risk

**Scope:** risk acceptances (request by analyst, approve or reject by the Approver role, with
expiry; an accepted scenario shows it); security exceptions (scoped to requirements or controls,
owner, expiry, approval); incidents with a timeline of entries and links to assets and scenarios;
findings assessments (a set of findings with severity, status and owner, from a pentest or audit).

**Exit gate:** the Approver can approve only in their domains; an expired acceptance shows as
expired; each object passes the role matrix and oracle; E2E: request → approve an acceptance.

## R2-4 Compliance

**Scope:** questions and answers on requirements (from the library or local) with score and
result computed from the answers; assessment reviews (reviewer, observations, verdict); export of
an audit as CSV, XLSX and PDF; campaigns (one framework over several perimeters, with shared
dates and a progress overview).

**Exit gate:** computed results match fixtures; exports open and hold the same numbers as the
screen; a campaign's progress equals the sum of its audits; E2E: answer questions → result.

## R2-5 Libraries

**Scope:** loading a newer version of a library updates audits that use it (new requirements
added as not assessed, removed ones archived, results kept), with a preview first; mapping sets
between frameworks and inference of a target audit's results from a source audit.

**Exit gate:** an update keeps every existing result; the preview equals the outcome; inferred
results are marked as inferred and never overwrite a manual one.

## R2-6 Controls & evidence

**Scope:** policies (applied controls of category *policy*, own list and page); Kanban of applied
controls by status (drag to change); calendar of ETAs and due dates; evidence request links (a
time-limited upload link for someone without an account); bulk zip export of evidence.

**Exit gate:** Kanban changes go through the same API and permissions as the form; an upload link
accepts files only before expiry and only into its evidence; the zip holds exactly the visible
evidence.

## R2-7 Reporting & languages

**Scope:** PDF and XLSX audit reports (summary, results per section, gaps with their controls);
X-ray quality checks (requirements without evidence, controls without owner or ETA, scenarios
without treatment); French completed.

**Exit gate:** report numbers equal the dashboard's; each X-ray finding links to the object;
French covers every message (a test fails on a missing key).
