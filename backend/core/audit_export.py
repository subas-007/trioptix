"""Audit export as XLSX and PDF (R2-4, FR-CMP-11).

Both files carry the same rows as the CSV export (`compliance.audit_csv_rows`), plus the answers.
They also have a summary built from `compliance.metrics`, so the figures match the screen.
"""

from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from django.utils import timezone

from core.api import csv_cell
from core.models import ComplianceAssessment, RequirementAssessment

RESULT_LABELS: dict[str, str] = {str(k): str(v) for k, v in RequirementAssessment.Result.choices}
STATUS_LABELS: dict[str, str] = {str(k): str(v) for k, v in RequirementAssessment.Status.choices}
AUDIT_STATUS_LABELS: dict[str, str] = {str(k): str(v) for k, v in ComplianceAssessment.Status.choices}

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
    keys = ("ref_id", "name", "result", "status", "score", "observation", "answers")
    header = [para(title) for key, title in COLUMNS if key in keys]
    body = [[para(_cell(r, k, sheet=False)) for k in keys] for r in rows]
    widths = [18 * mm, 60 * mm, 26 * mm, 20 * mm, 12 * mm, 68 * mm, 68 * mm]
    table = Table([header, *body], colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECF2")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return out.getvalue()
