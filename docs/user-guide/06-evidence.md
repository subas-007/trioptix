# 6. Evidence

**Evidence** is what proves a requirement is met or a control works: a report, a screenshot,
an export, minutes of a meeting, or a link to a document kept elsewhere. Trioptix keeps each
piece of evidence with its **revisions** (versions), an **owner**, a **status** and an
**expiry date**, and links it to requirements and controls.

*Who: analysts and domain managers keep evidence; auditees upload it through their
assignments; anyone outside Trioptix can upload through a link you send them.*

- [The evidence register](#the-evidence-register)
- [Add evidence](#add-evidence)
- [Add a revision](#add-a-revision)
- [Ask someone to upload a file](#ask-someone-to-upload-a-file)
- [What the person you asked sees](#what-the-person-you-asked-sees)
- [Expiry](#expiry)
- [Export all evidence as a zip](#export-all-evidence-as-a-zip)

---

## The evidence register

*Compliance → Evidence.*

![The evidence register](images/evidence-list.png)

Each row shows the **Reference**, **Name**, **Current status**, **Expiry date**, **Owners** and
number of **Revisions**. Filter by **Domain** or **Status**.

Statuses: **Draft**, **Missing**, **In review**, **Approved**, **Rejected**, **Expired**.

## Add evidence

1. Select **Add evidence**.
2. Fill in **Name\*** (e.g. *Backup restore test log*), **Reference**, **Description**,
   **Domain\***, **Status**, **Expiry date**, **Owners** and **Labels**.
3. Select **Save**. The evidence exists, with no file yet.
4. Open it and [add a revision](#add-a-revision) with the file or link.

You can also create evidence straight from a requirement with **Upload new evidence**
([chapter 5](05-compliance.md#56-attach-evidence)).

## Add a revision

Open the evidence. The **Revisions** section lists every version: **Version** (*v1*, *v2*…),
**File or link** (select it to download or open), **Size**, **Observation** and **Created**.

![An evidence record with its revisions](images/12-evidence-revisions.png)

To add a version:

1. Under **Add a revision**, either choose a **File** (PDF, images, office documents, text,
   CSV, JSON or ZIP; up to 25 MB) or paste a **Link** (an `http` or `https` address).
2. Optionally write an **Observation**, e.g. *December restore test*.
3. Select **Upload**.

*A revision cannot be changed later: a new file means a new revision.* Old revisions stay, so
you can always show what the evidence looked like at the time of an audit.

---

## Ask someone to upload a file

When the file is with someone who has no Trioptix account — an IT operations lead, a
contractor, a vendor — send them an **upload link**. *What they upload becomes a new version of
this evidence, and of nothing else.*

1. Open the evidence, for example *Backup restore test log*.
2. Go to **Upload links → New upload link**.
3. Fill in:
   - **Recipient email** — optional; *the link is emailed when outgoing mail is set up.*
     E.g. `ops.lead@example.com`.
   - **Valid for** — e.g. *7 days*.
   - **Uploads allowed** — how many files they may send, e.g. *5*.
   - **What you need** — *shown to the recipient on the upload page*, e.g. *The restore test
     log for the December test.*
4. Select **Create link**.

   ![A new upload link, filled in](images/12-evidence-link-form.png)

5. The **Upload link** is shown — *it is shown only now: copy it if you need it again.* Select
   **Copy** to send it yourself, for example in a chat.

   ![The link made](images/12-evidence-link-made.png)

The table lists every link with **Sent to**, **Status** (*Open*, then used up or expired),
**Files** (*0 / 5*) and **Expires**. **Revoke** stops a link at once.

When a file arrives, you are notified (*Evidence received through a request link*) and it shows
as a new revision, with the sender's name and message.

## What the person you asked sees

They open the link — no sign-in — and see **Upload evidence**:

![The public upload page](images/12-evidence-upload-page.png)

- who is asking and for what (*Alex Morgan asks you for: Backup restore test log*), with your
  *What you need* text;
- how many files they can still send, and until when;
- **Your name or email\***, **File\*** (a PDF, document, spreadsheet, image, text file or zip,
  up to 25 MB) and **Message (optional)**;
- **Send file**.

They see nothing else in Trioptix.

---

## Expiry

Give evidence an **Expiry date** when it goes stale — a yearly penetration test report, a
quarterly access review. On that date its status becomes **Expired**, its owners are notified
(*Evidence expired*), and it counts on the dashboard under **Expired evidence**.
**Evidence expiring in 30 days** on the dashboard warns you ahead of time.

To renew it, add a new revision and set a new expiry date.

## Export all evidence as a zip

On the evidence list, **Export zip** downloads the evidence you see (with your search and
filters) in one zip file, for an auditor or an archive. Each evidence has its own folder,
*reference name*, with the file of its latest revision. A `manifest.csv` lists every evidence in
the export — including those that are only a link or have no file yet — with its status, expiry
date, version and a checksum of the file.

---

Previous: [5. Compliance audits](05-compliance.md) · Next: [7. Controls, policies and assets](07-controls-and-assets.md)
