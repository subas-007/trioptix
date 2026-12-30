# 5. Compliance audits

An **audit** (sometimes called a compliance assessment) checks one **perimeter** against one
**framework**: for each requirement you record a result, what you saw, the controls that cover
it and the evidence that proves it. This chapter follows one audit from start to finish:
*Head office baseline audit 2027*, on the perimeter *Corporate network*, against the *Demo
Security Baseline*.

*Who: domain managers and analysts run audits; auditees answer the requirements assigned to
them; approvers review; external auditors get a read-only link.*

- [5.1 The audit list](#51-the-audit-list)
- [5.2 Create an audit](#52-create-an-audit)
- [5.3 The audit page](#53-the-audit-page)
- [5.4 Assess a requirement](#54-assess-a-requirement)
- [5.5 Record a gap as a control](#55-record-a-gap-as-a-control)
- [5.6 Attach evidence](#56-attach-evidence)
- [5.7 Add your own questions to a requirement](#57-add-your-own-questions-to-a-requirement)
- [5.8 Hand requirements to colleagues: assignments](#58-hand-requirements-to-colleagues-assignments)
- [5.9 My assignments: the auditee's view](#59-my-assignments-the-auditees-view)
- [5.10 Review and close an assignment](#510-review-and-close-an-assignment)
- [5.11 All assignments](#511-all-assignments)
- [5.12 Move the audit through its statuses](#512-move-the-audit-through-its-statuses)
- [5.13 Reviews by the reviewers](#513-reviews-by-the-reviewers)
- [5.14 Mark as done and lock](#514-mark-as-done-and-lock)
- [5.15 Implementation groups](#515-implementation-groups)
- [5.16 Infer results from another audit](#516-infer-results-from-another-audit)
- [5.17 Export an audit](#517-export-an-audit)
- [5.18 Share an audit with an external auditor](#518-share-an-audit-with-an-external-auditor)
- [5.19 Campaigns: the same audit on many perimeters](#519-campaigns-the-same-audit-on-many-perimeters)

---

## 5.1 The audit list

*Compliance → Audits.*

![The audit list](images/05-audits.png)

Each row shows the audit's **Reference**, **Name**, **Perimeter**, **Framework**, **Status**,
**Progress** (share of requirements assessed) and **Due date**. Filter by **Domain** or
**Perimeter**, search by name, and open an audit by its name. Everything in
[chapter 3](03-lists-and-records.md) applies.

## 5.2 Create an audit

Before you start, make sure the framework is loaded ([chapter 4](04-libraries.md#load-a-library))
and the perimeter exists ([chapter 12](12-administration.md#perimeters)).

1. Select **Add audit**.
2. Fill in the form:

   | Field | What to enter |
   |---|---|
   | **Name\*** | A name people will recognise, e.g. *Head office baseline audit 2027*. |
   | **Reference** | Your own code, e.g. *CA-1*. |
   | **Version** | e.g. *1.0*. |
   | **Description** | Purpose and scope, e.g. *Yearly check of the head office against the security baseline.* |
   | **Perimeter\*** | What is audited, e.g. *Corporate network*. The perimeter's domain becomes the audit's domain. |
   | **Framework\*** | e.g. *DEMO-SB - Demo Security Baseline*. Cannot be changed later. |
   | **Baseline audit** | Optional: an earlier audit on the same framework. Its results, observations, linked controls and evidence are copied in as a starting point. |
   | **Status** | Starts as *Planned*. |
   | **Due date** / **ETA** | When it must be finished / when you expect to finish. |
   | **Authors** | The people running the audit. They are notified of review decisions. |
   | **Reviewers** | The people who will validate it ([5.13](#513-reviews-by-the-reviewers)). |

   ![The Add audit form, filled in](images/05-audit-add-filled.png)

3. Select **Save**. The audit appears in the list with one requirement result per requirement
   of the framework, all *Not assessed*.

   ![The audit created](images/05-audit-created.png)

## 5.3 The audit page

Open the audit from the list.

![The top of an audit page](images/05-audit-detail-top.png)

From top to bottom:

- **Details** with the status badge (*Planned*, *In progress*, *In review*, *Done*,
  *Deprecated*) and the buttons **Export**, **Assignments**, **Infer results**, **Mark as
  done**, **Lock**, **Edit**, **Delete**.
- **Results** — **Progress** (share of requirements assessed), **Compliance** (share found
  compliant among those that apply), **Score** (if the framework is scored), and a bar of
  **Results of N requirements**: *Not assessed*, *Compliant*, *Partially compliant*,
  *Non compliant*, *Not applicable*.
- **Reviews** — see [5.13](#513-reviews-by-the-reviewers).
- **Shared with auditors** — see [5.18](#518-share-an-audit-with-an-external-auditor).
- **Implementation groups** — see [5.15](#515-implementation-groups).
- **Sections** — each section of the framework with how many of its requirements are assessed
  (*2 of 4*). Select a section to jump to it.
- **Requirements** — every requirement with its **Result**, **Status** and **Score**.

![The requirements table](images/05-audit-requirements.png)

In the **Requirements** table:

- **Search requirements** finds a requirement by reference or text.
- **Result** (the filter) shows only, say, the *Non compliant* ones.
- **Show unselected** also lists requirements outside the chosen implementation groups.
- The result of each requirement can be changed **right in the table**, from its drop-down,
  for a quick pass. Select the requirement's name to open its full page.

![Requirements filtered to one result](images/05-audit-requirements-filtered.png)

## 5.4 Assess a requirement

Select a requirement in the table, for example **RES-1 Backups**.

![A requirement before assessment](images/05-requirement.png)

The top card, **Requirement**, shows the requirement's text from the framework: its
**Description**, **Annotation** and **Typical evidence** (what an auditor usually asks for). The
badge on the right is its current result.

The **Assessment** card is where you work:

1. **Result\*** — select one: **Not assessed**, **Compliant**, **Partially compliant**,
   **Non compliant**, **Not applicable**.
2. **Status\*** — where the work stands: **To do**, **In progress**, **In review**, **Done**.
3. **Score this requirement** — tick it if the framework uses scores, then enter a whole number
   within the range shown.
4. **Observation** — what you saw. *Required when the result is Not applicable*: say why it
   does not apply.
5. **Applied controls** — type to search and pick the controls that cover the requirement.
6. **Evidence** — type to search and pick existing evidence.
7. **Reviewer flag** (for reviewers): **Review state** — *No flag*, *Changes requested*,
   *Resubmitted*, *Accepted* — and a **Review note**.
8. Select **Save**, or press `Ctrl+S` (`⌘S` on a Mac). *Changes saved.* confirms it.

![Partially compliant, with an observation](images/05-requirement-filled.png)

If you try to leave with unsaved changes, Trioptix asks before discarding them.

![Saved](images/05-requirement-saved.png)

When the requirement belongs to an open assignment, a banner at the top says so: an assignee
sees *You are answering this requirement in an assignment…*; others see who is working on it.

## 5.5 Record a gap as a control

When a requirement is not (fully) met, record what will fix it as an **applied control**,
without leaving the page.

1. On the requirement, select **Create control from gap**.
2. **Create a control for this gap** opens below. Fill in **Name\*** (e.g. *Quarterly restore
   test*), **Owners**, **ETA** and **Priority**.
3. Select **Create and link**. The control is created with status *To do* in the audit's
   domain and linked to this requirement. It now appears in *Applied controls*, on the
   [kanban](07-controls-and-assets.md#kanban) and on the [calendar](07-controls-and-assets.md#calendar).

![Create a control for this gap](images/05-requirement-gap.png)

## 5.6 Attach evidence

To link evidence that already exists, pick it in the **Evidence** field and save.

To add new evidence from here:

1. Select **Upload new evidence**.
2. Give it a name, then choose a **file** or paste a **link** (to SharePoint, Confluence…).
3. Confirm. Trioptix *creates an evidence in the audit's domain with this file or link and
   links it here*.

![Upload new evidence](images/05-requirement-upload-evidence.png)

Evidence has its own register, with versions and expiry dates: see
[chapter 6](06-evidence.md).

## 5.7 Add your own questions to a requirement

Sometimes a requirement is easier to answer as a few questions. **Add question** adds *a
question for this requirement in this audit only*:

1. Select **Add question**.
2. Type the **Question** and choose its **Answer type**: **One choice**, **Several choices** or
   **Free text**.
3. For choices, list them under **Choices**. A choice can carry a result and a score.
4. Save.

When questions have results and scores, *your answers set the result and the score*; otherwise
you answer the questions and set the result yourself.

---

## 5.8 Hand requirements to colleagues: assignments

An **assignment** gives a set of requirements to one or more people (or teams) to answer. It
goes through these steps:

**Draft** → (**Start**) → **In progress** → (**Submit for review**) → **Submitted** →
**Closed**, or back to the assignees with **Request changes**.

### Create an assignment

1. On the audit page, select **Assignments**.
2. Under **New assignment**:
   - **Assignees** — type and pick people, e.g. *Theo Auditee*.
   - **Teams** — or pick a team: *every member of a chosen team works on the assignment*.
   - **Requirements\*** — tick the requirements to hand over, e.g. *GOV-3 Security awareness*
     and *ACC-1 Strong authentication*. Requirements *already assigned* in another open
     assignment are greyed out.
3. Select **Create assignment**. It is saved as a **Draft**; nobody is notified yet.

![New assignment, filled in](images/05-assignments-new-filled.png)

![The assignment as a draft](images/05-assignment-draft.png)

Each assignment card shows **Assignees**, **Framework**, **Last change**, **Progress**
(*0 of 2 assessed*), its **Requirements** and a **History** of every step. A draft can be
deleted (the requirements and their answers stay).

### Start it

Select **Start** on the card, or **Start all drafts** at the top to start every draft at once.
The assignment becomes **In progress** and the assignees are notified (in the app, and by email
if they want it).

![The assignment started](images/05-assignment-started.png)

## 5.9 My assignments: the auditee's view

*Who: the person who received the assignment, here Theo Auditee.*

An auditee's menu shows only **My assignments**. Each assignment is a card with its audit, its
requirements and its progress.

![My assignments, as Theo sees it](images/06-auditee-landing.png)

1. Select **Open** to see the audit, limited to the requirements given to you.

   ![The audit, as the auditee sees it](images/06-auditee-assignment.png)

2. Select a requirement, set its **Result**, write an **Observation**, link or upload
   **Evidence**, and **Save** — exactly as in [5.4](#54-assess-a-requirement).

   ![The auditee answering GOV-3](images/06-auditee-answer.png)

3. Do this for every requirement in the assignment. The progress bar fills up.

   ![All requirements answered](images/06-auditee-ready.png)

4. Back on **My assignments**, select **Submit for review**.

   If a requirement is still *Not assessed*, Trioptix refuses and names it:
   *Assess these requirements before submitting: GOV-3, ACC-1.*

   ![Submitting too early](images/06-auditee-submit-refused.png)

5. Once submitted, the card shows **Submitted** and the person who handed out the work is
   notified. You can no longer change the answers unless they send it back.

   ![Submitted](images/06-auditee-submitted.png)

If changes are requested, the card shows **Changes requested** with the reviewer's notes, and
**Review responses** takes you to the answers to fix. Fix them and submit again.

## 5.10 Review and close an assignment

*Who: the domain manager or analyst who created the assignment.*

You get a notification *Assignment submitted*.

![The notification](images/06-notifications.png)

1. Open the audit, then **Assignments**. The card shows **Submitted**, the progress and the
   history.

   ![A submitted assignment](images/06-manager-submitted.png)

2. Read the answers: select each requirement link on the card.
3. Then choose:
   - **Close** — the answers are accepted; the assignment is finished.
   - **Request changes** — type **Notes** (up to 2,000 characters) telling the assignees what
     to change, then **Request changes**. They are notified and see your note.

     ![Request changes](images/07-request-changes.png)

   - **Back to draft** — takes the assignment back to draft, to change its people or
     requirements.

A closed assignment can be reopened with **Reopen for review**.

## 5.11 All assignments

*Compliance → All assignments* lists every assignment you can see, across all audits, with its
**Audit**, **Framework**, **Domain**, **Assignees**, **Status**, **Requirements**, **Progress**
and **Updated** date. Filter by **Domain** or **Audit** to follow the work in progress.

![All assignments](images/07-all-assignments.png)

---

## 5.12 Move the audit through its statuses

Select **Edit** on the audit and change **Status**:

| Status | Meaning |
|---|---|
| **Planned** | Created, work not started. |
| **In progress** | Being assessed. |
| **In review** | Assessment finished; the reviewers are asked to validate it. |
| **Done** | Finished. |
| **Deprecated** | Kept for history, no longer current. |

![Editing the audit, status In review](images/07-audit-edit.png)

## 5.13 Reviews by the reviewers

When an audit with **Reviewers** is set to **In review**, each reviewer is notified
(*Audit ready for review*) and the **Reviews** section lists them.

As a reviewer, open the audit and in **Reviews** choose:

- **Validate audit** — *your validation counts until the audit is edited again*; or
- **Request changes** — say what should change; the authors are notified.

Reviewers can also flag single requirements with the **Reviewer flag** on the requirement page
([5.4](#54-assess-a-requirement)). Until the audit is in review, the section says *Reviews start
when the audit is set to In review.*

## 5.14 Mark as done and lock

- **Mark as done** sets the status to *Done*. If some requirements are still not assessed,
  Trioptix lists them and asks **Mark the audit as done?** — confirm to do it anyway.
- **Lock** freezes the audit: nobody can change it or its requirement results
  (*This audit is locked. Unlock it to make changes.*). Use it once the audit is signed off.
  **Unlock** reverses it.

## 5.15 Implementation groups

Some frameworks sort requirements into tiers — CIS *IG1/IG2/IG3*, or *Core* and *Advanced*. The
**Implementation groups** card shows which groups this audit covers. Select **Change** and tick
the groups that apply: *only requirements in the selected groups count* in progress and
compliance; *changing the selection keeps every answer*.

## 5.16 Infer results from another audit

If you already audited the same perimeter against another framework, Trioptix can fill this
audit's empty results through a [mapping set](04-libraries.md#mapping-sets).

1. Select **Infer results**.
2. **Take results from** — choose the other audit.
3. Select **Preview**. Trioptix shows how many requirements *would be filled* and how many *keep
   the result set by hand*.
4. Select **Fill N requirements**.

![Infer results from another audit](images/07-infer-results.png)

Only requirements that are *not assessed yet* are filled. Results you set by hand are never
changed. Inferred results are marked **Inferred** until someone saves them, which makes them
their own.

## 5.17 Export an audit

Select **Export** and choose:

![The Export menu](images/05-audit-export-menu.png)

- **CSV** — one row per requirement, for spreadsheets.
- **Excel (XLSX)** — the same, formatted.
- **PDF** — a report to send or print.

## 5.18 Share an audit with an external auditor

An external auditor does not need an account. You give them a **read-only link** to the audit:
summary, results per section and each requirement. *Every view and download is logged.*

1. On the audit page, go to **Shared with auditors**.
2. Fill in:
   - **Recipient name** — e.g. *Jordan Lee*.
   - **Recipient email** — *the link is emailed when mail is set up.*
   - **Message** — e.g. *Read-only access to our 2027 baseline audit, ahead of fieldwork.*
   - **Let them download evidence files** — tick to include *the latest file of each evidence
     on the requirements*.
   - **Days the link works** — e.g. *14*.
3. Select **Make link**.

   ![The share form](images/07-share-form.png)

4. *The link was emailed. You can also copy it now: it is shown only once.* Select **Copy** if
   you want to send it another way.

   ![The link, shown once](images/07-share-link.png)

The table under the form lists every link: **Recipient** (and *with files*), whether the
**Link** is working, **Link works until**, **Views** and **Downloads**. **Log** shows every
view and download, newest first. **Withdraw link** stops it at once.

What the auditor sees when they open the link: the audit's name, framework, who shared it and
until when, your message, a **Summary** (*In scope*, *Assessed*, *Compliance*, *Score*), the
**Results per section** and each requirement with its result and observation.

![What the external auditor sees](images/07-share-auditor-view.png)

You are notified the first time they open it (*Shared audit opened by an external auditor*).

---

## 5.19 Campaigns: the same audit on many perimeters

A **campaign** runs one framework across several perimeters at once — for example the yearly
baseline review of every office.

1. *Compliance → Campaigns* → **Add Campaign**.
2. Fill in **Name\***, **Description**, **Domain\***, **Framework\***, **Perimeters\*** (pick
   several), **Status**, **ETA** and **Due date**.
3. Select **Save**. Trioptix creates one audit per perimeter, named after the campaign.

The campaign page shows the combined **Progress** and **Compliance**, and an **Audits** table
with each perimeter's audit, its status, progress and compliance. Open an audit from there and
work on it as described above.

![A campaign](images/07-campaign.png)

---

Previous: [4. Libraries and frameworks](04-libraries.md) · Next: [6. Evidence](06-evidence.md)
