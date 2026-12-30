# Trioptix user reference guide

This guide walks you through Trioptix screen by screen, from the first sign-in to closing an
audit, accepting a risk or collecting answers from a vendor. Every step names the exact button
or field you will see, and every screenshot was taken from a running Trioptix.

**Download a copy.** The whole guide is also one PDF, to read offline or print:
[trioptix-user-guide.pdf](../../frontend/static/docs/trioptix-user-guide.pdf). Inside Trioptix, open
*Help & docs* and click **Download the user guide (PDF)**.

> **About the screenshots.** They come from a test installation filled with made-up data:
> the company "Head Office", the administrator "Alex Morgan", the demo users (Ada Admin,
> Max Manager, Ana Analyst, Theo Auditee, Rita Reader) and the vendors Contoso Cloud,
> Fabrikam Managed SOC and others. None of it is real. Your screens show your own records,
> and the menu shows only the modules your role can use.

## Chapters

| # | Chapter | Read it when you want to… |
|---|---|---|
| 1 | [Getting started](01-getting-started.md) | set up a new installation, sign in, reset a forgotten password, accept an invitation, turn on two-step sign-in |
| 2 | [Finding your way around](02-the-screen.md) | learn the menu, the top bar, the domain switcher, field help, notifications, the theme, your preferences and the product tour |
| 3 | [Lists and records](03-lists-and-records.md) | search, filter, sort, export, add, edit and delete anything — the same way on every page |
| 4 | [Libraries and frameworks](04-libraries.md) | load a framework such as NIST CSF 2.0, bring in a licensed standard you own, or build your own library |
| 5 | [Compliance audits](05-compliance.md) | run an audit, assess requirements, record gaps and evidence, hand work to colleagues, review it, share the audit with an external auditor, run a campaign |
| 6 | [Evidence](06-evidence.md) | keep evidence files and their versions, and ask someone outside Trioptix to upload a file |
| 7 | [Controls, policies and assets](07-controls-and-assets.md) | manage applied controls and policies, follow them on the kanban and calendar, fix quality gaps, keep the asset register |
| 8 | [Risk management](08-risk.md) | run a risk assessment, rate scenarios, quantify them with FAIR, accept risks, record exceptions and findings, run a business impact analysis or an EBIOS RM study |
| 9 | [Security operations](09-security-operations.md) | track vulnerabilities, patches, threat intelligence and incidents, and import them from your tools |
| 10 | [Third parties](10-third-parties.md) | manage vendors, run vendor reviews, send questionnaires and read the answers |
| 11 | [Dashboard, metrics and the assistant](11-dashboard-metrics.md) | read the dashboard, define your own metrics, feed Power BI, ask the AI assistant |
| 12 | [Administration](12-administration.md) | manage domains, perimeters, users, groups, teams, roles, invitations, forms, settings, sign-in, webhooks and the audit log |
| 13 | [Glossary and troubleshooting](13-glossary-and-troubleshooting.md) | look up a term, or fix something that does not behave as expected |

If you are new, read chapters 1 to 3 first: they take about fifteen minutes and everything
else builds on them. After that, go straight to the chapter for your job.

## Who does what

Trioptix gives each person one or more **roles**, each on one or more **domains** (a domain is
a part of your organisation, such as a subsidiary or a business unit; see
[chapter 12](12-administration.md#domains)). A role decides what you may see and change inside
that domain.

| Role | What it is for | Typical tasks in this guide |
|---|---|---|
| **Administrator** | Runs the installation. Sees and changes everything, everywhere. | First run, libraries, users and roles, settings, sign-in, webhooks, audit log |
| **Domain manager** | Leads the GRC work in a domain. | Creates audits and risk assessments, hands out assignments, reviews and closes them, manages teams |
| **Analyst** | Does the day-to-day assessment work. | Assesses requirements, records controls, evidence, risks, vulnerabilities, vendors |
| **Approver** | Decides on risk acceptances and reviews. | Accepts or rejects risk acceptances, reviews audits and risk assessments |
| **Auditee** | Answers the requirements given to them. Sees only their own assignments. | Opens *My assignments*, answers, attaches evidence, submits for review |
| **Reader** | Looks, never changes. | Reads registers, dashboards and reports |

People outside your organisation — an external auditor, a vendor, a colleague who only needs
to upload one file — never get an account. You send them a link instead (see
[sharing an audit](05-compliance.md#518-share-an-audit-with-an-external-auditor),
[evidence upload links](06-evidence.md#ask-someone-to-upload-a-file) and
[questionnaires](10-third-parties.md#send-a-questionnaire-to-a-vendor)).

## Conventions in this guide

- **Bold** words are labels exactly as they appear on screen: buttons, fields, menu entries.
- *Menu → Entry* means: in the menu on the left, open that group and select that entry.
  For example *Compliance → Audits*.
- *Account menu* is your name at the top right of every page.
- A field marked with a red **\*** on screen must be filled in before **Save** works.
- "Select" means click, tap, or move to it with the Tab key and press Enter.
- Keyboard shortcuts are written like `Ctrl+S` (`⌘S` on a Mac).

## Getting help inside Trioptix

- Turn **Field help** on at the top of any page: each field then explains what it expects, with
  an example ([chapter 2](02-the-screen.md#field-help)).
- **Help & docs** at the bottom of the menu restarts the product tour, shows the version you
  run and links to the API reference.
- Your administrator can see who changed what in the **Audit log**
  ([chapter 12](12-administration.md#audit-log)).
