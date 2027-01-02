# 2. Finding your way around

Every Trioptix page has the same frame: the **menu** on the left, the **top bar** across the
top, and the page itself in the middle. Learn them once and every module works the same way.

![The dashboard, with the menu on the left and the top bar](images/03-dashboard-screen.png)

- [The menu](#the-menu)
- [The top bar](#the-top-bar)
- [The domain switcher](#the-domain-switcher)
- [Field help](#field-help)
- [Notifications](#notifications)
- [Theme: light, dark or system](#theme-light-dark-or-system)
- [The account menu](#the-account-menu)
- [Preferences: theme and which notifications reach you](#preferences)
- [Change your password](#change-your-password)
- [The settings page](#the-settings-page)
- [The product tour](#the-product-tour)
- [Help & docs](#help--docs)

---

## The menu

The menu groups the modules by area. **You only see what your role lets you use**: an auditee,
for example, sees little more than *My assignments*, and a reader sees no *Add* buttons.

| Group | Entries | Chapter |
|---|---|---|
| **Overview** | Dashboard, Metrics, Calendar, Quality checks, Assistant, My assignments | [11](11-dashboard-metrics.md), [7](07-controls-and-assets.md), [5](05-compliance.md#59-my-assignments-the-auditees-view) |
| **Compliance** | Audits, Campaigns, All assignments, Evidence | [5](05-compliance.md), [6](06-evidence.md) |
| **Risk** | Risk assessments, Risk scenarios, Business impact analyses, EBIOS RM studies, Risk acceptances, Security exceptions, Findings assessments, Findings | [8](08-risk.md) |
| **Security operations** | Vulnerabilities, Patches, Threat intelligence, Incidents | [9](09-security-operations.md) |
| **Third parties** | Third-party overview, Vendors, Vendor reviews, Vendor findings, Questionnaires | [10](10-third-parties.md) |
| **Controls & assets** | Applied controls, Policies, Kanban, Assets | [7](07-controls-and-assets.md) |
| **Library** *(folds away)* | Libraries, Frameworks, Reference controls, Threats, Risk matrices, Mapping sets | [4](04-libraries.md) |
| **Administration** *(folds away)* | *Organisation:* Domains, Perimeters, Labels. *Users & access:* Users, User groups, Teams, Invitations, Role assignments, Roles. *System:* Sign-in & SSO, General settings, Feature flags, Form customizer, Assistant settings, API integrations, Webhooks, Audit log | [12](12-administration.md) |

**Library** and **Administration** are folded to keep the menu short. Select the group name
(with the **›** arrow) to open it, and again to fold it. Administration is split into three
sections, *Organisation*, *Users & access* and *System*, and shows only the pages your role may open.

![Administration opened, with its three sections](images/03-menu-admin-groups.png)

The page you are on is highlighted. At the bottom of the menu:

- **Help & docs** — see [below](#help--docs).
- **Collapse menu** — shrinks the menu to icons only, to give the page more room. Hover over an
  icon to see its name; select **Expand menu** to bring the labels back. Trioptix remembers your
  choice.

![The collapsed menu](images/03-menu-collapsed.png)

On a narrow screen (a phone, or a small browser window) the menu hides behind a ☰ button at the
top left.

---

## The top bar

From left to right:

| Item | What it does |
|---|---|
| **Page title** (and a trail such as *Settings / Preferences*) | Where you are. Select a part of the trail to go back up. |
| **Domain** | Narrows every page to one domain. See [the domain switcher](#the-domain-switcher). |
| **Field help ON/OFF** | Shows or hides the explanation under every form field. See [Field help](#field-help). |
| 🔔 **Notifications** | Your latest notifications, with a red count of the unread ones. |
| 🖥 **Theme** | Light, dark, or the same as your computer. |
| **Your name** | The account menu. |

---

## The domain switcher

If your organisation keeps several domains — subsidiaries, business units, countries — the
**Domain** box at the top narrows everything to one of them: lists, dashboards, metrics and
the choices offered in forms.

1. Select the **Domain** box at the top.
2. Choose a domain, for example *Demo – Corp IT*. **All domains** shows everything you have
   access to.

![The dashboard narrowed to one domain](images/03-domain-switcher-corp.png)

The choice stays as you move from page to page, until you change it. You only see the domains
where you have a role. If you have a role on a single domain, the box is not shown at all.

---

## Field help

**Field help** decides how much explanation forms show.

- **ON** — every field shows the kind of value it expects (*Text*, *Number*, *Single choice*,
  *Link to a record*, a date…), whether it is required, its limits (*Up to 200 characters*)
  and, for harder fields, an explanation or an example.
- **OFF** — plain labels only, for a compact form once you know your way. An **(i)** next to a
  label opens its help when you need it.

![An Add form with field help turned on](images/03-field-help.png)

Select **Field help** in the top bar to switch. The setting is kept for your account.

---

## Notifications

Trioptix tells you when something needs you: an assignment was started for you, an auditee
submitted their answers, a risk acceptance waits for your decision, evidence expired, a vendor
answered a questionnaire, and so on.

1. Select the 🔔 bell in the top bar. The red number is how many you have not read.
2. The panel lists the latest ones. Select one to go straight to the record it is about; it is
   then marked as read.
3. Select **View all notifications** for the full list.

![The notification panel](images/03-notifications-panel.png)

![All notifications](images/12-notifications.png)

Whether you also get each notification **by email** is your choice: see
[Preferences](#preferences).

---

## Theme: light, dark or system

Select the 🖥 button in the top bar and choose **Light**, **Dark** or **System** (follow your
computer's setting).

![The theme menu](images/03-theme-menu.png)

---

## The account menu

Select your name at the top right.

![The account menu](images/03-account-menu-full.png)

| Entry | What it opens |
|---|---|
| **Settings** | The settings page: your own settings, and for administrators the installation's settings. |
| **Preferences** | Theme and notifications. |
| **Change password** | A new password for your account. |
| **Personal access tokens** | Tokens for scripts and reporting tools such as Power BI ([chapter 11](11-dashboard-metrics.md#feed-power-bi-and-other-reporting-tools)). |
| **Restart product tour** | Runs the tour again. |
| **Log out** | Signs you out. |

---

## Preferences

*Account menu → Preferences.*

![Preferences](images/03-preferences.png)

1. **Theme** — *System*, *Light* or *Dark*.
2. **Email me my notifications** — the master switch for email. Turned off, Trioptix sends you
   no email for any event; you still see notifications in the app.
3. **Notifications per event** — one row per kind of event, with two boxes:
   **In the app** (the bell) and **By email**. Untick what you do not want. For example, an
   approver may keep *Risk acceptance submitted* by email and turn off *Evidence expired*.
4. Select **Save**.

The events are: Assignment started, Assignment submitted, Changes requested on an assignment,
Assignment closed, Evidence expired, Applied controls overdue (daily), Risk acceptance
submitted, Audit ready for review, Audit review decided, Risk assessment ready for review,
Risk assessment review decided, Risk acceptance accepted, Risk acceptance rejected, Evidence
received through a request link, Questionnaire answered through a link, and Shared audit
opened by an external auditor.

---

## Change your password

*Account menu → Change password.*

![Change password](images/03-change-password.png)

1. Type your **Current password**.
2. Type the **New password**: at least 12 characters, not common, not only digits.
3. Select **Change password**.

You are signed out on your other computers and phones. If you signed in through single
sign-on, you have no Trioptix password: change it with your company instead.

---

## The settings page

*Account menu → Settings*.

![The settings page](images/03-settings-index.png)

Everyone sees **Preferences**, **Change password**, **Sign-in security** (two-step sign-in,
[chapter 1](01-getting-started.md#16-turn-on-two-step-sign-in)) and **Personal access tokens**.
Administrators also see **Sign-in**, **General**, **Feature flags**, **Labels**,
**Invitations**, **AI assistant**, **Webhooks** and **Audit log**, described in
[chapter 12](12-administration.md). The same pages are in the *Administration* group of the menu.

---

## The product tour

The first time you sign in, a short tour points at the main parts of the screen. Use
**Next** and **Back** (or the arrow keys); **Skip tour** ends it at any step; the last step's
**Finish** closes it. Restart it any time from *Account menu → Restart product tour* or from
**Help & docs**.

| Step | What it shows |
|---|---|
| 1 | **Welcome to Trioptix** — how the tour works. |
| 2 | **Navigation** — your work grouped by area; you only see the modules your role uses; *Collapse menu* leaves just the icons. |
| 3 | **Add records in place** — every register has an Add button; the form opens under the toolbar with Save and Cancel kept in view. |
| 4 | **Field help** — on, each field shows what it expects; off, plain labels with an (i). |
| 5 | **Form customizer** — administrators rename, require, reorder and add fields on every form. |
| 6 | **API integrations** — connect scanners, patch tools, inventories and feeds; test, map, import. |
| 7 | **Third-party governance** — vendors by criticality, reviews from questionnaire to approval, findings into the risk register. |
| 8 | **Dashboard** — risk trend, vulnerability aging, patch compliance, vendor tiers; hover, hide a series, pick a domain. |

<table><tr>
<td><img src="images/03-tour-1.png" alt="Tour step 1"></td>
<td><img src="images/03-tour-2.png" alt="Tour step 2"></td>
</tr><tr>
<td><img src="images/03-tour-3.png" alt="Tour step 3"></td>
<td><img src="images/03-tour-4.png" alt="Tour step 4"></td>
</tr><tr>
<td><img src="images/03-tour-5.png" alt="Tour step 5"></td>
<td><img src="images/03-tour-6.png" alt="Tour step 6"></td>
</tr><tr>
<td><img src="images/03-tour-7.png" alt="Tour step 7"></td>
<td><img src="images/03-tour-8.png" alt="Tour step 8"></td>
</tr></table>

---

## Help & docs

At the bottom of the menu. It shows:

- **Product tour** with **Restart product tour**;
- **User guide** with **Download the user guide (PDF)**: this whole guide as one file, to read
  offline or print;
- **API** — a link to the interactive API reference, for people who connect other tools;
- the **Version** and **Commit** you run — quote them when you report a problem.

![Help & docs](images/03-help.png)

---

Previous: [1. Getting started](01-getting-started.md) · Next: [3. Lists and records](03-lists-and-records.md)
