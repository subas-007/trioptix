# 11. Dashboard, metrics and the assistant

- [11.1 The dashboard](#111-the-dashboard)
- [11.2 Metrics](#112-metrics)
- [11.3 Personal access tokens](#113-personal-access-tokens)
- [Feed Power BI and other reporting tools](#feed-power-bi-and-other-reporting-tools)
- [11.4 The AI assistant](#114-the-ai-assistant)

---

## 11.1 The dashboard

*Overview → Dashboard* is the first page after sign-in. It sums up *what needs attention across
the domains you can see*. Use the [domain switcher](02-the-screen.md#the-domain-switcher) to
narrow it to one domain.

![The dashboard](images/12-dashboard.png)

From top to bottom:

**Needs attention** — tiles you select to open the matching list:

| Tile | Counts |
|---|---|
| **Overdue controls** | Applied controls past their ETA and not active. |
| **High risks** | Risk scenarios at a high or critical current level. |
| **Expired evidence** | Evidence past its expiry date. |
| **Evidence expiring in 30 days** | Evidence to renew soon. |
| **My open assignments** | Assignments waiting for you. |
| **Controls due in 30 days** | Controls whose ETA is close. |

**Metrics** — the metrics marked *Show on the dashboard*, each with its value, its target and
an *On target* / *Off target* badge. **All metrics** opens the metrics page.

**Executive overview** — charts over a period you choose (**30 days**, **90 days**,
**6 months**, **12 months**):

- **Risk trend** — high risks, other rated risks and risks not rated yet, over time;
- **Vulnerability aging** — open vulnerabilities by days since detection, stacked by severity;
- **Patch compliance**;
- **Third parties by tier**.

Hover over a chart for exact values; select a legend item to hide that series; select **Table**
to read the chart as a table.

Then come the compliance and risk summaries: **Requirement results** across your audits, the
**Audits** with their progress and compliance, **Current risk levels** (a heatmap), **High
risks**, risks **By treatment**, and **Applied controls** with **Overdue controls**.

## 11.2 Metrics

*Overview → Metrics.* A metric *counts, sums or averages the rows of one list, with that list's
own filters, in its domain and the domains under it. Everyone sees it for what they may see. A
daily snapshot keeps its history.*

![Metrics](images/12-metrics.png)

### Create a metric

1. Select **New metric**.
2. Under **Definition**:
   - **Name\*** — e.g. *Active controls*.
   - **Domain\*** — *what it measures: this domain and the domains under it*.
   - **Description**.
   - **List\*** — the register to measure, e.g. *Applied controls*.
   - **Measure** — **Count of rows**, **Sum of a field** or **Average of a field** (then choose
     the number **Field**, e.g. CVSS score).
   - **Filters** — **Add filter** with the list's own filters, e.g. *Status = Active*. The metric
     counts what the list shows with the same filters.
   - **Target** — optional, e.g. *20*. **Better when** — *Higher is better* or *Lower is
     better*. **Unit** — e.g. *%*, *days*.
   - **Show on the dashboard** — as a tile with its trend, for everyone who may see metrics.
3. Select **Create metric**.

![A new metric](images/12-metric-new.png)

Open a metric to see its **History** (the daily snapshots) and change its **Definition**;
**Save** or **Discard changes**. **Delete this metric** removes it and its history.

![A metric's history and definition](images/metrics-detail.png)

## 11.3 Personal access tokens

*Account menu → Personal access tokens.* A token lets a script or a reporting tool read
Trioptix **as you** — it sees exactly what you may see. *Treat it like a password.*

1. Under **New token**, type a **Name\*** (e.g. *Power BI feed*) and **Valid for (days)\*** (up
   to 365).
2. Select **New token**.
3. *Copy this token now. It will not be shown again.* Select **Copy**.

![A new token](images/12-token-made.png)

The **Personal access tokens** table lists your tokens with **Created**, **Expires** and **Last
used**. **Revoke** stops one at once.

## Feed Power BI and other reporting tools

*11.3.1.* The same page lists **Feeds for Power BI and other reporting tools** — *read-only
datasets as flat JSON or CSV*: **Audits**, **Requirement results**, **Applied controls**, **Risk
scenarios**, **Vendors** and **Metric history**, each with a JSON and a CSV address.

In Power BI Desktop:

1. Create a token as above, and copy it.
2. **Home → Manage parameters**: add a text parameter named `Token`, with the token as its
   value.
3. **Get data → Blank query → Advanced editor**: paste the query shown on the page, with the
   dataset you want.

*Each row is scoped like its list. When the token expires or is revoked, the refresh fails until
the parameter has a new one.*

## 11.4 The AI assistant

*Overview → Assistant.* When an administrator has turned it on, the assistant *answers questions
about the records each person may see*. It reads only — it never changes anything — and *it
sends questions and the records it reads to Anthropic, the model provider*.

Examples of questions:

- *Which controls are overdue in Demo – Corp IT?*
- *Summarise the open high risks and their treatments.*
- *Which requirements of the baseline audit are non compliant, and why?*

Type the question under **Your question** and select **Send** (Enter sends; Shift+Enter starts a
new line). While it works it shows *Looking it up…*. Each answer lists the **Records cited**, with
links to them. **Clear conversation** starts again.

When the assistant is not set up, the page says **The assistant is off**:

![The assistant, turned off](images/12-assistant-page.png)

To turn it on, see [AI assistant settings](12-administration.md#ai-assistant).

---

Previous: [10. Third parties](10-third-parties.md) · Next: [12. Administration](12-administration.md)
