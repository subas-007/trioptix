# Release 1 — tester pack (business acceptance, WBS 4.2)

All 132 UAT cases in [10-UAT-Test-Cases](../10-UAT-Test-Cases.md) already pass as scripts
([uat-log.md](uat-log.md)). This pack is the **human** part of acceptance (SC-18, Gate G3.5): you
use the app the way each role would, and judge whether it does the job. It takes about
**90 minutes**, in seven short sessions you can do on different days.

## Before you start

- Open <https://localhost:8443> (accept the certificate warning once).
- Reset the demo data so everyone starts from the same state:
  `docker compose exec backend python manage.py seed_demo --reset`
- Every demo user's password is the `DEMO_PASSWORD` in `.env`.
- Log out between sessions (user menu, top right). A private browser window per user also works.

| Session | Log in as | Role | Domain |
|---|---|---|---|
| 1 | your administrator account | Administrator | everything |
| 2 | `manager@demo.local` | Domain manager | Demo – Corp IT |
| 3 | `analyst@demo.local` | Analyst | Demo – Corp IT and Demo – Cloud Platform |
| 4 | `auditee@demo.local` | Auditee | Demo – Corp IT |
| 5 | `manager@demo.local` | Domain manager (review) | Demo – Corp IT |
| 6 | `reader@demo.local` | Reader | Demo – Cloud Platform |
| 7 | any analyst, with a screen reader | — | — |

## How to record results

For each row, put **Pass**, **Fail** or **Remark** in the *Result* column, and a few words in
*Notes* when it is not a plain pass (what you did, what you saw). A *Fail* means the app did
something wrong or stopped you doing the job; a *Remark* means it worked but something should be
better. Send the file back, or tell me the failures, and I log them in
[defects.md](defects.md), fix them and re-test.

Severity for a failure: **Sev-1** blocks the job or leaks data, **Sev-2** wrong result with a
workaround, **Sev-3** cosmetic or wording. Sign-off needs 0 open Sev-1/Sev-2.

## Session 1 — Administrator (15 min)

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 1.1 | Organisation → Domains: create a domain "UAT Finance" | It appears in the list and in the domain switcher | ORG-01 | | |
| 1.2 | Create a perimeter "Payments" in UAT Finance | Gets a `PER-…` reference | ORG-04 | | |
| 1.3 | Users: create `tester@uat.local`, add them to *UAT Finance - Analyst* | User listed with that group | ORG-06 | | |
| 1.4 | Libraries: load **NIST CSF 2.0** | Shows as loaded; its requirements open in a tree | LIB-09 (R3) | | |
| 1.5 | Libraries: download the **ISO/IEC 27001** template | An `.xlsx` with numbering only, no standard text | (R3) | | |
| 1.6 | Settings → Demo data: note the counts shown | Matches what you see in the lists | — | | |
| 1.7 | Try to delete UAT Finance | Shows what would be deleted and asks you to type its name | ORG-05 | | |

## Session 2 — Manager sets up an audit (15 min)

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 2.1 | Domain switcher: only Demo – Corp IT is offered | No Cloud Platform data anywhere | RBAC-01 | | |
| 2.2 | Audits → New: framework *Demo Security Baseline*, perimeter of Corp IT | Audit opens with 16 requirements, all *Not assessed* | CMP-01 | | |
| 2.3 | In the audit, Assignments → New: tick GOV-1 and ACC-1, assignee Theo (auditee), due next week | Draft card with 2 requirements | ASG-01 | | |
| 2.4 | New assignment that also includes GOV-1 | Refused, naming GOV-1 | ASG-02 | | |
| 2.5 | Start the first assignment | Status *In progress* | ASG-04 | | |
| 2.6 | Applied controls: open the quadrant filter "Quick wins" | Only high-impact, low-effort controls | CTL-03 | | |

## Session 3 — Analyst does the assessment work (20 min)

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 3.1 | Open *Demo – Baseline audit*, open requirement OPS-2 | Requirement text, result, status, score, observation | CMP-11 | | |
| 3.2 | Set result *Partially compliant*, type an observation, press **Ctrl+S** | Saved message; audit progress changes | CMP-11 | | |
| 3.3 | Change the observation, then click a menu link without saving | Warned about unsaved changes | CMP-15 | | |
| 3.4 | On a non-compliant requirement, create a control from the gap | Control created and linked to the requirement | CTL-08 | | |
| 3.5 | Evidence: upload a PDF, then a new version of it | v2 listed; v1 still downloads | EVD-01/02 | | |
| 3.6 | Try to upload a `.html` or `.svg` file | Refused with a clear message | EVD-04 | | |
| 3.7 | Risk assessments → open one: heatmap, then a scenario with a FAIR analysis | Current/residual on the heatmap; FAIR figures and chart | RSK-09 (FAIR: R3) | | |
| 3.8 | Dashboard: click any number card | The list it opens has the same count | RPT-03 | | |

## Session 4 — Auditee answers the assignment (10 min)

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 4.1 | Log in: you land on **My assignments** | Only the assignment from 2.3; no other audits or menus | ASG-05 | | |
| 4.2 | Assess GOV-1 only, then Submit | Refused, listing ACC-1 as missing | ASG-07 | | |
| 4.3 | Assess ACC-1 too (result, observation, an evidence file), then Submit | Submitted; the page becomes read-only | ASG-06/08 | | |

## Session 5 — Manager reviews (10 min)

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 5.1 | Open the submitted assignment, *Request changes* with empty notes | Refused: notes are required | ASG-09 | | |
| 5.2 | *Request changes* with "Add MFA evidence" | Back to the auditee with the note | ASG-09 | | |
| 5.3 | As the auditee, resubmit; as the manager, close it | Closed; history shows every step | ASG-10 | | |
| 5.4 | Lock the audit | No one can edit it; unlocking needs the manager | CMP-09 | | |

## Session 6 — Reader (5 min)

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 6.1 | Look around | Only Demo – Cloud Platform data; no Corp IT anywhere | RBAC-01 | | |
| 6.2 | Open any record | No Save, Add or Delete buttons | RBAC-03 | | |
| 6.3 | Dashboard numbers | Only count Cloud Platform objects | RPT-02 | | |

## Session 7 — Screen reader (15 min, UAT-A11Y-02)

On Windows use **NVDA** (free, nvaccess.org): start it, then use the app with the keyboard only
(Tab, Shift+Tab, Enter, Space, arrow keys). Log in as the analyst.

| # | Do this | Expect | Case | Result | Notes |
|---|---|---|---|---|---|
| 7.1 | Tab through the login form | Each field read with its label ("Email, edit") | A11Y-02 | | |
| 7.2 | Applied controls → Add: tab through the form | Every field read with its label; required ones said | A11Y-02 | | |
| 7.3 | In the *Owner* or *Folder* picker, type and arrow through options | Options are announced as you move | A11Y-02 | | |
| 7.4 | Submit with the name empty | The error is read out, focus on the field | A11Y-02 | | |
| 7.5 | Do task 3.2 with the keyboard only | Possible without the mouse | A11Y-01 | | |

## Overall

| Question | Your answer |
|---|---|
| Could each role do its job without help? | |
| Anything confusing enough to stop a real user? | |
| Accept release 1? (yes / yes with remarks / no) | |
| Name and date | |
