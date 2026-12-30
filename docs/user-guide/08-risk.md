# 8. Risk management

Trioptix covers the whole risk cycle: a **risk assessment** holds **risk scenarios**, each rated
on a **risk matrix** and, if you wish, quantified in money with **FAIR**. Risks you decide to
live with go through a **risk acceptance**. Around them sit **security exceptions**,
**findings** from tests and audits, the **business impact analysis** and the **EBIOS RM**
method.

*Who: domain managers and analysts assess; approvers accept or reject risks and validate
assessments; readers follow the heatmaps.*

- [8.1 Risk assessments](#81-risk-assessments)
- [8.2 The heatmaps](#82-the-heatmaps)
- [8.3 Add a risk scenario](#83-add-a-risk-scenario)
- [8.4 Rate and treat a scenario](#84-rate-and-treat-a-scenario)
- [8.5 Quantify a scenario in money (FAIR)](#85-quantify-a-scenario-in-money-fair)
- [8.6 Reviews, lock and export](#86-reviews-lock-and-export)
- [8.7 The risk scenario register](#87-the-risk-scenario-register)
- [8.8 Risk acceptances](#88-risk-acceptances)
- [8.9 Security exceptions](#89-security-exceptions)
- [8.10 Findings assessments and findings](#810-findings-assessments-and-findings)
- [8.11 Business impact analysis](#business-impact-analysis)
- [8.12 EBIOS RM studies](#812-ebios-rm-studies)

---

## 8.1 Risk assessments

*Risk → Risk assessments.* Each assessment covers one **perimeter** with one **risk matrix**.

![Risk assessments](images/risk-assessments-list.png)

To create one, select **Add risk assessment** and fill in **Name\***, **Reference**,
**Version**, **Description**, **Perimeter\***, **Risk matrix\*** (e.g. *Demo 5×5 matrix*),
**Status**, **Due date**, **ETA**, **Authors** and **Reviewers**. Select **Save**.

The assessment page:

![A risk assessment](images/risk-assessments-detail.png)

- **Details**, with **Export CSV**, **Add risk scenario**, **Lock**, **Edit**, **Delete**.
- **Risk heatmaps** — current and residual level ([8.2](#82-the-heatmaps)).
- **Quantified risk (FAIR)** — how many scenarios have a money estimate, the **Expected annual
  loss now** and **After treatment**, summed over them.
- **Risk scenarios** — every scenario with its **Assets**, **Current level**, **Residual
  level** and **Treatment**.

## 8.2 The heatmaps

Two grids, **Current level** and **Residual level**: probability down the side, impact across
the top. Each cell shows how many scenarios sit there and the level of that cell (*Low*,
*Medium*, *High*, *Critical*).

Select a cell to list only its scenarios below:

![Scenarios of one heatmap cell](images/09-heatmap-cell.png)

*Level = matrix[probability][impact]. Levels are qualitative, not a financial estimate* — for a
money figure, use [FAIR](#85-quantify-a-scenario-in-money-fair).

## 8.3 Add a risk scenario

1. On the assessment, select **Add risk scenario** (or *Risk → Risk scenarios → Add risk
   scenario*).
2. Fill in **Name\*** (e.g. *Ransomware encrypts the database*), **Description**, and the
   **Risk assessment\***.
3. Select **Save**, then open the scenario to rate it.

![Add risk scenario](images/09-scenario-add.png)

## 8.4 Rate and treat a scenario

![A risk scenario page](images/risk-scenarios-detail.png)

The page is one form, saved with **Save** at the bottom:

1. **Scenario** (top card) — its assessment, reference, the current level badge, and the
   **Risk acceptance** that covers it, if any.
2. **What could happen** — **Name\***, **Description**, and the **Assets**, **Threats** and
   **Vulnerabilities** involved (type to search, pick).
3. **Rating** — three columns, each with **Probability\*** and **Impact\***; the **Level**
   follows from the matrix:
   - **Inherent** — *without any control*;
   - **Current** — *with the existing controls*;
   - **Residual** — *once the additional controls are in place*.

   If the residual level comes out above the current one, Trioptix warns you but still saves.
4. **Applied controls**:
   - **Existing controls** — *already in place; they set the current level*;
   - **Additional controls** — *planned; they set the residual level*;
   - **Create control from gap** — creates a new control on the spot and adds it, as on a
     requirement ([chapter 5](05-compliance.md#55-record-a-gap-as-a-control)).
5. **Treatment**:
   - **Treatment\*** — **Open** (not decided), **Mitigate**, **Accept**, **Avoid**,
     **Transfer** or **Cancelled**;
   - **Owners**, **Target treatment date**;
   - **Strength of knowledge\*** — how sure you are of the rating (*Low*, *Medium*, *High*);
   - **Impact on** — what would be hit: confidentiality, integrity, availability, proof,
     authenticity, privacy, safety, reputation, operational, legal, financial;
   - **Justification** — why this treatment.
6. Select **Save**.

A scenario treated with **Accept** should be covered by a [risk acceptance](#88-risk-acceptances).

## 8.5 Quantify a scenario in money (FAIR)

FAIR estimates *how often a loss happens and what it costs, as ranges*. Trioptix simulates
10,000 years to give the loss you can expect in money. The matrix rating stays as it is.

![No quantitative analysis yet](images/09-fair-none.png)

1. On the scenario, under **Quantitative analysis (FAIR)**, select **Add estimates** (or
   **Edit estimates** to change them).
2. Choose the **Frequency** model:
   - **Loss events a year** — how many times a year this loss happens (*0.1 is once in ten
     years*); or
   - **Threat events × vulnerability** — **Threat events a year** and **Vulnerability (%)**
     (*out of 100 threat events, how many become a loss*).
3. **Loss per event** — what one event costs: response, replacement, lost productivity.
4. Optionally tick **Include secondary loss** — fines, legal costs and lost customers — with
   **Events with a secondary loss (%)** and **Secondary loss per event**.
5. Optionally tick **Also estimate the residual risk** — the same estimates once the planned
   controls are in place.
6. Every estimate is a range: **Minimum**, **Most likely**, **Maximum**.
7. Select **Run analysis**.

![Editing the estimates](images/09-fair-estimates.png)

The result shows:

- **Expected annual loss** — the average loss per year;
- **1-in-10-year loss** and **1-in-20-year loss** — a bad year and a very bad year;
- **Chance of a loss in a year**;
- each with **After treatment** when you estimated the residual risk;
- the **Loss exceedance** chart — *the chance that a year's loss is larger than each amount*,
  for current and residual risk. Select **Table** to read it as numbers.

**Remove analysis** deletes the estimates. Amounts are in the currency set under
[General settings](12-administration.md#general).

## 8.6 Reviews, lock and export

- Set the assessment's **Status** to **In review** (with **Reviewers** set) to ask the reviewers
  to validate it. Each one chooses **Validate risk assessment** or **Request changes**, exactly
  as for audits ([chapter 5](05-compliance.md#513-reviews-by-the-reviewers)).
- **Lock** freezes the assessment and its scenarios; **Unlock** reverses it.
- **Export CSV** downloads the scenarios with their ratings and treatments.

## 8.7 The risk scenario register

*Risk → Risk scenarios* lists every scenario across all assessments, with **Risk assessment**,
**Assets**, **Current level**, **Residual level**, **Treatment** and **Owners**. Sort by level
to see the worst first; filter by **Domain** or **Risk assessment**.

![All risk scenarios](images/risk-scenarios-list.png)

---

## 8.8 Risk acceptances

A **risk acceptance** records that a named approver agreed to live with one or more risks,
until a given date. Its states: **Draft** → **Submitted** → **Accepted** or **Rejected**; an
accepted risk can later be **Revoked**.

### Request an acceptance

1. *Risk → Risk acceptances* → **Add risk acceptance**.
2. Fill in **Name\*** (e.g. *Accept residual ransomware risk until the new backup site is
   live*), **Description**, **Domain\***, **Risk scenarios\*** (the risks to accept),
   **Approver** and **Expiry date**.
3. Select **Save**. It is a **Draft**.

   ![A draft acceptance](images/09-acceptance-draft.png)

4. Open it and select **Submit for approval**. The approver is notified
   (*Risk acceptance submitted*).

   ![Submitted](images/09-acceptance-submitted.png)

### Decide (approver)

1. Open the acceptance from the notification or the list.
2. Select **Accept risk** or **Reject**.
3. Write the justification — *the requester sees this* — and confirm. A justification is
   required either way.

   ![Accept risk, with the justification](images/09-acceptance-accept-dialog.png)

4. The state becomes **Accepted** (or **Rejected**) and the requester is notified.

   ![Accepted](images/09-acceptance-accepted.png)

The scenarios now show the acceptance in their **Risk acceptance** field:

![The scenario shows its acceptance](images/09-scenario-accepted-top.png)

**Revoke** ends an accepted risk early: *the risk is no longer accepted. This cannot be undone.*
When the **Expiry date** passes, the acceptance appears on the calendar and the risk should be
reviewed again.

---

## 8.9 Security exceptions

A **security exception** records a known deviation from a policy or control that you allow for a
while — for example *Legacy payroll server without disk encryption*.

1. *Risk → Security exceptions* → **Add security exception**.
2. Fill in **Name\***, **Reference**, **Description**, **Domain\***, **Severity**, **Status**,
   **Owners**, **Approver**, **Expiry date**, and what it concerns: **Applied controls**,
   **Assets**, **Risk scenarios**, **Vulnerabilities**.
3. Select **Save**.

Statuses go **Draft** → **In review** → **Approved** → **Resolved**, with **Expired** and
**Deprecated** at the end. Only the named approver can move it to *Approved*.

![Security exceptions](images/exceptions-list.png)

![A security exception](images/exceptions-detail.png)

---

## 8.10 Findings assessments and findings

A **findings assessment** is a report that produced findings: a penetration test, an external or
internal audit, a bug bounty, or something you found yourself.

1. *Risk → Findings assessments* → **Add findings assessment**: **Name\*** (e.g. *External
   penetration test 2026*), **Reference**, **Description**, **Domain\***, **Category**
   (*Penetration test*, *External audit*, *Internal audit*, *Bug bounty*, *Self-identified*,
   *Other*), **Status** (*Planned*, *In progress*, *Done*), **Performed by**, **Report date**,
   **Owners**.
2. Save. Then add its findings: *Risk → Findings* → **Add finding** with **Name\***,
   **Reference**, **Description**, **Findings assessment\***, **Severity**, **Status**,
   **Owners**, **ETA**, **Due date**, and the **Applied controls** and **Vulnerabilities** that
   fix or explain it.

Finding statuses: **Identified**, **Confirmed**, **Dismissed**, **Assigned**, **In progress**,
**Mitigated**, **Resolved**, **Deprecated**.

![A findings assessment with its findings](images/findings-assessments-detail.png)

The findings assessment page counts its **Findings** and **Open findings**. A finding page has a
**Tickets** section when a ticket system is connected.

![A finding](images/findings-detail.png)

---

## Business impact analysis

*8.11 — Risk → Business impact analyses.* A **business impact analysis** (BIA) rates how bad an
outage of each business process gets over time, to find the **maximum tolerable downtime** (MTD)
and check your recovery objectives against it.

### Create the analysis

1. Select **Add business impact analysis** and fill in **Name\*** (e.g. *Office network impact
   analysis*), **Reference**, **Description**, **Perimeter\***, **Impact scale\*** (a risk
   matrix whose impact scale rates each outage — *it can't be changed later*), **Status**,
   **Due date**, **Authors** and **Reviewers**.
2. Select **Save** and open it.

### Set tolerance and time points

![An empty analysis](images/10-bia-grid.png)

Under **Tolerance and time points**:

- **Not tolerable from** — the impact level the business cannot accept, e.g. *Major*.
- **Time points, in hours** — when to rate the outage, separated by commas:
  *1, 4, 24, 72, 168, 720* is 1 hour to 30 days.

Select **Save**.

### Add the assets and rate them

1. Select **Add asset**, choose a primary asset (*a business process or service*, e.g.
   *Payroll process*) and, under **Depends on**, the supporting assets it needs to run.
   Confirm.

   ![Add asset](images/10-bia-add-asset.png)

2. In **Impact over time**, for each asset, choose the impact of an outage at each time point
   (*1 h*, *4 h*, *1 day*, *3 days*, *1 week*, *30 days*).
3. Trioptix fills in **Max tolerable downtime** — *the last point before the impact reaches the
   tolerance* — and compares it with the asset's **RTO**, **RPO** and **MTD**. *A recovery
   objective longer than the maximum tolerable downtime is a* **Gap**.

![The grid, rated](images/10-bia-grid-rated.png)

The summary line counts **Assets** and **Gaps**. Fix a gap by changing the asset's recovery
objectives ([chapter 7](07-controls-and-assets.md#assets)) or by improving its recovery.
**Export XLSX** downloads the grid. Removing an asset from the analysis deletes its ratings
here; *the asset itself is kept*.

---

## 8.12 EBIOS RM studies

*Risk → EBIOS RM studies.* EBIOS Risk Manager is a French risk method (ANSSI) in five workshops.
Trioptix follows its structure.

1. Select **Add EBIOS RM study**: **Name\***, **Reference**, **Version**, **Description**,
   **Perimeter\***, **Risk matrix\*** (*it can't be changed later*), **Status**, **Due date**,
   **Authors**, **Reviewers**. Save and open it.
2. Edit the study to set the **Assets in scope** (business values and supporting assets), the
   **Security baseline** (the audits that show which requirements are already met) and **Notes
   on the baseline**.

![An EBIOS RM study](images/ebios-detail.png)

Then work through the workshops on the study page:

| Workshop | What you add | Notes |
|---|---|---|
| **1 · Scope and security baseline** | **Feared events** (**Add feared event**) | Rate each one's severity on the study's impact scale. |
| **2 · Risk origins** | **Risk origins and target objectives** (**Add risk origin**) | Motivation, resources and activity; *pertinence is the rounded-up average*. |
| **3 · Strategic scenarios** | **Stakeholders** (**Add stakeholder**) and **Strategic scenarios** (**Add strategic scenario**) | Stakeholder *threat level = (dependency × penetration) ÷ (maturity × trust)*; link a vendor from the third-party register. A strategic scenario's severity is that of its worst feared event. |
| **4 · Operational scenarios** | **Operational scenarios** (**Add operational scenario**) | Rate each one's likelihood; the risk level follows from the matrix. |
| **5 · Risk treatment** | **Create the risk assessment** | Turns the selected scenarios into a risk assessment, which you then treat as in [8.4](#84-rate-and-treat-a-scenario). Later, **Update the risk assessment** refreshes it. |

![Adding a feared event](images/10-ebios-add-feared-event.png)

Only items ticked **Selected** carry on to the next workshops.

---

Previous: [7. Controls, policies and assets](07-controls-and-assets.md) · Next: [9. Security operations](09-security-operations.md)
