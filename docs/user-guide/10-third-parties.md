# 10. Third parties

The **Third parties** group manages your suppliers: who they are and how critical, when each
must be reviewed, the questionnaires you send them, and the findings that come out of reviews.

*Who: analysts and domain managers; vendors answer questionnaires through a link, without an
account.*

- [10.1 Third-party overview](#101-third-party-overview)
- [10.2 Vendors](#102-vendors)
- [10.3 Questionnaires](#103-questionnaires)
- [10.4 Vendor reviews](#104-vendor-reviews)
- [10.5 Send a questionnaire to a vendor](#send-a-questionnaire-to-a-vendor)
- [10.6 What the vendor sees](#106-what-the-vendor-sees)
- [10.7 Read the answers](#107-read-the-answers)
- [10.8 Vendor findings](#108-vendor-findings)

---

## 10.1 Third-party overview

*Third parties → Third-party overview.*

![The third-party overview](images/12-third-party.png)

- **Third-party KPIs**: **Total vendors**, **Overdue reviews**, **High-risk vendors**, **Open
  findings**. Select a tile to open the matching list.
- **Vendors by criticality tier** and **Open findings by severity**.
- **Renewals and reviews** — what needs attention, soonest first: *Review overdue*,
  *Contract expired*, *Finding overdue*, upcoming *Renewal*, each with its date.

## 10.2 Vendors

*Third parties → Vendors.*

![Vendors](images/vendors-list.png)

**Add Vendor** asks for:

| Field | What to enter |
|---|---|
| **Name\***, **Reference**, **Description**, **Domain\*** | Who they are. |
| **Category** | SaaS application, Cloud infrastructure, IT / managed services, Professional services, Payments / finance, Hardware / supply, Logistics, Other. |
| **Service provided** | What they do for you. |
| **Criticality tier** | Critical, High, Medium, Low. |
| **Data classification** | The most sensitive data they handle: No company data, Public, Internal, Confidential, Restricted / personal data. |
| **Status** | Where the relationship stands (e.g. onboarding, active). |
| **Internal owner** | Who looks after the relationship. |
| **Risk score** | Your rating. |
| **Review frequency** | Annual, Semi-annual… Trioptix works out **Next review due** from it. |
| **Contract start**, **Contract end** | The contract dates. |
| **Website**, **Contact email** | The contact email is where questionnaires go by default. |
| **Labels** | Free tags. |

The vendor page lists the vendor's **Vendor reviews** and **Vendor findings**.

![A vendor](images/vendors-detail.png)

## 10.3 Questionnaires

*Third parties → Questionnaires.* A questionnaire is a reusable list of questions.

1. Select **Add Questionnaire**: **Name\*** (e.g. *Vendor security questionnaire*),
   **Domain\***, **Description**, and an **Introduction** shown to the person answering
   (e.g. *Please answer each question. You can save and come back.*). Save and open it.
2. Under **Questions**, select **Add question**:
   - **Question\*** — e.g. *Do you enforce multi-factor authentication for all staff?*
   - **Answer type** — **One choice**, **Several choices** or **Free text**.
   - **Choices** — one per line, with **Add choice**. *Give a choice a result or a score to
     have the answers set them. Leave both empty for information only.* For example:
     *Yes, for everyone* → Compliant, 10; *For administrators only* → Partially compliant, 5;
     *No* → Non-compliant, 0.
   - Select **Add question**.

   ![Adding a question with scored choices](images/11-question-filled.png)

3. Repeat for each question.

![The questionnaire, ready](images/11-questionnaire-ready.png)

You can send a questionnaire on its own from its **Sent by link** section (to anyone), or as part
of a vendor review (next sections).

## 10.4 Vendor reviews

A **vendor review** is one assessment of a vendor — onboarding, the yearly review.

1. *Third parties → Vendor reviews* → **Add Vendor review**.
2. Fill in **Name\*** (e.g. *2026 annual review*), **Vendor\***, **Status**, **Due date**,
   **Reviewers**, the **Evidence reviewed** (select **Add evidence** for each: a type such as
   *SOC 2 report* or *ISO/IEC 27001 certificate*, and a note), linked **Evidence** records, and
   the **Conclusion**.
3. Select **Save**.

![A vendor review](images/11-vendor-review.png)

Review statuses: **Not started** → **Questionnaire sent** → **Under review** → **Remediation
required**, **Approved** or **Rejected**.

## Send a questionnaire to a vendor

*10.5.* On the vendor review, under **Sent by link**:

1. **Questionnaire\*** — e.g. *Vendor security questionnaire*.
2. **Recipient name** and **Recipient email** — *the link is emailed when mail is set up. On a
   vendor review, empty means the vendor's contact email.*
3. **Message** — e.g. *Our yearly supplier review: please answer by the end of next month.*
4. **Days the link works** — e.g. *14*.
5. Select **Send**.

![Sending from the review](images/11-review-send.png)

*The link was emailed. You can also copy it now: it is shown only once.* Sending marks the review
**Questionnaire sent**; submitted answers move it to **Under review**.

![Sent](images/11-review-sent.png)

## 10.6 What the vendor sees

The vendor opens the link — no account, no sign-in:

![The vendor's form](images/11-vendor-form.png)

- the questionnaire's name and the vendor's name, who sent it and the answer-by date;
- your introduction and message;
- the questions: buttons for choices, a box for free text;
- **Your name** — *needed to submit*;
- **Save draft** — *Draft saved. You can come back to this link later*;
- **Submit** — sends the answers;
- **Attached files** — **Attach a file** (a PDF, document, spreadsheet, image, text file or
  zip, up to 25 MB) and **Attach**, e.g. their SOC 2 report.

![Answered, before submitting](images/11-vendor-form-filled.png)

After **Submit** the form thanks them and becomes read-only.

![Submitted](images/11-vendor-form-submitted.png)

## 10.7 Read the answers

You are notified (*Questionnaire answered through a link*). Open the vendor review, or the
questionnaire, and select the response under **Sent by link**.

![The vendor's answers](images/12-questionnaire-answers.png)

The response shows who answered, **Status** (*Submitted*), **Link** (*Answered*), **Link works
until**, the **Result** and **Score** worked out from the scored choices, when it was
**Submitted** and by whom, every **Answer**, and the **Attached files**.

- **Send back for changes** reopens the form for the vendor.
- **Withdraw link** stops the link.

Then set the review's status — **Approved**, **Remediation required** or **Rejected** — and
record what needs fixing as vendor findings.

## 10.8 Vendor findings

*Third parties → Vendor findings.* **Add Vendor finding**: **Name\*** (e.g. *No MFA on the
analyst console*), **Reference**, **Description**, **Vendor\***, **Vendor review**, **Severity**,
**Status**, **Owners**, **Due date**, and **Linked risks** (risk scenarios in your register).

![Vendor findings](images/vendor-findings-list.png)

Open findings count on the overview and the vendor page; overdue ones appear under *Renewals and
reviews* as *Finding overdue*.

---

Previous: [9. Security operations](09-security-operations.md) · Next: [11. Dashboard, metrics and the assistant](11-dashboard-metrics.md)
