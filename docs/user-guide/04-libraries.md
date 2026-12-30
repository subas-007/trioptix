# 4. Libraries and frameworks

A **library** is a package of reference content: a **framework** (the requirements of a
standard or regulation, such as NIST CSF 2.0 or GDPR), and sometimes **reference controls**,
**threats** and a **risk matrix**. Nothing can be audited until its framework is loaded, so
an administrator usually does this first.

*Who: administrators load, unload, upload and build libraries. Everyone can browse what is
loaded.*

- [The Libraries page](#the-libraries-page)
- [Load a library](#load-a-library)
- [Unload a library](#unload-a-library)
- [Bring in a licensed framework you own (ISO 27001, SOC 2, PCI DSS…)](#bring-in-a-licensed-framework-you-own)
- [Upload a library file](#upload-a-library-file)
- [Build your own library](#build-your-own-library)
- [Browse frameworks](#browse-frameworks)
- [Reference controls](#reference-controls)
- [Threats](#threats)
- [Risk matrices](#risk-matrices)
- [Mapping sets](#mapping-sets)

---

## The Libraries page

*Library → Libraries.* The page has four parts, from top to bottom:

![The Libraries page](images/05-libraries.png)

1. **Upload library** — add a library from a file.
2. **Templates for licensed frameworks** — spreadsheets for copyrighted standards.
3. **Library builder** — write your own framework or catalogue on screen.
4. **Stored libraries** — every library Trioptix knows, with **Loaded** *Yes* or *No*.

Trioptix comes with these free libraries already stored (marked **Built-in**): CMMC 2.0, DORA,
GDPR, HIPAA Security Rule, NIS2, NIST CSF 2.0, NIST SP 800-37 Rev. 2, NIST SP 800-53 Rev. 5,
NIST SP 800-61 Rev. 3 and others, plus a small *Demo Security Baseline* used by the demo data.
The **Objects** column says what each one contains (*Requirements 106 · Controls 0 · Threats 0 ·
Matrices 0*).

---

## Load a library

A stored library is only a file until it is **loaded**. Loading creates its framework, controls,
threats and matrix, ready to use in audits and risk assessments.

1. Go to *Library → Libraries* and scroll to **Stored libraries**.
2. Find the library, for example **NIST Cybersecurity Framework (CSF) 2.0**.
3. Select **Load** at the end of its row.
4. A message confirms *NIST Cybersecurity Framework (CSF) 2.0 loaded.* and **Loaded** turns to
   **Yes**.

![NIST CSF 2.0 loaded](images/05-library-load-confirm.png)

The framework now appears under *Library → Frameworks* and in the **Framework** list when you
add an audit.

## Unload a library

1. In **Stored libraries**, select **Unload** on a loaded library.
2. Confirm. **This removes the library and every object it created.**

Trioptix refuses to unload a library while something still uses it — an audit on its framework,
a risk assessment on its matrix, or another library built on it — and names what uses it.
Delete or move those first.

---

## Bring in a licensed framework you own

ISO/IEC 27001, ISO/IEC 27701, SOC 2, CIS Controls, CSA CCM, PCI DSS, COBIT, HITRUST and NERC CIP
are copyrighted, so Trioptix does not ship their text. If your organisation holds a licence,
you can bring in your own copy:

1. Under **Templates for licensed frameworks**, find the standard, for example
   **ISO/IEC 27001 · 2022 (with Amendment 1:2024)** — *Clauses 4 to 10 and the 93 Annex A
   controls (A.5 to A.8)*, 123 requirements.
2. Select **Download template**. You get an Excel workbook with the framework's numbering
   already filled in.
3. Open it, and type the names and text of each clause and control from the copy you are
   licensed to use. Keep the numbering and the columns as they are.
4. Save the workbook and [upload it](#upload-a-library-file).

**Blank framework** is a template for any other framework: replace its example rows with yours.
For standards with several editions (ISO/IEC 27701, HITRUST), the template has the structure
only: add the clauses of your edition as rows.

## Upload a library file

1. Under **Upload library**, select **Choose File** next to **Library file**.
2. Pick a YAML or JSON library file, or an Excel workbook made from a template — up to 10 MB.
3. Select **Upload library**.
4. Trioptix checks the file. If it is valid, it is listed under **Stored libraries**
   (*… stored.*); if not, the problems are listed so you can fix the file.
5. Select **Load** on its row to use it.

### Update a loaded library to a new version

1. Upload the new version of the library (same library, higher version number), or publish a
   new version from the [library builder](#build-your-own-library).
2. In **Stored libraries**, its row now shows **Update** instead of *Load*. Select it.
3. Trioptix asks **Update *name* from version 1 to 2?** and shows what changes: requirements
   **Added**, **Changed** and **Removed**, the controls, threats and matrices also changed, and,
   for each audit on this framework, how many requirements are **New**, **Archived** and
   **Kept**.
4. Confirm. **Every audit result is kept.** New requirements start as *not assessed*; removed
   ones are archived with their results.

---

## Build your own library

For internal policies, a customer's security schedule, or any framework that has no file:

1. Under **Library builder**, type a **Name** (and optionally the **Provider**, for example
   your company) and select **New library** — or select **Edit a copy** on any stored library to
   start from it.
2. The draft opens. Fill in **About this library** (library name, copyright, framework name and
   reference).
3. Under **Requirements**, select **Add section** to start the tree. On each line you can add a
   requirement under it or after it, move it up or down, indent or outdent it, and tick
   **Assessable** for the lines auditors will answer (sections usually are not).
4. Optionally add **Reference controls**, **Threats**, **Implementation groups** (tiers such as
   *Basic* or *Advanced*) and a **Risk matrix** (choose a **Matrix size**, then rename the
   probability, impact and risk levels).
5. Save as you go. The draft shows **Ready to publish** or **N problems** with the list of what
   to fix.
6. Select **Publish**. It becomes a stored library (*Published as version 1. Load it from the
   libraries page to use it.*). Load it as above.

**Export YAML** downloads the draft as a library file, to keep or share.

---

## Browse frameworks

*Library → Frameworks* lists the loaded frameworks with their number of requirements.

![Frameworks](images/frameworks-list.png)

Open one to read its requirements, grouped by section.

![A framework and its requirements](images/frameworks-detail.png)

## Reference controls

*Library → Reference controls* is the catalogue of standard controls (from libraries, or added
by your analysts). An [applied control](07-controls-and-assets.md#applied-controls) can point to
one, so many of your controls share a common definition.

![Reference controls](images/reference-controls-list.png)

Controls from a library are read-only. To add your own, select **Add reference control** and
fill in **Name**, **Reference**, **Description**, **Domain**, **Category**, **CSF function** and
**Typical evidence**.

## Threats

*Library → Threats* lists the threats you link to risk scenarios and incidents
(*T-CRED – Credential theft*, for example). Add your own with **Add threat**.

![Threats](images/threats-list.png)

## Risk matrices

*Library → Risk matrices*. A risk matrix sets the probability and impact scales of a risk
assessment and the risk level of each combination. Open one to see the grid and the levels.

![A 5×5 risk matrix](images/risk-matrices-detail.png)

Matrices come from libraries. To have your own, build a library with a risk matrix in it.

## Mapping sets

*Library → Mapping sets*. A mapping set says which requirements of one framework match which
requirements of another. They come from libraries that contain mappings. Trioptix uses them to
[infer results](05-compliance.md#516-infer-results-from-another-audit) from one audit into another.

![Mapping sets](images/mapping-sets-list.png)

---

Previous: [3. Lists and records](03-lists-and-records.md) · Next: [5. Compliance audits](05-compliance.md)
