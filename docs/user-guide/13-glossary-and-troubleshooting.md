# 13. Glossary and troubleshooting

- [13.1 Glossary](#131-glossary)
- [13.2 Troubleshooting](#132-troubleshooting)
  - [Signing in](#signing-in)
  - [Seeing and changing things](#seeing-and-changing-things)
  - [Audits, evidence and assignments](#audits-evidence-and-assignments)
  - [Links sent to other people](#links-sent-to-other-people)
  - [Integrations, webhooks and the assistant](#integrations-webhooks-and-the-assistant)
- [13.3 Limits worth knowing](#133-limits-worth-knowing)
- [13.4 Messages and what they mean](#134-messages-and-what-they-mean)

---

## 13.1 Glossary

| Term | Meaning | Where |
|---|---|---|
| **Applied control** | A measure your organization runs or plans: a policy, a process, a tool. It has an owner, a status, a due date and an effort. | [7](07-controls-and-assets.md) |
| **Assessment** | Your answer for one requirement of an audit: a result, a status, an observation, evidence and controls. | [5.4](05-compliance.md#54-assess-a-requirement) |
| **Asset** | Something of value. A *primary* asset is a business process or information. A *supporting* asset is what it runs on (servers, software, people, sites). | [7](07-controls-and-assets.md) |
| **Assignment** | A set of requirements of an audit handed to auditees to answer, then reviewed and closed. | [5.8](05-compliance.md#58-hand-requirements-to-colleagues-assignments) |
| **Audit** | An assessment of one perimeter against one framework. Also called a compliance assessment. | [5](05-compliance.md) |
| **Audit log** | The record of who changed what, and when. | [12.16](12-administration.md#audit-log) |
| **Auditee** | A person asked to answer requirements through an assignment. | [5.9](05-compliance.md#59-my-assignments-the-auditees-view) |
| **Baseline** | An earlier audit whose answers a new audit starts from. | [5.2](05-compliance.md#52-create-an-audit) |
| **BIA** | Business impact analysis: how much a disruption of each asset hurts over time, and how long you can tolerate it. | [8](08-risk.md#business-impact-analysis) |
| **Campaign** | The same framework audited across many perimeters at once. | [5.19](05-compliance.md#519-campaigns-the-same-audit-on-many-perimeters) |
| **Current risk** | The risk level with the controls in place today. | [8](08-risk.md) |
| **Domain** | A box for records (business unit, subsidiary, client). People see only the domains they have a role in. | [12.2](12-administration.md#domains) |
| **EBIOS RM** | A French risk-management method, run here as five workshops. | [8](08-risk.md) |
| **Enclave** | A sealed area inside a domain. Only people given a role on the enclave itself see its records. | [12.2](12-administration.md#domains) |
| **Evidence** | A file or link that proves a requirement or a control, with revisions, a status and an expiry date. | [6](06-evidence.md) |
| **FAIR** | Factor Analysis of Information Risk: estimates a risk in money as a range, using frequency and loss per event. | [8](08-risk.md) |
| **Feature flag** | A switch that turns a whole module on or off for everyone. | [12.11](12-administration.md#feature-flags) |
| **Field help** | The small hints under each form field (type, format, limits). Switch it on or off in the top bar. | [2](02-the-screen.md#field-help) |
| **Finding** | A problem found by a pen test, an audit, a bug bounty or yourself, followed until it is resolved. | [8](08-risk.md) |
| **Framework** | A standard or regulation broken down into requirements, for example NIST CSF 2.0. | [4](04-libraries.md) |
| **Implementation group** | A subset of a framework's requirements, for example a "basic" tier, that you can choose to audit. | [5.15](05-compliance.md#515-implementation-groups) |
| **Incident** | A security event you handle, with its timeline from detection to closure. | [9](09-security-operations.md) |
| **Indicator** | A piece of threat intelligence: an IP address, domain, URL, file hash, email, CVE, threat actor or campaign. | [9](09-security-operations.md) |
| **Inherent risk** | The risk level with no controls at all. | [8](08-risk.md) |
| **Label** | A short tag to filter records across domains. | [12.12](12-administration.md#labels) |
| **Library** | A package of content to load: frameworks, reference controls, threats, risk matrices, mappings. | [4](04-libraries.md) |
| **Mapping set** | How the requirements of one framework match another's, so one audit's answers can fill another. | [4](04-libraries.md), [5.16](05-compliance.md#516-infer-results-from-another-audit) |
| **Metric** | A number Trioptix counts for you over time (count, sum or average of a field). | [11.2](11-dashboard-metrics.md#112-metrics) |
| **MTD / RPO / RTO** | Maximum tolerable downtime / Recovery point objective (how much data you can lose) / Recovery time objective (how fast you must be back), in hours. | [7](07-controls-and-assets.md) |
| **Perimeter** | The scope of an audit or risk assessment inside a domain. | [12.3](12-administration.md#perimeters) |
| **Personal access token** | A key that lets a script or a reporting tool use the API as you. | [11.3](11-dashboard-metrics.md#113-personal-access-tokens) |
| **Quality checks** | A page that lists gaps in your data, such as controls with no owner or evidence with no file. | [7](07-controls-and-assets.md) |
| **Questionnaire** | A set of questions sent to a vendor through a link. Choices can carry scores. | [10](10-third-parties.md) |
| **Reference control** | A control from a library (a catalogue entry). An applied control can be based on it. | [4](04-libraries.md) |
| **Requirement** | One item of a framework that you must meet. | [5](05-compliance.md) |
| **Residual risk** | The risk level expected once the planned controls are in place. | [8](08-risk.md) |
| **Risk acceptance** | A formal decision, by an approver, to live with a risk until a date. | [8](08-risk.md) |
| **Risk assessment** | A study of the risks on a perimeter, rated on a risk matrix. | [8](08-risk.md) |
| **Risk matrix** | The grid of probability × impact that gives a risk level. | [4](04-libraries.md) |
| **Risk scenario** | One risk: a threat acting on assets, with its ratings, controls and treatment. | [8](08-risk.md) |
| **Role** | A set of rights (view, add, change, delete) given in one or more domains. | [12.8](12-administration.md#roles-and-role-assignments) |
| **SCIM** | A standard your identity provider uses to create, update and deactivate accounts for you. | [12.13](12-administration.md#sign-in-and-single-sign-on) |
| **Security exception** | A known, approved deviation from a requirement or control, with an expiry. | [8](08-risk.md) |
| **Single sign-on (SSO)** | Signing in with your organization's identity provider through OpenID Connect or SAML. | [12.13](12-administration.md#sign-in-and-single-sign-on) |
| **Team** | People who work together. Teams give no rights but can own controls and receive assignments. | [12.6](12-administration.md#teams) |
| **Threat** | Something that can cause harm, from a library or your own. | [4](04-libraries.md) |
| **Treatment** | What you decide for a risk: *Mitigate, Accept, Avoid, Transfer*, or leave it *Open*. | [8](08-risk.md) |
| **Two-step sign-in** | A second step after the password: a code from an authenticator app, or a security key. | [1.6](01-getting-started.md#16-turn-on-two-step-sign-in) |
| **Vendor review** | A periodic check of a supplier, usually with a questionnaire, ending in *Approved* or *Rejected*. | [10](10-third-parties.md) |
| **Vulnerability** | A weakness found by a scanner or reported, tracked until patched. | [9](09-security-operations.md) |
| **Webhook** | A signed message Trioptix sends to another system when an event happens. | [12.15](12-administration.md#webhooks) |

---

## 13.2 Troubleshooting

Each entry gives the **symptom**, the **likely cause**, and **what to do**.

### Signing in

**"Invalid credentials."**
The email or password is wrong. Passwords are case-sensitive. Check Caps Lock, or use
[Forgot your password](01-getting-started.md#14-forgot-your-password).

**"Too many failed attempts. Try again in a few minutes."**
After 5 wrong passwords in 15 minutes, sign-in pauses for that account. Wait 15 minutes. Don't
keep trying, because every attempt counts. If you're sure the password is right, reset it.

**The password reset email doesn't arrive.**
- Check the spam folder.
- The link is sent only if an account exists for that address. The page doesn't say whether one
  does, to protect privacy.
- You can ask at most 5 times an hour. After that you see *Too many requests. Try again in an
  hour.*
- If no one gets any email, ask your administrator to check the server's mail settings.

**"This link is invalid or has expired."**
Reset links work **once** and for **one hour**. Invitation links work for **7 days**. Ask for a
new one: *Forgot password* again, or ask the administrator for a **New link** on the invitation.

**I lost the phone with my authenticator app.**
Use one of your recovery codes: *Use a recovery code* on the two-step page. If you have none
left, ask an administrator to **Reset two-step sign-in** on your user page
([12.4](12-administration.md#users)). You then set it up again.

**"This sign-in has expired. Start again."**
You took too long between the password and the code. Sign in again from the start.

**I'm signed out in the middle of my work.**
A session ends after **1 hour without activity**, or **10 hours** at most. Changing your password
also signs out your other sessions. Save forms before a long break.

**There is no "Continue with …" button on the sign-in page.**
Single sign-on isn't switched on. An administrator sets it up in
[Sign-in settings](12-administration.md#sign-in-and-single-sign-on).

**"Single sign-on did not complete."**
The identity provider refused you, or the account isn't linked. Try again, or sign in with your
password if that is allowed. If it keeps happening, the administrator checks:
- that the redirect URI or reply URL is registered in the identity provider;
- that *Create an account at first single sign-on* is on, or that you already have an account.

### Seeing and changing things

**A menu entry described in this guide is missing.**
One of three things:
1. Your role doesn't include that kind of record.
2. The module is switched off in [Feature flags](12-administration.md#feature-flags).
3. The entry is in a closed group. Click *Library* or *Administration* to open it.

**"You do not have access."**
Your role doesn't allow this page or action in this domain. Ask an administrator to add you to
the right [group](12-administration.md#user-groups).

**I can't see a record that a colleague can see.**
It is in a domain where you have no role, or in an enclave. Check the domain switcher too. If it
is set to one domain, other domains are hidden.

**There's no Domain box in the top bar.**
You have access to only one domain, so there is nothing to switch between.

**There's no Edit or Delete button on a record.**
- Your role allows viewing only, or the record comes from a library (library content is
  read-only).
- Or it is a built-in item, such as a built-in role or group.
- Or the audit or risk assessment is **locked**: unlock it first, if your role allows it.

**"Delete" is refused for a library.**
A library can't be unloaded while something uses it (an audit on its framework, a scenario on its
matrix) or while another library depends on it. Remove those first.

**A field I need isn't on the form, or a field I don't use is in the way.**
An administrator can add, hide or require fields in the
[Form customizer](12-administration.md#form-customizer).

**"The form could not be saved."**
Look for the red message under a field. It says what is missing or wrong, for example a required
field, a value that is too long, or a wrong format. With [Field help](02-the-screen.md#field-help)
on, each field shows its rules before you type.

**A list shows fewer rows than expected.**
A filter or search is still active. Click **Clear filters**. Also check the domain switcher and
the *Active* filter on Users.

### Audits, evidence and assignments

**An auditee says they can't see their assignment.**
The assignment is still *Draft*. Click **Start** ([5.8](05-compliance.md#58-hand-requirements-to-colleagues-assignments)).
Also check that the person is in the assignment's assignees, or in its team.

**An auditee can't change an answer any more.**
They submitted it. The reviewer can **Request changes** to send it back.

**I can't mark the audit as done.**
Reviewers may still have to validate it, or requirements may still be unanswered. See
[5.12–5.14](05-compliance.md#512-move-the-audit-through-its-statuses).

**Evidence shows "Expired" although nobody changed it.**
Its expiry date has passed. *Expired* is worked out from the date. Upload a new revision and set
a later date.

**The evidence zip is missing a file.**
The zip holds the **latest** file of each evidence. Evidence with only a link and no file appears
in `manifest.csv` only.

### Links sent to other people

**The upload link or questionnaire link "has expired or was withdrawn".**
Each link has an end date and can be revoked. Make a new one from the evidence or the vendor
review.

**The external auditor's link doesn't work.**
The share link is shown **once** when you make it. If it was lost, **Withdraw link** and make a
new one ([5.18](05-compliance.md#518-share-an-audit-with-an-external-auditor)).

### Integrations, webhooks and the assistant

**An API integration import fails.**
Open the integration and test it with the **Live troubleshooter**. It shows exactly what came back and why.
See [9](09-security-operations.md).

**The webhook endpoint is refused when saving.**
Addresses inside your own network are refused unless the server allows them. Use the public
address of the receiver, or ask the person running the server.

**Webhook deliveries show "Retrying" or "Failed".**
Open the webhook. The *Response* column shows what the receiver answered. Use **Send test** after
fixing the receiver. If the receiver uses a self-signed certificate in a test lab, untick *Check
the TLS certificate*.

**The assistant says "The assistant is off".**
An administrator hasn't turned it on, or there is no API key
([12.14](12-administration.md#ai-assistant)).

**The assistant doesn't know about a record.**
It reads only records **you** may see, and it answers from what it finds. Name the record, its
reference or its domain in your question.

---

## 13.3 Limits worth knowing

| What | Limit |
|---|---|
| Wrong passwords before a pause | 5 in 15 minutes for an account |
| Password length | at least 12 characters |
| Password reset link | 1 hour, works once; at most 5 requests an hour |
| Invitation link | 7 days |
| Session | 1 hour without activity; 10 hours at most |
| Personal access token | at most 365 days |
| Label | at most 36 characters |
| Names of most records | at most 200 characters |
| Ticket status refresh | about every 15 minutes |

---

## 13.4 Messages and what they mean

| Message | Meaning |
|---|---|
| *Page not found* | The record was deleted, or the link is wrong. Click **Back to home**. |
| *You do not have access* | Your role doesn't allow this. |
| *Something went wrong* | An unexpected error. Try again. If it repeats, tell your administrator the time it happened. They can find it in the server logs. |
| *The form could not be saved.* | A field has an error. Look for the red text under the fields. |
| *This cannot be undone.* | Shown before a delete. Read the list of what will be deleted with it. |
| *Copy the signing secret now. It is not shown again.* | Secrets, tokens and share links are shown once. Store them before closing the box. |
| *Password changed. Other sessions were signed out.* | Expected after changing your password. |

---

Previous: [12. Administration](12-administration.md) · Back to the [contents](README.md)
