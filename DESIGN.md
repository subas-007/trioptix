---
name: Trioptix
description: Self-hosted, API-first governance, risk and compliance platform.
colors:
  logo-blue: "#0b5bd3"
  logo-blue-deep: "#0848a8"
  blue-wash: "#e8f0fc"
  on-primary: "#ffffff"
  submitted-teal: "#0d9488"
  logo-navy: "#0c1a3a"
  slate-muted: "#4b5b75"
  input-edge: "#c9d2e0"
  hairline: "#e1e7f0"
  page-mist: "#f2f5fa"
  surface-white: "#ffffff"
  danger-red: "#b91c1c"
  danger-red-deep: "#991b1b"
  success-bg: "#d1fae5"
  success-fg: "#065f46"
  warning-bg: "#fef3c7"
  warning-fg: "#92400e"
  failing-bg: "#ffe4e6"
  failing-fg: "#9f1239"
  info-bg: "#e0f2fe"
  info-fg: "#075985"
  risk-low-bg: "#dcfce7"
  risk-low-fg: "#166534"
  risk-medium-bg: "#fef9c3"
  risk-medium-fg: "#854d0e"
  risk-high-bg: "#ffedd5"
  risk-high-fg: "#9a3412"
  risk-critical-bg: "#fee2e2"
  risk-critical-fg: "#991b1b"
typography:
  display:
    fontFamily: "Space Grotesk, Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.333
  headline:
    fontFamily: "Space Grotesk, Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.4
  page-title:
    fontFamily: "Space Grotesk, Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.556
  title:
    fontFamily: "Space Grotesk, Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.5
  subtitle:
    fontFamily: "Space Grotesk, Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.429
  body:
    fontFamily: "Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.429
  label:
    fontFamily: "Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.429
  caption:
    fontFamily: "Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.333
  group-label:
    fontFamily: "Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "0.05em"
  metric:
    fontFamily: "Inter Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.333
    fontFeature: "tnum"
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  full: "9999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "6": "24px"
components:
  button-primary:
    backgroundColor: "{colors.logo-blue}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.logo-blue-deep}"
  button-secondary:
    backgroundColor: "{colors.surface-white}"
    textColor: "{colors.logo-navy}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "36px"
  button-secondary-hover:
    backgroundColor: "{colors.page-mist}"
  button-danger:
    backgroundColor: "{colors.danger-red}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "36px"
  button-danger-hover:
    backgroundColor: "{colors.danger-red-deep}"
  button-ghost:
    textColor: "{colors.slate-muted}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 8px"
    height: "36px"
  button-ghost-hover:
    backgroundColor: "{colors.page-mist}"
    textColor: "{colors.logo-navy}"
  input:
    backgroundColor: "{colors.surface-white}"
    textColor: "{colors.logo-navy}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  card:
    backgroundColor: "{colors.surface-white}"
    rounded: "{rounded.lg}"
    padding: "16px"
  nav-link:
    textColor: "{colors.slate-muted}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "32px"
  nav-link-current:
    backgroundColor: "{colors.blue-wash}"
    textColor: "{colors.logo-blue-deep}"
  status-badge:
    typography: "{typography.caption}"
    rounded: "{rounded.full}"
    padding: "0 10px"
    height: "24px"
  risk-chip:
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "0 8px"
    height: "28px"
  table-header:
    backgroundColor: "{colors.page-mist}"
    textColor: "{colors.slate-muted}"
    typography: "{typography.label}"
    padding: "0 16px"
    height: "40px"
---

# Design System: Trioptix

## Overview

**Creative North Star: "The Clear Instrument"**

Trioptix is a precise tool that people rely on to know where they stand. It stays quiet until
something needs attention: white surfaces resting on a pale page, navy text, and one blue (the
logo's) for everything a person can act on. Colour beyond that blue is information, never
decoration: a status pill says where a record is, a risk chip says how bad it is, and nothing else
competes with them.

It is calm, trustworthy, efficient and friendly at once. Calm and trustworthy because an auditor or
a board should be able to read any screen without doubting it; efficient because an analyst works
through hundreds of records a day, so rows are compact, controls are small and numbers line up;
friendly because an auditee who opens it twice a year must still know what to do next without help.

It rejects flashy marketing (gradients, hero images, glossy effects), the grey, cramped, form-heavy
screens of old enterprise GRC tools, and the brightness and jokes of a playful consumer app.

**Key Characteristics:**
- One action colour, the logo's blue; navy for text; everything else is neutral or carries meaning.
- Flat, light surfaces: hairline borders and a barely-there shadow, lifted only for what floats.
- Compact and dense: 36 px controls, 32 px menu rows, 14 px body text.
- Two typefaces with two jobs: Space Grotesk for headings, Inter for everything else.
- Every colour is a token, and the dark scheme re-points the same tokens.

## Colors

A cool, near-monochrome palette of navy and blue on white, where the only saturated colours are the
status and risk pairs, and they always come with their text.

### Primary
- **Logo Blue** (#0b5bd3; dark scheme #3b82f6): buttons, links, focus rings, the selected menu
  icon. The one colour that means "you can act here".
- **Logo Blue Deep** (#0848a8; dark #60a5fa): the hover of anything in Logo Blue, and the text of
  the selected menu item.
- **Blue Wash** (#e8f0fc; dark #172554): the background of the selected menu item and of a
  highlighted menu row.

### Secondary
- **Submitted Teal** (#0d9488): one state only, "Submitted" on an assignment (drawn as #0f766e on
  #f0fdfa).

### Neutral
- **Logo Navy** (#0c1a3a; dark #e5e7eb): body text, headings, values.
- **Slate Muted** (#4b5b75; dark #9ca3af): secondary text, hints, table headers, menu links at
  rest; at least 4.5:1 on white and on the page.
- **Surface White** (#ffffff; dark #111827): cards, tables, the top bar, the sidebar, inputs.
- **Page Mist** (#f2f5fa; dark #0b1220): the page behind the surfaces, table headers, the hover
  of secondary and ghost buttons.
- **Hairline** (#e1e7f0; dark #1f2937): borders of cards, tables and the sidebar edge.
- **Input Edge** (#c9d2e0; dark #334155): borders of form controls and secondary buttons.
- **Danger Red** (#b91c1c, hover #991b1b): destructive buttons; as text (dark #fca5a5), field
  errors and destructive links.

### Status and severity pairs
Each is a background and a text colour used together, never apart:
- **Status** (the state of a record): success #d1fae5 / #065f46, warning #fef3c7 / #92400e,
  failing #ffe4e6 / #9f1239, info #e0f2fe / #075985. The dark scheme has its own pairs.
- **Severity** (risk levels and severities only, low to critical): low #dcfce7 / #166534, medium
  #fef9c3 / #854d0e, high #ffedd5 / #9a3412, critical #fee2e2 / #991b1b, the same in both schemes.
- **Charts** read their own properties (`--chart-*` in `frontend/src/app.css`), validated for
  colour-blind separation in each scheme. Series that give context and are not acted on (other
  rated risks, vendor tiers) are grey (`--chart-context`, with `--chart-faint` for "not rated"),
  never Logo Blue. Severities in a chart are one red ramp, ordered by lightness: the chips' four
  hues fail colour-blind checks as a stack (orange beside amber), so the legend and the table name
  each step instead.

### Named Rules
**The One Blue Rule.** Logo Blue marks what can be acted on and nothing else. A heading, an
illustration or a decoration in Logo Blue is wrong.

**The Status Is Not Risk Rule.** The state of a record (status pairs, a rounded pill with a dot) and
how severe a risk is (severity pairs, a square chip) never share a colour or a shape.

**The Token Only Rule.** Every colour in a component is a theme token; the dark scheme only
re-points the tokens, so no component needs its own dark variant.

## Typography

**Heading font:** Space Grotesk (500, 600), falling back to Inter. Slightly technical and geometric:
it gives titles an instrument's precision without feeling cold.
**Body font:** Inter Variable, falling back to the system sans-serif. Neutral and highly legible at
small sizes, which a dense product needs.

### Hierarchy
- **Display** (600, 24 px, line height 32 px): the rare large title, such as the error page's; also the large figures of audit metrics.
- **Headline** (600, 20 px, 28 px): a section heading on a page, the most common heading.
- **Page title** (600, 18 px, 28 px): the page's own title, in the top bar, truncated on one line.
- **Title** (600, 16 px, 24 px): the heading of a card or a panel.
- **Subtitle** (600, 14 px, 20 px): a heading inside a card, a form section or a dialog.
- **Body** (400, 14 px, 20 px): all running text, table cells, inputs. 14 px is the base size of
  the product, not 16 px.
- **Label** (500, 14 px, 20 px): form labels, buttons, menu links, table headers.
- **Caption** (400, 12 px, 16 px): helper lines, dates under a value, status pills.
- **Group label** (600, 11 px, tracking 0.05em, upper case, Slate Muted): the group names in the
  sidebar only.
- **Metric** (600, 24 px, tabular figures): the value on a stat tile; every column of numbers uses
  tabular figures so digits line up.

## Layout

- **Spacing** stands on a 4 px base laid out on an 8 px grid: gaps and paddings in steps of 8 px
  (8, 16, 24); 4 px and 12 px only inside a control or between a label and its field.
- **Shell:** a sidebar 240 px wide (a 64 px icon rail when collapsed) beside the content. Below
  1024 px the sidebar moves into a drawer 288 px wide (at most 85% of the screen). The top bar is
  at least 56 px tall.
- **Content:** padding 16 px, 24 px from 1024 px. Lists and tables use the full width. A page with a single
  column of content caps its width: 896 px most often (my assignments, notifications,
  questionnaires), 1152 px for the integration and library catalogues, 448 px for the sign-in
  and error pages.
- **Rhythm:** 16 px between cards and between form fields' blocks, 24 px between page sections,
  8 px between related controls.
- **Breakpoints:** Tailwind's defaults (640, 768, 1024, 1280 px); most layouts change at 640 px
  and the shell at 1024 px.
- **Density:** rows and controls are compact (36 px controls, 40 px table header, 32 px menu
  rows), because most users work through many records.

## Elevation & Depth

Nearly flat. Surfaces are separated by a hairline border and a tonal step (white on Page Mist), not
by shadow. A card carries a shadow so faint it reads as a border; only things that float over the
page (menus, popovers, the product tour, the drawer) are visibly lifted.

**Shadow Vocabulary:**
- **Card** (`0 1px 2px rgb(12 26 58 / 0.06), 0 1px 1px rgb(12 26 58 / 0.04)`; dark
  `0 1px 2px rgb(0 0 0 / 0.4)`): cards and tables at rest.
- **Raised** (`0 8px 24px rgb(12 26 58 / 0.14), 0 2px 4px rgb(12 26 58 / 0.06)`; dark adds a
  1 px light ring): menus, popovers, the tour.
- **Scrim** (`rgb(15 23 42 / 0.5)`; dark `rgb(0 0 0 / 0.6)`): the dimming behind a dialog or the
  drawer.

**The Only What Floats Rule.** A surface that stays in the page never gets the raised shadow; if it
does not float over something, it is flat.

## Shapes

- Gently rounded, never soft: 6 px for controls (buttons, inputs, menu rows), 8 px for cards,
  tables and popovers, 4 px for risk chips and small marks.
- Fully round only for status pills, avatars and dots.
- Borders are 1 px; focus is a 2 px Logo Blue outline, 2 px away from the element.

## Components

### Buttons
Small, solid and unambiguous: 36 px tall, 16 px side padding, label weight, 6 px corners, an icon
8 px from the text when there is one.
- **Primary:** Logo Blue with white text; hover Logo Blue Deep. One per view for the main action.
- **Secondary:** white with navy text and an Input Edge border; hover Page Mist.
- **Danger:** Danger Red with white text; hover the deeper red. Only for destroying something,
  usually inside a confirmation.
- **Ghost:** no background, Slate Muted text, 8 px padding; hover Page Mist with navy text. For
  toolbar and icon actions.
- **Focus** is the 2 px blue outline; **disabled** is 60% opacity with a not-allowed cursor.

### Inputs
Quiet and exact: 36 px tall, white, a 1 px Input Edge border, 6 px corners, 12 px side padding,
body text, placeholders in Slate Muted. An invalid field turns its border Danger Red and shows its
error below in red caption-sized text; a hint sits below in Slate Muted. The label is above, in
label weight, 4 px from the field.

### Cards
A white surface with a Hairline border, 8 px corners and the card shadow; 16 px padding (24 px for
a large form). A clickable card (a stat tile) turns its border Logo Blue on hover and focus.

### Tables
The workhorse of the product. White, inside a card; a 40 px header on Page Mist in Slate Muted label
text; rows separated by hairlines; cells 16 px from the sides. A row's actions stay pinned to the
right edge.

### Navigation
A white sidebar with a hairline right edge. Group names in the small upper-case group label; links
32 px tall, Slate Muted with a Lucide icon, 12 px padding, 6 px corners; hover Page Mist with navy
text; the current page in Blue Wash with Logo Blue Deep text. Library and Administration fold away.

### Status badge
A rounded pill 24 px tall with a dot in its text colour, caption text, and a faint border in its own
text colour, so it reads on any row: the state of a record.

### Risk level chip
A square-cornered chip (4 px), 28 px tall, in the severity pair of its level, with the matrix's own
name for the level: how severe a risk is.

### Stat tile
A card with the metric's name, its value in the metric style, its target and its trend in caption
text; the whole tile is a link.

## Do's and Don'ts

### Do:
- **Do** use Logo Blue (#0b5bd3) only for actions, links, focus and the current menu item.
- **Do** take every colour from the theme tokens in `frontend/src/app.css`, so the dark scheme
  works without extra code.
- **Do** use the shared classes (`btn-primary`, `btn-secondary`, `btn-danger`, `btn-ghost`,
  `input`, `label`, `card`, `link`) instead of styling a control by hand.
- **Do** keep body text at 14 px and controls at 36 px; keep spacing in 8 px steps.
- **Do** show a state with the status badge and a risk level with the risk chip, always with its
  text label, never colour alone.
- **Do** use tabular figures for numbers that are compared.
- **Do** keep at least 4.5:1 contrast for text in both schemes (WCAG 2.1 AA).

### Don't:
- **Don't** use gradients, hero images, glossy effects or decorative illustrations (flashy
  marketing).
- **Don't** make screens grey, cramped and form-heavy, with every field visible at once (old
  enterprise GRC tools).
- **Don't** use bright extra colours, cartoons or jokes in the copy (a playful app).
- **Don't** give a surface that stays in the page the raised shadow.
- **Don't** use a status colour for a risk level, or a severity colour for a status.
- **Don't** write a colour, radius or shadow as a literal in a component, or add a `dark:` variant
  to one.
