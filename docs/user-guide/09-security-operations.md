# 9. Security operations

The **Security operations** group keeps the technical side of risk: **vulnerabilities** found by
scanners and tests, **patches** to deploy, **threat intelligence** indicators and **incidents**.
**API integrations** bring them in from the tools you already run, and open tickets in Jira or
ServiceNow.

*Who: analysts and domain managers; administrators set up integrations.*

- [Vulnerabilities](#vulnerabilities)
- [Patches](#patches)
- [Threat intelligence](#threat-intelligence)
- [Incidents](#incidents)
- [Open a ticket in Jira or ServiceNow](#open-a-ticket-in-jira-or-servicenow)
- [API integrations](#api-integrations)

---

## Vulnerabilities

*Security operations → Vulnerabilities.*

![Vulnerabilities](images/vulnerabilities-list.png)

The list shows **Reference**, **Name**, **Status**, **Severity**, **CVSS score**,
**References** (CVE numbers, advisories) and **Assets**. Sort by **CVSS score** to see the worst
first.

To add one, select **Add vulnerability** and fill in:

- **Name\*** (e.g. *OpenSSL heap overflow on the VPN*), **Reference**, **Description**,
  **Domain\***;
- **Status**, **Severity**, **CVSS score** (0.0 to 10.0), **Detected on**;
- **References** — select **Add a reference** for each CVE or link;
- **Assets** affected and **Applied controls** that fix or reduce it; **Labels**.

![Add vulnerability](images/vulnerabilities-add.png)

Open high and critical vulnerabilities feed the dashboard's **Vulnerability aging** chart, which
shows how long they have been open. A vulnerability can also be linked to risk scenarios,
findings, patches and security exceptions.

## Patches

*Security operations → Patches* tracks the patches you must deploy.

![Patches](images/patches-list.png)

**Add patch** asks for **Name\*** (e.g. *OpenSSL 3.4.1*), **Reference**, **Description**,
**Domain\***, **Vendor**, **Product**, **Patch ID** (e.g. *KB5048667*), **Status**, **Severity**,
**Released on**, **Due date**, **Deployed on**, the **Assets** it goes on, the
**Vulnerabilities** it fixes, and **Labels**.

Patches past their due date and not deployed count against **Patch compliance** on the
dashboard.

## Threat intelligence

*Security operations → Threat intelligence* keeps indicators of compromise and other
intelligence.

![Threat intelligence](images/threat-intel-list.png)

**Add threat indicator** asks for **Name\*** (e.g. *Botnet C2 address*), **Reference**,
**Description**, **Domain\***, **Indicator type** (IP address / range, domain, URL, file
hash, email address, CVE, threat actor, campaign), **Value** (e.g. `198.51.100.23`), **Confidence**, **Severity**, **Status**, **Source**,
**First seen**, **Last seen**, and links to **Threats**, **Assets** and **Vulnerabilities**.
With field help on, the **Value** field says what format each indicator type expects.

![A threat indicator](images/threat-intel-detail.png)

## Incidents

*Security operations → Incidents.*

![Incidents](images/incidents-list.png)

### Record an incident

1. Select **Add Incident**.
2. Fill in **Name\*** (e.g. *Phishing email reported by finance*), **Reference**,
   **Description**, **Domain\***, **Severity**, **Status** (*New*, *Ongoing*, *Resolved*,
   *Closed*, *Dismissed*), **Detection** (*Detected internally* or *Reported from outside*),
   **Impact on**, **Owners**, and the **Assets**, **Threats** and **Risk scenarios** involved.
3. Select **Save**. The timeline starts with a *Detection* entry.

### Keep the timeline

Open the incident. The **Timeline** lists what happened, newest first: **When**, **Type**,
**Entry** and **By**.

![An incident with its timeline](images/12-incident-timeline.png)

To add an entry:

1. Under **Add entry**, choose the **Type**: *Detection*, *Mitigation* or *Observation*.
2. Type the **Entry\*** — one line, e.g. *Blocked the sender domain on the mail gateway and
   reset the passwords of the five recipients.*
3. Optionally add details under **Observation**.
4. Select **Add entry**.

Changes of status and severity are added to the timeline by themselves (*Status changed*,
*Severity changed*), so the timeline is a full record of the incident for the post-incident
review.

---

## Open a ticket in Jira or ServiceNow

Applied controls, findings and incidents have a **Tickets** section. When an administrator has
connected a ticket system:

1. Choose the **Ticket system**.
2. Type a **Summary** (and a description; *left empty, this record's description is sent. A
   link back to it is always added*).
3. Select **Open ticket**. *Ticket KEY-123 opened.*

The ticket is listed with its key and status. Trioptix *reads its status every 15 minutes, or now
with Refresh*. Without a connection, the section says *No ticket system is connected.*

---

## API integrations

*Security operations → API integrations.* *Who: administrators.*

Each **connection** calls an API from the Trioptix server, maps its records onto a register,
and imports them when you choose.

![API integrations, with the add form open](images/12-integrations-add.png)

The page has one card per kind of source:

| Card | Imports into |
|---|---|
| **Patch management** | Patches |
| **Vulnerability management** | Vulnerabilities (scanner findings with CVSS scores) |
| **Asset management** | Assets (CMDB and inventory records) |
| **Risk management** | Risk scenarios (registers from other tools) |
| **Threat intelligence** | Threat intelligence (IPs, domains, hashes) |
| **Other sources** | Applied controls or perimeters |
| **Ticket systems** | Opens tickets in Jira or ServiceNow and follows their status |

### Create a connection

1. On the right card, select **Add connection**.
2. Fill in **Name\*** (e.g. *Scanner – production*), **Import into domain\*** (*imported
   records are created in this domain*) and the **Endpoint URL\*** — *the full URL of the list
   to read, query string included. Credentials go in Authentication, never in the URL.*
3. Select **Create and set up**. The connection's page opens.

### Set it up

On the connection's page:

1. **Connection** — **Enabled**, **Method** (GET or POST, with a **Request body** for POST),
   **Records path** (where the list sits in the answer, e.g. `data.items`), **Polling
   interval**, and **Verify the TLS certificate** (keep it on).
2. **Authentication** — **Type**: *None*, *Bearer token*, *API key header*, *Basic (user name
   and password)* or *OAuth 2.0 client credentials* (**Token URL**, **Client ID**, **Client secret**,
   **Scope**). Secrets are *stored encrypted and never shown again; only their last characters
   appear*. Add **Custom headers** if the API needs them.
3. Select **Test connection**. The **Live troubleshooter** sends one request, imports nothing,
   and shows the **HTTP status**, **Latency**, number of **Records**, plain-language notes
   (*OK*, *Note*, *Check*), and the **Request and response** with headers and the raw body
   (searchable).
4. **Field mapping** — on each line, pick the **API key (JSON)** from the sample record and the
   **Trioptix field** it fills, with an optional **Transform** and **Value when empty**.
   **Auto-map** proposes a mapping. Required fields that are not mapped are listed.
5. **Match existing records on** — a field such as the reference: *a record whose value already
   exists in the domain is updated instead of created again*.
6. Save, then select **Run import now**. *Import finished: 12 new, 3 updated.* The **Last
   import** shows what was read, created, updated and failed, record by record.

Each card lists its connections with a status: **Passing**, **Failing**, **Not tested** or
**Disabled**. Deleting a connection removes its stored secrets; *records it imported stay*.

---

Previous: [8. Risk management](08-risk.md) · Next: [10. Third parties](10-third-parties.md)
