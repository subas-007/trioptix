# 3. Lists and records

Almost everything in Trioptix — assets, controls, vulnerabilities, vendors, audits, risks — is
kept in a **register**: a list page, where each row opens a **record page**. Every register
works the same way, so this chapter applies everywhere. The examples use *Controls & assets →
Assets*.

- [The list page](#the-list-page)
- [Search](#search)
- [Filter](#filter)
- [Sort](#sort)
- [Pages of rows](#pages-of-rows)
- [Export to CSV](#export-to-csv)
- [Add a record](#add-a-record)
- [Fields you will meet in forms](#fields-you-will-meet-in-forms)
- [The record page](#the-record-page)
- [Edit a record](#edit-a-record)
- [Delete a record](#delete-a-record)
- [Who can do what](#who-can-do-what)

---

## The list page

![The Assets register](images/assets-list.png)

From top to bottom:

1. **The toolbar** — a search box, one or two filters, **More filters**, **Export CSV** and the
   **Add …** button (*Add asset* here).
2. **The table** — one row per record. The first column (usually *Reference*) is a link to the
   record page. Columns with **↕** can be sorted.
3. **Row actions**, on the right of each row: 👁 view, ✏ edit, 🗑 delete. You only see the
   actions your role allows.
4. **The footer** — **Rows per page**, the position (*1–8 of 8*), **Previous** and **Next**.

---

## Search

Type in the **Search …** box (*Search Assets*). The list narrows as you type, across names,
references and descriptions. Clear the box to see everything again.

## Filter

- The first filters sit in the toolbar, for example **Domain** and **Type**. Choose a value to
  keep only matching rows.
- **More filters** opens the other filters of that register (status, owner, criticality…).
- **Clear filters** puts every filter back.

Filters, search and sort add up: *Type = Supporting* and the search *cluster* together show
supporting assets whose name mentions "cluster". The [domain switcher](02-the-screen.md#the-domain-switcher)
at the top applies on top of all of them.

## Sort

Select a column heading with **↕** to sort by it. Select it again to reverse the order. The
arrow shows the current order: **↑** ascending, **↓** descending.

## Pages of rows

Long lists come in pages. Choose **Rows per page** (for example 50) and move with **Previous**
and **Next**.

## Export to CSV

**Export CSV** downloads the list **as you see it**: with your search, filters and sort, across
all pages, not just the one on screen. Open it in Excel, LibreOffice or any spreadsheet.
Only the records you are allowed to see are exported.

Some registers have more exports: **Export zip** on *Evidence* ([chapter 6](06-evidence.md)),
**Export** with CSV, Excel and PDF on an audit ([chapter 5](05-compliance.md#517-export-an-audit)),
and **Export XLSX** on a business impact analysis.

---

## Add a record

1. Select **Add …** (*Add asset*). The form opens **right under the toolbar**, pushing the list
   down. **Save** and **Cancel** stay in view at the bottom of the screen however long the form
   is.

   ![The Add asset form, with field help on](images/03-field-help.png)

2. Fill in the fields. Those with a red **\*** are required.
3. Select **Save**. The new record appears in the list, and a short message confirms it.
   If something is wrong, the form stays open and the field in question is marked in red with
   the reason under it (for example *Required* or *Up to 200 characters*).
4. **Cancel** closes the form without saving anything.

Your administrator can rename fields, make them required, reorder them, hide optional ones and
add new ones ([form customizer](12-administration.md#form-customizer)), so your forms may differ
slightly from the screenshots.

## Fields you will meet in forms

With [field help](02-the-screen.md#field-help) on, each field shows its kind next to its label.

| Kind | How to fill it |
|---|---|
| **Text** | Type. The limit is shown under the field (*Up to 200 characters*). |
| **Long text** | Type freely, several lines allowed. |
| **Number** | Digits, with `.` for decimals. |
| **Date** | Pick from the calendar or type it. |
| **Single choice** | Pick one value from the list. `—` means "none". |
| **Several choices** | Tick as many as apply. |
| **Link to a record** | Type a few letters to search, then pick the record (a domain, an owner, an asset…). Multi-link fields such as *Owners* accept several: pick again to add, × to remove. |
| **Yes / no** | Tick the box. |

**Domain** is required on almost every record: it says which part of the organisation owns
the record, and so who can see it. You can only pick domains where your role lets you add.

---

## The record page

Select a row's reference, its name, or 👁 to open the record.

![An asset record](images/assets-detail.png)

- **The trail** at the top (*Assets / Customer data*) takes you back to the list.
- **Details** shows the record's fields. A status, where the record has one, is shown as a
  coloured badge.
- **N empty fields** at the bottom of *Details* folds the fields with no value out of the way;
  select it to show them.
- **Edit** and **Delete** sit at the top right of *Details*. Some records have more buttons
  there, such as **Duplicate** on applied controls and policies.
- **Related records** follow in their own sections: an asset shows the risk scenarios and
  vulnerabilities that involve it; a control shows the requirements and risk scenarios that use
  it. Select a reference to jump there.

## Edit a record

1. On the record page select **Edit** (or ✏ in the list).
2. Change what you need. The same rules apply as when adding.
3. Select **Save**, or **Cancel** to leave without changing anything.

Every change is written to the [audit log](12-administration.md#audit-log) with who made it and
when.

## Delete a record

1. Select **Delete** on the record page (or 🗑 in the list).
2. A dialog asks **Delete *name*?** and warns **This cannot be undone.** If other records
   depend on it and would be deleted with it, they are listed under
   **These will be deleted too:** — read that list before you go on.
3. Deleting a **domain** also asks you to type its name to confirm, because everything in it
   goes with it.
4. Select **Delete**.

Records loaded from a library (frameworks, reference controls, threats, risk matrices) cannot
be deleted one by one: unload the library instead ([chapter 4](04-libraries.md)). A locked
audit or risk assessment cannot be changed until it is unlocked.

---

## Who can do what

What you see depends on your role in the record's domain (see the
[roles table](README.md#who-does-what)):

- **Readers** see lists and records but no *Add*, *Edit* or *Delete*.
- **Analysts** and **Domain managers** add, edit and delete in their domains.
- **Auditees** only see what was assigned to them.
- **Administrators** can do everything everywhere.

If a button you expect is missing, you probably lack the permission in that domain: ask your
administrator.

---

Previous: [2. Finding your way around](02-the-screen.md) · Next: [4. Libraries and frameworks](04-libraries.md)
