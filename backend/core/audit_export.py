"""Audit report as XLSX and PDF (R2-4, FR-CMP-11; R2-7).

Both files carry the same rows as the CSV export (`compliance.audit_csv_rows`), plus the answers.
They open with a summary built from `compliance.metrics`, so the figures match the screen and the
dashboard. R2-7 adds the results per top-level section and the gaps (requirements answered
non-compliant or partially compliant) with their applied controls, status, owners and ETA.
Sections and gaps count the requirements in scope that the caller may view.
"""

from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from django.utils import timezone

from core.api import csv_cell
from core.compliance import compliance_percentage
from core.models import AppliedControl, ComplianceAssessment, RequirementAssessment

RESULT_LABELS: dict[str, str] = {str(k): str(v) for k, v in RequirementAssessment.Result.choices}
STATUS_LABELS: dict[str, str] = {str(k): str(v) for k, v in RequirementAssessment.Status.choices}
AUDIT_STATUS_LABELS: dict[str, str] = {str(k): str(v) for k, v in ComplianceAssessment.Status.choices}
CONTROL_STATUS_LABELS: dict[str, str] = {str(k): str(v) for k, v in AppliedControl.Status.choices}
RESULTS: tuple[str, ...] = tuple(RequirementAssessment.Result.values)
GAP_RESULTS = (RequirementAssessment.Result.NON_COMPLIANT, RequirementAssessment.Result.PARTIALLY_COMPLIANT)
NO_SECTION = "(No section)"

COLUMNS: tuple[tuple[str, str], ...] = (
    ("ref_id", "Ref"),
    ("name", "Requirement"),
    ("section", "Section"),
    ("result", "Result"),
    ("status", "Status"),
    ("score", "Score"),
    ("observation", "Observation"),
    ("answers", "Answers"),
    ("applied_controls", "Applied controls"),
    ("evidences", "Evidences"),
)


def summary_rows(audit: ComplianceAssessment, metrics: dict[str, Any]) -> list[tuple[str, str]]:
    pct = metrics["compliance_percentage"]
    score = metrics["score"]
    rows = [
        ("Audit", audit.name),
        ("Reference", audit.ref_id),
        ("Framework", str(audit.framework)),
        ("Perimeter", str(audit.perimeter)),
        ("Status", AUDIT_STATUS_LABELS.get(audit.status, audit.status)),
        ("Due date", audit.due_date.isoformat() if audit.due_date else ""),
        ("Requirements in scope", str(metrics["assessable_count"])),
        ("Progress", f"{metrics['progress']}%"),
        ("Compliance", "" if pct is None else f"{pct}%"),
        ("Score", "" if score is None else str(score)),
    ]
    rows += [(f"Result: {RESULT_LABELS[k]}", str(v)) for k, v in metrics["results"].items()]
    rows.append(("Exported", timezone.localtime().strftime("%Y-%m-%d %H:%M")))
    return rows


def sections(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per top-level section, in framework order: requirements in scope by result, and compliance."""
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not row.get("selected"):
            continue
        name = row.get("section") or NO_SECTION
        entry = out.setdefault(name, {"section": name, "total": 0, "results": dict.fromkeys(RESULTS, 0)})
        entry["total"] += 1
        entry["results"][row["result"]] += 1
    for entry in out.values():
        res = entry["results"]
        entry["compliance_percentage"] = compliance_percentage(
            entry["total"], res["compliant"], res["not_applicable"]
        )
    return list(out.values())


def gaps(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Requirements in scope answered non-compliant or partially compliant, with their controls."""
    return [r for r in rows if r.get("selected") and r.get("result") in GAP_RESULTS]


def _control_line(c: dict[str, Any]) -> str:
    label = " ".join(filter(None, [c["ref_id"], c["name"]]))
    parts = [CONTROL_STATUS_LABELS.get(c["status"], c["status"])]
    if c["owners"]:
        parts.append(f"owner {c['owners']}")
    if c["eta"]:
        parts.append(f"ETA {c['eta']}")
    return f"{label} ({', '.join(parts)})"


def _controls_text(row: dict[str, Any]) -> str:
    details = row.get("control_details") or []
    return "\n".join(_control_line(c) for c in details) if details else "No control"


def _section_values(entry: dict[str, Any]) -> list[Any]:
    pct = entry["compliance_percentage"]
    return [
        entry["section"],
        entry["total"],
        *(entry["results"][k] for k in RESULTS),
        "" if pct is None else f"{pct}%",
    ]


SECTION_HEADER = ("Section", "In scope", *(RESULT_LABELS[k] for k in RESULTS), "Compliance")
GAP_HEADER = ("Ref", "Requirement", "Section", "Result", "Observation", "Applied controls")


def _gap_values(row: dict[str, Any], sheet: bool = True) -> list[str]:
    return [
        _cell(row, "ref_id", sheet),
        _cell(row, "name", sheet),
        _cell(row, "section", sheet),
        _cell(row, "result", sheet),
        _cell(row, "observation", sheet),
        csv_cell(_controls_text(row)) if sheet else _controls_text(row),
    ]


def _cell(row: dict[str, Any], key: str, sheet: bool = True) -> str:
    """A row's value as text; in a sheet, formula-like text is neutralised (as in the CSV)."""
    value = row.get(key)
    if key == "result":
        return RESULT_LABELS.get(str(value), str(value or ""))
    if key == "status":
        return STATUS_LABELS.get(str(value), str(value or ""))
    if key == "score":
        return "" if value is None else str(value)
    if not sheet:
        return (
            "; ".join(map(str, value)) if isinstance(value, list) else ("" if value is None else str(value))
        )
    return csv_cell(value)


def to_xlsx(audit: ComplianceAssessment, metrics: dict[str, Any], rows: list[dict[str, Any]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    book = Workbook()
    sheet = book.active
    sheet.title = "Summary"
    for label, value in summary_rows(audit, metrics):
        sheet.append([label, csv_cell(value)])
    sheet.column_dimensions["A"].width = 28
    sheet.column_dimensions["B"].width = 60
    sec = book.create_sheet("Sections")
    sec.append(list(SECTION_HEADER))
    for entry in sections(rows):
        line = _section_values(entry)
        line[0] = csv_cell(line[0])
        sec.append(line)
    sec.freeze_panes = "B2"
    sec.column_dimensions["A"].width = 40
    gap = book.create_sheet("Gaps")
    gap.append(list(GAP_HEADER))
    for row in gaps(rows):
        gap.append(_gap_values(row))
    gap.freeze_panes = "A2"
    for letter, width in zip("ABCDEF", (12, 40, 28, 18, 50, 60), strict=True):
        gap.column_dimensions[letter].width = width
    for ws in (sec, gap):
        for cell in ws[1]:
            cell.font = Font(bold=True)
    req = book.create_sheet("Requirements")
    req.append([title for _, title in COLUMNS])
    for cell in req[1]:
        cell.font = Font(bold=True)
    for row in rows:
        values: list[Any] = [_cell(row, key) for key, _ in COLUMNS]
        score = row.get("score")
        values[[k for k, _ in COLUMNS].index("score")] = score if score is not None else ""
        req.append(values)
    req.freeze_panes = "A2"
    for letter, width in zip("ABCDEFGHIJ", (12, 40, 28, 18, 14, 8, 50, 50, 30, 30), strict=True):
        req.column_dimensions[letter].width = width
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def to_pdf(audit: ComplianceAssessment, metrics: dict[str, Any], rows: list[dict[str, Any]]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=7.5, leading=9)
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"Audit: {audit.name}",
        author="Trioptix",
    )

    def para(text: str, style: Any = small) -> Paragraph:
        return Paragraph(escape(text or "").replace("\n", "<br/>"), style)

    story: list[Any] = [para(f"Audit: {audit.name}", styles["Title"]), Spacer(1, 4 * mm)]
    summary = Table(
        [[para(k), para(v)] for k, v in summary_rows(audit, metrics)], colWidths=[60 * mm, 140 * mm]
    )
    summary.setStyle(
        TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    )
    story += [summary, Spacer(1, 6 * mm)]
    grid = TableStyle(
        [
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECF2")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]
    )
    story.append(para("Results per section", styles["Heading2"]))
    sec_rows = [[para(str(v)) for v in _section_values(e)] for e in sections(rows)]
    if sec_rows:
        n = len(RESULTS)
        sec = Table(
            [[para(h) for h in SECTION_HEADER], *sec_rows],
            colWidths=[70 * mm, 18 * mm, *([(160 / n) * mm] * n), 22 * mm],
            repeatRows=1,
        )
        sec.setStyle(grid)
        story.append(sec)
    else:
        story.append(para("No requirement in scope."))
    story += [Spacer(1, 6 * mm), para("Gaps and their controls", styles["Heading2"])]
    gap_rows = [[para(v) for v in _gap_values(r, sheet=False)] for r in gaps(rows)]
    if gap_rows:
        gap = Table(
            [[para(h) for h in GAP_HEADER], *gap_rows],
            colWidths=[18 * mm, 60 * mm, 36 * mm, 26 * mm, 60 * mm, 72 * mm],
            repeatRows=1,
        )
        gap.setStyle(grid)
        story.append(gap)
    else:
        story.append(para("No requirement is answered non-compliant or partially compliant."))
    story += [Spacer(1, 6 * mm), para("Requirements", styles["Heading2"])]
    keys = ("ref_id", "name", "result", "status", "score", "observation", "answers")
    header = [para(title) for key, title in COLUMNS if key in keys]
    body = [[para(_cell(r, k, sheet=False)) for k in keys] for r in rows]
    widths = [18 * mm, 60 * mm, 26 * mm, 20 * mm, 12 * mm, 68 * mm, 68 * mm]
    table = Table([header, *body], colWidths=widths, repeatRows=1)
    table.setStyle(grid)
    story.append(table)
    doc.build(story)
    return out.getvalue()
