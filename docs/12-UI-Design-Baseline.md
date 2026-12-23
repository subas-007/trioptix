# 12 — UI Design Baseline (approved 2026-12-21)

Approved by the product owner from the frontend mockups (10 boards: sign-in, dashboard, applied controls, audit detail, assignments, my assignments on a phone, risk assessment, scenario editor, libraries, palette & menu). This page is the binding reference for `navData.ts` and the Tailwind theme (OQ-20).

## Navigation (sidebar, top to bottom)

Revised in the UI review of 2026-12-23 (product owner: the menu was cluttered and Administration fell below the fold).

| Group | Items | Visible to |
|---|---|---|
| Overview | Dashboard · My assignments | Dashboard: all but auditee · My assignments: users with assignments |
| Compliance | Audits · All assignments · Evidence | roles with `view_<model>` |
| Risk | Risk assessments · Risk scenarios · Vulnerabilities | roles with `view_<model>` |
| Controls & assets | Applied controls · Assets | roles with `view_<model>` |
| Library (folds away) | Libraries · Frameworks · Reference controls · Threats · Risk matrices | everyone but auditee |
| Administration (folds away) | Domains · Perimeters · Users · User groups · Role assignments · Roles | administrators |
| Footer | Help & docs · Collapse menu | everyone |

- Every link has an icon (Lucide); rows are 32 px.
- Library and Administration are closed until the user opens them, or while the current page is in them. Each group remembers being opened or closed (cookie `nav_open`).
- *Collapse menu* turns the sidebar into a 64 px icon rail; each link keeps its text as its name and shows it as a tooltip (cookie `nav_mini`). The phone drawer always shows the full menu.
- Settings is in the account menu (top right), for every role.
- Visibility rule is LG-23: the UI hides what the API would refuse; auditees see only My assignments.
- Not built: the search box (Ctrl K).

## Palette "Clear Blue"

Re-tuned to the logo on 2026-12-23: actions use the logo's blue, text its navy. Dark-scheme values are in `src/app.css`.

| Token | Hex | Use |
|---|---|---|
| primary | `#0B5BD3` | buttons, links, focus, selected nav icon |
| primary-hover | `#0848A8` | hover, selected nav text |
| primary-subtle | `#E8F0FC` | selected nav item, info chips |
| accent-teal | `#0D9488` | "Submitted" chip (`#0F766E` on `#F0FDFA`) |
| logo | `static/brand/logo.png` | the wordmark (sidebar, sign-in pages); dark scheme: `logo-dark.png`, navy lifted to light blue. Favicons are the wordmark's "X". |
| text | `#0C1A3A` | body text |
| text-muted | `#4B5B75` | secondary text (≥ 4.5:1 on white and page) |
| border-input | `#C9D2E0` | form controls |
| border | `#E1E7F0` | cards, tables, sidebar edge |
| page | `#F2F5FA` | app background |
| surface | `#FFFFFF` | cards (with a faint shadow), sidebar, top bar |

Statuses in lists and on detail pages are coloured labels by meaning (`src/lib/utils/status.ts`): green done or healthy, blue under way, amber waiting or weakened, red a problem, grey not started or retired.

Status and risk colours are unchanged (Low `#DCFCE7/#166534`, Medium `#FEF9C3/#854D0E`, High `#FFEDD5/#9A3412`, Critical `#FEE2E2/#991B1B`) and are always paired with a text label (NFR-A11Y-02).

Type: Space Grotesk for headings, Inter for everything else. Dark theme is still to be derived from these tokens in Phase 1 (task 1.7).
