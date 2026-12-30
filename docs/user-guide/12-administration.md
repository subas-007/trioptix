# 12. Administration

This chapter is for **administrators** and, where it says so, **domain managers**. People without
these roles don't see most of these pages in the menu.

- [12.1 Where to find the administration pages](#121-where-to-find-the-administration-pages)
- [12.2 Domains](#domains)
- [12.3 Perimeters](#perimeters)
- [12.4 Users](#users)
- [12.5 User groups](#user-groups)
- [12.6 Teams](#teams)
- [12.7 Invitations](#invitations)
- [12.8 Roles and role assignments](#roles-and-role-assignments)
- [12.9 Form customizer](#form-customizer)
- [12.10 General settings](#general)
- [12.11 Feature flags](#feature-flags)
- [12.12 Labels](#labels)
- [12.13 Sign-in and single sign-on](#sign-in-and-single-sign-on)
- [12.14 AI assistant settings](#ai-assistant)
- [12.15 Webhooks](#webhooks)
- [12.16 Audit log](#audit-log)
- [12.17 A checklist for a new installation](#1217-a-checklist-for-a-new-installation)

---

## 12.1 Where to find the administration pages

There are two ways in:

- **The Administration group** at the bottom of the menu. Click *Administration* to open it. It
  holds *Domains, Perimeters, Users, User groups, Teams, Invitations, Role assignments, Roles* and
  *Form customizer*.
- **Settings**, from the account menu (your name, top right) → *Settings*. Everyone sees the
  personal cards: *Preferences, Change password, two-step sign-in, Access tokens*. Administrators
  also see *Sign-in, General, Feature flags, Labels, Invitations, AI assistant, Webhooks* and
  *Audit log*.

How domains, groups, roles and users fit together:

```
Domain  "Head Office"
 ├─ Perimeters, audits, risks, controls, evidence … (the records)
 └─ Groups made for it:  Head Office - Administrator
                         Head Office - Domain manager
                         Head Office - Analyst
                         Head Office - Approver
                         Head Office - Auditee
                         Head Office - Reader
User  ──member of──▶  Group  ──role assignment──▶  Role on Domain(s)
```

You rarely need to touch roles directly. Put a person in the right **group** and they get the
right role in the right domain.

---

<a id="domains"></a>
## 12.2 Domains

A **domain** is a box for records: a business unit, a subsidiary, a country, a client. Every
record belongs to exactly one domain, and people see only the domains they have a role in.
*Global* is the top domain. It always exists and can't be deleted.

![Domains list with the Add domain form open](images/domains-add.png)

### Add a domain

1. Go to *Administration → Domains*.
2. Click **Add domain**.
3. Fill in the form:

   | Field | What to enter |
   |---|---|
   | **Name** (required) | Up to 200 characters, for example *Head Office*. |
   | Description | Free text. |
   | Parent | Leave empty to sit under *Global*. Choose another domain to nest this one inside it. |
   | Type | Leave empty for an ordinary domain. Choose **Enclave** for a sealed area inside a domain. Only people given a role on the enclave itself see its records, and only an administrator can give that role. |

4. Click **Save**.

Trioptix creates the role groups for the new domain at once (*Head Office - Analyst* and the
others). Find them under [User groups](#user-groups).

![A domain's page](images/domains-detail.png)

### Delete a domain

Deleting a domain deletes **everything in it**. The dialog lists what goes with it, and you must
type the domain's name before **Delete** works. Export what you need first (see
[Lists and records](03-lists-and-records.md)).

---

<a id="perimeters"></a>
## 12.3 Perimeters

A **perimeter** is the scope of an audit or a risk assessment inside a domain, for example
*Office network* or *Production cluster*. Domain managers can manage the perimeters of their
domains.

![Perimeters list](images/perimeters-list.png)

1. Go to *Administration → Perimeters* and click **Add perimeter**.
2. Fill in:

   | Field | What to enter |
   |---|---|
   | **Name** (required) | Unique inside its domain (upper and lower case count as the same). |
   | Reference | Your own short code, for example *PER-01*. |
   | Description | What is in scope and what is not. |
   | **Domain** (required) | The domain it belongs to. |
   | Status | *Undefined, In design, In development, In production, End of life* or *Dropped*. |
   | Labels | Labels to filter by (see [Labels](#labels)). |

3. Click **Save**.

![Add perimeter form](images/perimeters-add.png)

The perimeter's page lists the audits and risk assessments that use it.

![A perimeter's page](images/perimeters-detail.png)

---

<a id="users"></a>
## 12.4 Users

*Administration → Users* lists everyone who has an account. The filter next to the search box
shows *Active* accounts by default. Switch it to see deactivated ones.

![Users list](images/12-users.png)

### Add a user directly

Use this when you want to set the first password yourself. To let people choose their own
password, send an [invitation](#invitations) instead.

1. Click **Add user**.
2. Fill in **Email** (required), *First name*, *Last name* and **Password**.
   - The password must be at least 12 characters and not common or all digits.
   - If you leave it empty, the form says *An initial password is required.*
3. Click **Save**.

![Saving without a password](images/12-user-created.png)

The new account has **no rights yet**. Add the person to a group, either on the group's page or
by editing the user.

![Add user form](images/12-user-add.png)

### A user's page

![A user's page](images/users-detail.png)

| Button | What it does |
|---|---|
| **Deactivate** | Signs the person out everywhere (their tokens are revoked) and blocks sign-in. You can't deactivate your own account. Their records and history stay. The button becomes **Activate**, which reverses it. Use this when someone leaves. |
| **Reset two-step sign-in** | Removes their authenticator app, security keys and recovery codes. Use it when someone lost their phone. If two-step sign-in is required, they set it up again at their next sign-in. |
| **Edit** | Change name, email and groups. |
| **Delete** | Removes the account for good. Prefer **Deactivate**: the audit log and record history keep pointing at the person. |

---

<a id="user-groups"></a>
## 12.5 User groups

A group gives its members a role in a domain. Trioptix makes one group per role for each domain,
named *Domain - Role*, plus a global **Administrators** group. These built-in groups show
*Built-in: Yes*.

![User groups list](images/user-groups-list.png)

### Add or remove a member

1. Open the group, for example *Demo – Corp IT - Analyst*.
2. Under **Members**, type a name or email into **Add member** and pick the person.
3. Click **Add member**.
4. To take someone out, click **Remove** on their row.

![A group with its members](images/12-user-group.png)

The change works at the person's next page load. Signing out isn't needed.

You can also make your own group (**Add user group**: a *Name* and a *Domain*). Then give it a
role with a [role assignment](#roles-and-role-assignments).

---

<a id="teams"></a>
## 12.6 Teams

A **team** is a set of people who work together, such as *Service desk* or *Platform
engineering*. Teams give **no rights**. Use them to share work: give an
[assignment](05-compliance.md) to a team, or make a team the owner of an
[applied control](07-controls-and-assets.md).

![Teams list with the Add Team form open](images/teams-add.png)

1. Go to *Administration → Teams* and click **Add Team**.
2. Fill in **Name**, *Description*, **Domain** and *Members*. You can pick several members.
3. Click **Save**.

The list can be filtered by *Domain* and *Members*.

![A team's page](images/teams-detail.png)

If your identity provider sends groups through SCIM, they become teams in the domain chosen under
[Sign-in](#sign-in-and-single-sign-on).

---

<a id="invitations"></a>
## 12.7 Invitations

An invitation lets a person create their own account and choose their own password. They join
the group you pick.

1. Go to *Administration → Invitations*, or *Settings → Invitations*.
2. Under **Invite someone**, fill in **Email** and **Group**.
3. Click **Invite someone**.

![Invite someone](images/12-invite-form.png)

Trioptix emails the link. It also shows the link **once**, in the *Invitation link* box at the
top. Click **Copy** if the email may not arrive, and send the link yourself.

![The invitation link, shown once](images/12-invite-sent.png)

The link works for **7 days**. The person opens it, sees *Join Trioptix*, fills in their name and
a password, and clicks **Create account** (see
[Accept an invitation](01-getting-started.md)).

The **Invitations** table shows each invitation's *Email, Group, State* and *Expires*:

| Action | When to use it |
|---|---|
| **New link** | The person lost the email, or the link expired. Makes a fresh link, shows it once and emails it. The old link stops working. |
| **Revoke** | You invited the wrong address, or the person shouldn't join any more. |

---

<a id="roles-and-role-assignments"></a>
## 12.8 Roles and role assignments

### Roles

*Administration → Roles* lists the roles. The six built-in ones are described in the
[roles table](README.md#who-does-what). A role is a set of **permissions** such as *view, add, change*
or *delete* on each kind of record.

![The Analyst role](images/12-role-analyst.png)

> **Known issue in this version.** A role's page shows *Permissions —* even when the role has
> permissions (the built-in Analyst role has 174). The permissions are there and apply. Only the
> page doesn't show them. Until this is fixed, don't edit a custom role's permissions from its
> page.

Built-in roles can't be changed or deleted. To create a different mix of rights, click **Add role**. Give
it a *Name*, a *Description* and its *Permissions*, then assign it.

### Role assignments

A **role assignment** says: *this role, for this user or group, on these domains*.

![Role assignments](images/12-role-assignments.png)

| Column | Meaning |
|---|---|
| Role | The role given. |
| User / Group | Who gets it. Usually a group. |
| Domains | Where it applies. |
| Includes sub-domains | *Yes*: it also applies in every domain nested below. |

To add one, click **Add role assignment**. Choose the *Role*, a *User* **or** a *Group*, the
*Domains*, and tick *Includes sub-domains* if needed. Then click **Save**.

> **Tip.** Prefer a group over a single user. When the person changes job, you move them between
> groups and don't have to hunt down assignments.

---

<a id="form-customizer"></a>
## 12.9 Form customizer

Change the **Add** and **Edit** forms of a kind of record without any code. You can make a field
required, reorder fields, rename them, add your own fields, or hide what you don't use.

![Form customizer for Assets](images/12-form-customizer.png)

1. Go to *Administration → Form customizer*.
2. Choose the **Form**, for example *Assets*. Each field is shown with its type (*Text, Long text,
   Single choice, Link to a record …*) and, for the standard fields, *Built-in*.
3. Change what you need:

   | Control | Effect |
   |---|---|
   | **Required** switch | People can't save the form without this field. Name and Domain are always required. |
   | ↑ / ↓ (or drag the ⋮⋮ handle) | Move the field up or down the form. |
   | ✎ **Edit** | Change the label and help text. For your own fields, also the choices and the validation (*Pattern*, minimum and maximum). |
   | 🗄 **Archive** (your own fields) / **Hide** (built-in fields) | Take the field off the form. The values already saved stay. |
   | **Add field** | Add your own field. Choose its *Field ID* and type. **The type can't be changed once saved.** |

4. Click **Save changes**. Changes apply to every user straight away. **Discard changes** undoes
   what you haven't saved.

Archived and hidden fields are listed under *Archived and hidden fields*. Click **Restore** to put
one back. Fields are never deleted, so records keep their values.

**Export JSON** downloads the form's definition, so you can keep a copy or set up another
installation the same way.

---

<a id="general"></a>
## 12.10 General settings

*Settings → General*:

![General settings](images/12-general.png)

| Setting | Effect |
|---|---|
| **Currency** | The symbol shown with money amounts, for example in [FAIR analyses](08-risk.md) and the executive overview. |
| **Security objective scale** | How the security objectives of assets are shown (for example *1 to 4*). Stored values don't change. Only the display does. |

Click **Save**.

---

<a id="feature-flags"></a>
## 12.11 Feature flags

*Settings → Feature flags* switches whole modules on or off for everyone. A module that is off
disappears from the menu. Its data is kept, and it comes back when you switch it on again.

![Feature flags](images/12-feature-flags.png)

The modules are *Compliance, Risk, Assets, Vulnerabilities, Evidence, Patches, Threat
intelligence, Third parties* and *Incidents*. Untick what your organization doesn't use, then
click **Save**. (In this version three of them still show their internal names: *patches,
threat_intel, third_party*.)

---

<a id="labels"></a>
## 12.12 Labels

Labels are short tags, up to 36 characters, that you attach to records to filter them across
domains, for example *pci*, *crown-jewel* or *2027-programme*. Manage them in *Settings → Labels*.

![Labels](images/12-labels.png)

Click **Add label**, type the label and click **Save**. Then pick it in the *Labels* field of
perimeters, assets, controls and other records, and filter lists by it.

---

<a id="sign-in-and-single-sign-on"></a>
## 12.13 Sign-in and single sign-on

*Settings → Sign-in* (administrators only) controls how people sign in.

![Sign-in settings](images/12-sign-in.png)

### Policy

- **Require two-step sign-in for everyone.** People without a second step must set one up at
  their next sign-in. People who sign in with single sign-on are left to your identity provider.
- **Password sign-in**: *Everyone*, or *Administrators only*. With single sign-on on, choose
  *Administrators only*. Everyone else must then use your identity provider, and an
  administrator can still get in if the identity provider is down.

### OpenID Connect (Microsoft Entra ID, Google, Keycloak …)

1. Copy the **Redirect URI** with **Copy** and register it in your identity provider.
2. Fill in **Issuer URL**, **Client ID** and **Client secret** from your identity provider.
3. Set the **Button label**, for example *Contoso SSO*. The sign-in page then shows
   *Continue with Contoso SSO*.
4. Keep the **Scopes** as *openid email profile* unless your identity provider needs more.
5. Tick **On**.

### SAML 2.0

1. Give your identity provider the **Entity ID**, the **Reply URL (Assertion Consumer Service)**
   or the **Metadata URL**. Each has a **Copy** button.
2. Fill in the **Identity provider entity ID**, the **Identity provider sign-in URL** and the
   **Identity provider signing certificate** (PEM, starting with *BEGIN CERTIFICATE*).
3. **Email attribute**: leave it empty to use the NameID, or enter the attribute that carries the
   email.
4. Set the **Button label** and tick **On**. Assertions must be signed.

### Accounts from single sign-on and SCIM

- **Create an account at first single sign-on.** If this is off, only people who already have an
  account can sign in with single sign-on.
- **Group for new accounts**: new accounts from single sign-on or SCIM join this group. Choose a
  low-rights group such as a *Reader* group.
- **Domain for SCIM groups**: groups that SCIM sends become [teams](#teams) in this domain.

Click **Save** after any of the above.

### SCIM provisioning

With SCIM, your identity provider creates, updates and deactivates accounts for you. To set it
up:

1. Copy the **SCIM base URL** into your identity provider.
2. Type a **Name** for the token, for example *Entra provisioning*, and click **New token**.
3. Copy the token now. **It is shown only once.** Paste it into your identity provider.
4. To stop provisioning, revoke the token in the list.

> **Before you switch to *Administrators only*:** test single sign-on from a private browser
> window while you are still signed in, so you can't lock yourself out.

---

<a id="ai-assistant"></a>
## 12.14 AI assistant settings

*Settings → AI assistant* turns on the [assistant](11-dashboard-metrics.md#114-the-ai-assistant).
The assistant only reads. It sends each question, and the records it reads to answer it, to
Anthropic, the model provider. Check that your organization allows this before you turn it on.

![AI assistant settings](images/12-assistant.png)

1. Create an API key in the Claude Console and paste it into **Anthropic API key**. The key is
   stored encrypted and never shown again.
2. Choose the **Model** and the **Effort**. Higher effort is slower and costs more, and answers
   harder questions better.
3. Tick **Assistant on** and click **Save**.

Everyone then sees the assistant. It answers only from the records each person may see.

---

<a id="webhooks"></a>
## 12.15 Webhooks

A webhook sends events to another system, such as a ticketing tool, a chat bot or a SIEM, the
moment they happen.

![Add webhook](images/12-webhook-form.png)

1. Go to *Settings → Webhooks*.
2. Fill in **Name** and **Endpoint URL** (`http://` or `https://`). Addresses inside your own
   network are refused unless the server is configured to allow them.
3. Tick the **Events** to send. You need at least one. The events are:
   - Assignments: assignment started, submitted, changes requested, closed.
   - Evidence: evidence expired, evidence received through a request link.
   - Controls: applied controls overdue (sent daily).
   - Audits: audit ready for review, audit review decided, shared audit opened by an external
     auditor.
   - Risk assessments: ready for review, review decided.
   - Risk acceptances: submitted, accepted, rejected.
   - Questionnaires: questionnaire answered through a link.
4. Leave **Check the TLS certificate** ticked unless the receiver uses a self-signed certificate
   in a test lab.
5. Click **Add webhook**.
6. **Copy the signing secret now. It is not shown again.**

Each event is a JSON `POST`. The receiver checks the header
`X-Trioptix-Signature: sha256=<HMAC of the body>` with the signing secret, to be sure the message
came from Trioptix.

Open a webhook to see its **Deliveries**: *Event, Sent, Status (Delivered, Retrying, Failed),
Attempts* and *Response*. **Send test** sends a sample event and reports
*Test delivered: HTTP 200* or the error. **Disable** pauses it. **Delete** removes it and its
delivery log.

---

<a id="audit-log"></a>
## 12.16 Audit log

*Settings → Audit log* records **who changed what, and when**, for every record in Trioptix. The
*System* entries are changes made by Trioptix itself, such as a vendor submitting a questionnaire
through a link.

![Audit log](images/12-audit-log.png)

| Column | Meaning |
|---|---|
| When | Date and time of the change. |
| Who | The person, with their email, or *System*. |
| Action | *Created, Updated* or *Deleted*. |
| Object | The kind of record and its name. |
| Changes | The fields that changed. |

Use the **User** and **Object** filters at the top to answer questions like *what did this person
change last week?* or *who changed this risk acceptance?* The log can't be edited or deleted from
the application.

---

## 12.17 A checklist for a new installation

1. [Create the administrator](01-getting-started.md) and your first domain.
2. Set up [two-step sign-in](01-getting-started.md) for your own account.
3. *Settings → General*: set the currency and scale.
4. *Settings → Feature flags*: switch off modules you won't use.
5. Add [domains](#domains) and [perimeters](#perimeters) for your organization.
6. [Load the frameworks](04-libraries.md) you audit against.
7. *Settings → Sign-in*: set up single sign-on, or require two-step sign-in.
8. [Invite](#invitations) people into the right groups.
9. Optional: [webhooks](#webhooks), the [assistant](#ai-assistant), [labels](#labels), and
   [form changes](#form-customizer).
10. Check the [audit log](#audit-log) now and then.

---

Previous: [11. Dashboard, metrics and the assistant](11-dashboard-metrics.md) · Next: [13. Glossary and troubleshooting](13-glossary-and-troubleshooting.md)
