# 7. Controls, policies and assets

**Applied controls** are the measures your organisation actually runs — multi-factor
authentication, backups and restore tests, a quarterly access review. **Policies** are applied
controls of the *policy* kind, kept in a list of their own. **Assets** are what you protect: the
business processes and information (primary assets) and the systems they run on (supporting
assets). Controls and assets connect everything else: requirements, risks, vulnerabilities,
incidents.

*Who: analysts and domain managers keep them; owners follow their own on the kanban and
calendar.*

- [Applied controls](#applied-controls)
- [Policies](#policies)
- [Kanban](#kanban)
- [Calendar](#calendar)
- [Quality checks](#quality-checks)
- [Assets](#assets)

---

## Applied controls

*Controls & assets → Applied controls.*

![Applied controls](images/controls-list.png)

The list shows **Reference**, **Name**, **Status**, **Priority**, **Owners**, **ETA**,
**Category** and **Linked requirements** (how many audit requirements rely on it). Filter by
**Domain** or **Status**.

### Statuses

| Status | Meaning |
|---|---|
| **Undefined** | Not decided yet. |
| **To do** | Decided, not started (controls created from a gap start here). |
| **In progress** | Being put in place. |
| **On hold** | Paused. |
| **Active** | In place and working. |
| **Degraded** | In place but not working fully. |
| **Deprecated** | Retired. |

### Add an applied control

1. Select **Add applied control**.
2. The main fields:

   | Field | What to enter |
   |---|---|
   | **Name** / **Reference** / **Description** | What the control is, e.g. *Multi-factor authentication*, *AC-3*. |
   | **Domain\*** | Who owns it. |
   | **Reference control** | Optional: the [library control](04-libraries.md#reference-controls) it implements. Name and description can come from it. |
   | **Category** | *Policy*, *Process*, *Technical*, *Physical* or *Procedure*. |
   | **CSF function** | Govern, Identify, Protect, Detect, Respond or Recover. |
   | **Status**, **Priority**, **Effort**, **Impact** | Where it stands and how it ranks. Effort and impact place it in a **Quadrant**: quick win (high impact, low effort), major project (high impact, high effort), fill-in or questionable. |
   | **ETA**, **Start date**, **Expiry date** | When it should be in place, when it started, when it must be renewed. |
   | **Progress** | 0 to 100 %. |
   | **Build cost**, **Run cost (yearly)** | In your installation's currency. |
   | **Link** | Where it is documented. |
   | **Owners** / **Owner teams** | People and teams responsible. |
   | **Evidence** | Evidence that proves it works. |
   | **Labels**, **Observation** | Free tags and notes. |

3. Select **Save**.

### The control page

![An applied control](images/controls-detail.png)

Besides **Details**, a control shows:

- **Tickets** — tickets opened for it in Jira or ServiceNow, with their status, when a ticket
  system is connected ([chapter 9](09-security-operations.md#api-integrations)).
- **Requirements using this control** — each audit requirement it covers, with the audit and
  the result.
- **Risk scenarios using this control** — each scenario it treats, with the treatment.

**Duplicate** makes a copy, handy for the same control in another domain.

When a control's **ETA** passes and it is not yet active, its owners get a daily
*Applied controls overdue* notification, and it counts under **Overdue controls** on the
dashboard.

---

## Policies

*Controls & assets → Policies* is the same register filtered to the *Policy* category: your
password policy, acceptable use policy, remote working policy and so on. Add one with
**Add policy**; the form is the applied-control form without the category, which is set for
you.

![Policies](images/policies-list.png)

![A policy](images/policies-detail.png)

---

## Kanban

*Controls & assets → Kanban* shows applied controls as cards, one column per status: *Undefined*,
*To do*, *In progress*, *On hold*, *Active*, *Degraded*, *Deprecated*, each with its count.

![The kanban](images/12-kanban.png)

- Each card shows the reference and name (select it to open the control), the **ETA** — in red
  with *overdue* when it has passed — and the **Owners**.
- To move a control, **drag its card** to another column, or **choose its status** in the box
  on the card.
- **Category** at the top keeps only one category (e.g. *Technical*).
- The [domain switcher](02-the-screen.md#the-domain-switcher) narrows it to one domain.

---

## Calendar

*Overview → Calendar* puts on a month view the *ETAs, due dates and expiry dates of the
controls, audits, campaigns, risk assessments, findings, risk acceptances and evidence you can
view*.

![The calendar](images/12-calendar.png)

- Each entry says what the date is (*ETA*, *Due*, *Expires*) and links to the record. Overdue
  ones are in red.
- **‹** and **›** move a month back or forward; **Today** returns to the current month.

---

## Quality checks

*Overview → Quality checks* lists *records that look done but miss something, among what you can
view*. Open one to fix it; it leaves the list once fixed.

![Quality checks](images/12-xray.png)

| Check | What it finds |
|---|---|
| **Requirements without evidence** | Requirements answered compliant or partially compliant with no evidence on the requirement or its controls. |
| **Controls without an owner** | Applied controls with no owner and no owner team. |
| **Controls without an ETA** | Applied controls not yet active, with no ETA. |
| **Scenarios without treatment** | Risk scenarios still open, or *to mitigate* with no applied control. |

Run through this page before an audit closes or a report goes out.

---

## Assets

*Controls & assets → Assets.*

![The asset register](images/assets-list.png)

There are two **Types** of asset:

- **Primary** — what the business values: a process (*Payroll process*, *Online shop*) or
  information (*Customer data*). You rate its **security objectives**.
- **Supporting** — what primary assets rely on: applications, servers, laptops, a Kubernetes
  cluster. You say which **primary assets it supports**, and it takes their security
  objectives.

### Add an asset

1. Select **Add asset**.
2. Fill in **Name\***, **Reference**, **Description**, **Domain\***, **Type\*** and
   **Criticality**.
3. For a **primary** asset, rate **Confidentiality**, **Integrity**, **Availability** and
   **Privacy** on your installation's scale (set under
   [General settings](12-administration.md#general)).
4. For a **supporting** asset, pick the **Primary assets it supports** (e.g. *Database cluster*
   supports *CRM application* and *HR application*).
5. Optionally fill in the recovery objectives in hours — **RPO** (how much data you can lose),
   **RTO** (how long until it is back) and **MTD** (the longest it can be down before the damage
   is unacceptable); *RPO ≤ RTO ≤ MTD* — and **Business value**, **Reference link**,
   **Owners**, **Labels**.
6. Select **Save**.

![The Add asset form](images/assets-add.png)

### The asset page

![A primary asset](images/assets-detail.png)

**Details** shows the **Security objectives** (*Confidentiality: 4, Integrity: 4,
Availability: 3, Privacy: 4*) and **Recovery objectives** (*RPO: 1 hr, RTO: 4 hr, MTD: 24 hr*).
Below come the **Risk scenarios** and **Vulnerabilities** that involve the asset.

A supporting asset lists the primary assets it supports and shows the objectives it takes from
them:

![A supporting asset](images/assets-detail-supporting.png)

The [business impact analysis](08-risk.md#business-impact-analysis) can work out recovery
objectives for you from the impact of downtime over time.

---

Previous: [6. Evidence](06-evidence.md) · Next: [8. Risk management](08-risk.md)
