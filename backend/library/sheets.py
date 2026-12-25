"""Excel import kit (Spec §2.5, FR-LIB-13): a framework from a spreadsheet, and structure-only templates.

Copyrighted standards (ISO, PCI DSS, CIS, CSA CCM, SOC 2, COBIT, HITRUST, NERC CIP) are never
bundled. A template gives only a standard's numbering; the customer types or pastes the wording from
the copy they are licensed to use, and uploads the workbook. The upload becomes an ordinary library
file (YAML), validated by the same schema and rules as any other (services.store).
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

import yaml

from library.services import MAX_UPLOAD_BYTES, LibraryError

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_ROWS = 20_000
MAX_CELL = 20_000
MAX_UNZIPPED = 60 * 1024 * 1024  # an .xlsx is a zip: refuse one that inflates past this ("zip bomb")
NAMESPACE = "custom"
LIBRARY_SHEET, REQUIREMENTS_SHEET, GROUPS_SHEET, README_SHEET = "Library", "Requirements", "Groups", "Read me"
QUESTIONS_SHEET = "Questions"
LIBRARY_FIELDS = (
    "ref_id",
    "name",
    "version",
    "provider",
    "copyright",
    "description",
    "publication_date",
    "locale",
)
REQUIRED_FIELDS = ("ref_id", "name", "provider", "copyright")
COLUMNS = (
    "ref_id",
    "parent_ref_id",
    "name",
    "description",
    "assessable",
    "importance",
    "groups",
    "typical_evidence",
    "annotation",
)
GROUP_COLUMNS = ("ref_id", "name", "description", "default_selected")
# P1-3: one row per choice; a text question takes one row with the choice columns empty.
QUESTION_COLUMNS = (
    "requirement_ref_id",
    "question_id",
    "text",
    "type",
    "choice_id",
    "choice_label",
    "result",
    "score",
)
IMPORTANCE = {"mandatory", "recommended", "nice_to_have", "undefined"}
YES, NO = {"yes", "y", "true", "1", "x"}, {"no", "n", "false", "0"}


def is_workbook(raw: bytes) -> bool:
    return raw[:4] == b"PK\x03\x04"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-.") or "x"


def _cell(value: Any) -> str:
    """A cell as text. Whole numbers typed as numbers (Excel turns 5.1 into a float) come back as written."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    return str(value).strip()


def _rows(sheet: Any) -> list[list[str]]:
    out = []
    for row in sheet.iter_rows(values_only=True):
        out.append([_cell(v) for v in row])
        if len(out) > MAX_ROWS + 1:
            raise LibraryError([f"Sheet {sheet.title}: more than {MAX_ROWS} rows."])
    return out


def _table(sheet: Any, columns: tuple[str, ...], required: str) -> list[tuple[int, dict[str, str]]]:
    """Rows as dicts keyed by the header row (case and spaces ignored), with their row numbers."""
    rows = _rows(sheet)
    if not rows:
        return []
    header = [re.sub(r"[\s-]+", "_", h.lower()) for h in rows[0]]
    if required not in header:
        raise LibraryError(
            [f"Sheet {sheet.title}: the first row must name the columns, including {required}."]
        )
    unknown = sorted({h for h in header if h and h not in columns})
    if unknown:
        raise LibraryError([f"Sheet {sheet.title}: unknown column(s) {', '.join(unknown)}."])
    table = []
    for number, row in enumerate(rows[1:], start=2):
        record = {h: row[i] if i < len(row) else "" for i, h in enumerate(header) if h}
        if any(record.values()):
            table.append((number, record))
    return table


def _questions(
    sheet: Any, requirements: dict[str, bool]
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """The Questions sheet as questions per requirement ref_id, checked like YAML questions.

    `requirements`: every ref_id of the Requirements sheet, with whether it is assessable.
    Rows sharing requirement_ref_id and question_id make one question; its text and type come
    from its first row.
    """
    from core import questions as qa

    errors: list[str] = []
    drafts: dict[tuple[str, str], dict[str, Any]] = {}
    for number, r in _table(sheet, QUESTION_COLUMNS, "question_id"):
        where = f"{QUESTIONS_SHEET} row {number}"
        ref, qid = r.get("requirement_ref_id", ""), r.get("question_id", "")
        if not ref or not qid:
            errors.append(f"{where}: requirement_ref_id and question_id are required.")
            continue
        if ref not in requirements:
            errors.append(
                f"{where}: requirement_ref_id {ref} is not a ref_id on the {REQUIREMENTS_SHEET} sheet."
            )
            continue
        if not requirements[ref]:
            errors.append(f"{where}: {ref} is a heading; questions go on requirements.")
            continue
        draft = drafts.get((ref, qid))
        kind = r.get("type", "").lower()
        if draft is None:
            draft = drafts[(ref, qid)] = {"row": number, "id": qid, "text": r.get("text", ""), "type": kind}
        else:
            for name, value in (("text", r.get("text", "")), ("type", kind)):
                if value and value != draft[name]:
                    errors.append(
                        f"{where}: question {qid} already has another {name} on row {draft['row']}; "
                        f"leave it empty here or make them the same."
                    )
        has_choice = any(r.get(c) for c in ("choice_id", "choice_label", "result", "score"))
        if not has_choice:
            continue
        choice: dict[str, Any] = {"id": r.get("choice_id", ""), "label": r.get("choice_label", "")}
        result = r.get("result", "").lower().replace(" ", "_")
        if result:
            choice["result"] = result
        score = r.get("score", "")
        if score:
            if not re.fullmatch(r"-?\d+", score):
                errors.append(f"{where}: score must be a whole number.")
            else:
                choice["score"] = int(score)
        draft.setdefault("choices", []).append(choice)

    by_requirement: dict[str, list[dict[str, Any]]] = {}
    for (ref, _qid), draft in drafts.items():
        number = draft.pop("row")
        taken = {q["id"] for q in by_requirement.get(ref, [])}
        try:
            clean = qa.validate_questions([draft], taken=taken)
        except qa.QuestionError as exc:
            for message in exc.messages:
                errors.append(
                    f"{QUESTIONS_SHEET} row {number}: question {draft['id']}: {message.split(': ', 1)[-1]}"
                )
            continue
        by_requirement.setdefault(ref, []).extend(clean)
    for ref, items in by_requirement.items():
        if len(items) > qa.MAX_QUESTIONS:
            errors.append(f"{QUESTIONS_SHEET}: {ref} has more than {qa.MAX_QUESTIONS} questions.")
    return by_requirement, errors


def _check_zip(raw: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED:
                raise LibraryError(["The workbook is too large once unpacked."])
    except zipfile.BadZipFile as exc:
        raise LibraryError(["The file could not be read as an Excel workbook (.xlsx)."]) from exc


def workbook_to_library(raw: bytes) -> dict[str, Any]:
    """The workbook as a library document; every problem found is reported at once, with its row."""
    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException

    if len(raw) > MAX_UPLOAD_BYTES:
        raise LibraryError(["The file is larger than 10 MB."])
    _check_zip(raw)
    try:
        # openpyxl parses with defusedxml when it is installed (it is a dependency): no XML entity attacks.
        book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except (InvalidFileException, KeyError, OSError, ValueError, zipfile.BadZipFile) as exc:
        raise LibraryError(["The file could not be read as an Excel workbook (.xlsx)."]) from exc
    missing = [s for s in (LIBRARY_SHEET, REQUIREMENTS_SHEET) if s not in book.sheetnames]
    if missing:
        raise LibraryError([f"The workbook needs a sheet named {s}." for s in missing])
    errors: list[str] = []

    meta: dict[str, str] = {}
    for number, row in enumerate(_rows(book[LIBRARY_SHEET]), start=1):
        key = re.sub(r"[\s-]+", "_", row[0].lower()) if row else ""
        if key in LIBRARY_FIELDS:
            meta[key] = row[1] if len(row) > 1 else ""
        elif key and key not in ("field", "#"):
            errors.append(f"{LIBRARY_SHEET} row {number}: unknown field {row[0]}.")
    errors += [
        f"{LIBRARY_SHEET}: {f} is required."
        + (" Say whose text this is and on what licence you use it." if f == "copyright" else "")
        for f in REQUIRED_FIELDS
        if not meta.get(f)
    ]
    version = meta.get("version") or "1"
    if not version.isdigit() or int(version) < 1:
        errors.append(f"{LIBRARY_SHEET}: version must be a whole number of 1 or more.")
    key = slug(meta.get("ref_id", ""))

    groups = []
    if GROUPS_SHEET in book.sheetnames:
        for number, g in _table(book[GROUPS_SHEET], GROUP_COLUMNS, "ref_id"):
            if not g.get("ref_id"):
                errors.append(f"{GROUPS_SHEET} row {number}: ref_id is empty.")
                continue
            group: dict[str, Any] = {"ref_id": g["ref_id"], "name": g.get("name") or g["ref_id"]}
            if g.get("description"):
                group["description"] = g["description"]
            group["default_selected"] = g.get("default_selected", "").lower() in YES
            groups.append(group)

    table = _table(book[REQUIREMENTS_SHEET], COLUMNS, "ref_id")
    if not table:
        errors.append(f"{REQUIREMENTS_SHEET}: add at least one requirement row.")
    parents = {r.get("parent_ref_id") for _, r in table if r.get("parent_ref_id")}
    seen: dict[str, int] = {}
    urns: dict[str, str] = {}
    nodes = []
    for number, r in table:
        where = f"{REQUIREMENTS_SHEET} row {number}"
        ref = r.get("ref_id", "")
        if not ref:
            errors.append(f"{where}: ref_id is empty.")
            continue
        if any(len(v) > MAX_CELL for v in r.values()):
            errors.append(f"{where}: a cell is longer than {MAX_CELL} characters.")
        node_urn = f"urn:{NAMESPACE}:risk:req_node:{key}:{slug(ref)}"
        if ref in seen or node_urn in urns.values():
            errors.append(f"{where}: ref_id {ref} is also used on row {seen.get(ref, '?')}.")
            continue
        seen[ref], urns[ref] = number, node_urn
        node: dict[str, Any] = {"urn": node_urn}
        parent = r.get("parent_ref_id", "")
        if parent:
            if parent not in urns:
                errors.append(f"{where}: parent_ref_id {parent} must be a ref_id on a row above this one.")
            else:
                node["parent_urn"] = urns[parent]
        flag = r.get("assessable", "").lower()
        if flag and flag not in YES | NO:
            errors.append(f"{where}: assessable must be yes or no.")
        # Left empty: a row that has rows under it is a heading, any other row is a requirement.
        node["assessable"] = flag in YES if flag else ref not in parents
        node["ref_id"] = ref
        if r.get("name"):
            if len(r["name"]) > 255:
                errors.append(f"{where}: name is longer than 255 characters; put the rest in description.")
            node["name"] = r["name"][:255]
        importance = r.get("importance", "").lower().replace(" ", "_")
        if importance:
            if importance not in IMPORTANCE:
                errors.append(f"{where}: importance must be one of {', '.join(sorted(IMPORTANCE))}.")
            node["importance"] = importance
        if r.get("groups"):
            node["implementation_groups"] = sorted(
                {g.strip() for g in re.split(r"[,;]", r["groups"]) if g.strip()}
            )
        for name in ("description", "typical_evidence", "annotation"):
            if r.get(name):
                node[name] = r[name]
        nodes.append(node)
    if QUESTIONS_SHEET in book.sheetnames:
        asked, question_errors = _questions(
            book[QUESTIONS_SHEET], {n["ref_id"]: n["assessable"] for n in nodes}
        )
        errors += question_errors
        for node in nodes:
            if node["ref_id"] in asked:
                node["questions"] = asked[node["ref_id"]]
    if errors:
        raise LibraryError(errors)

    doc: dict[str, Any] = {
        "urn": f"urn:{NAMESPACE}:risk:library:{key}",
        "locale": meta.get("locale") or "en",
        "ref_id": meta["ref_id"],
        "name": meta["name"],
        "description": meta.get("description", ""),
        "copyright": meta["copyright"],
        "version": int(version),
        "provider": meta["provider"],
        "packager": "Imported from a spreadsheet",
        "dependencies": [],
        "objects": {
            "framework": {
                "urn": f"urn:{NAMESPACE}:risk:framework:{key}",
                "ref_id": meta["ref_id"],
                "name": meta["name"],
                **({"description": meta["description"]} if meta.get("description") else {}),
                **({"implementation_groups_definition": groups} if groups else {}),
                "requirement_nodes": nodes,
            }
        },
    }
    if meta.get("publication_date"):
        doc["publication_date"] = meta["publication_date"]
    return doc


def workbook_to_yaml(raw: bytes) -> bytes:
    return yaml.safe_dump(workbook_to_library(raw), allow_unicode=True, sort_keys=False).encode("utf-8")


# --- structure-only templates ------------------------------------------------------------------


@dataclass
class Template:
    key: str
    title: str
    edition: str
    provider: str
    ref_id: str
    rows: list[tuple[str, str]] = field(default_factory=list)  # (ref_id, parent ref_id)
    groups: list[tuple[str, str, bool]] = field(default_factory=list)  # (ref_id, name, default)
    row_groups: dict[str, str] = field(default_factory=dict)
    note: str = ""

    @property
    def requirements(self) -> int:
        parents = {p for _, p in self.rows if p}
        return sum(1 for ref, _ in self.rows if ref not in parents)


def _numbered(prefix: str, count: int, parent: str, sep: str = ".", width: int = 0) -> list[tuple[str, str]]:
    return [(f"{prefix}{sep}{str(n).zfill(width)}", parent) for n in range(1, count + 1)]


def _iso_27001() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    clauses = {"4": 4, "5": 3, "6": 3, "7": 5, "8": 3, "9": 3, "10": 2}
    nested = {"6.1": 3, "7.5": 3, "9.2": 2, "9.3": 3}  # sub-clauses that have their own sub-clauses
    for clause, count in clauses.items():
        rows.append((clause, ""))
        for ref, parent in _numbered(clause, count, clause):
            rows.append((ref, parent))
            if ref in nested:
                rows += _numbered(ref, nested[ref], ref)
    for theme, count in {"A.5": 37, "A.6": 8, "A.7": 14, "A.8": 34}.items():  # 93 Annex A controls
        rows.append((theme, ""))
        rows += _numbered(theme, count, theme)
    return rows


def _families(
    families: dict[str, int], *, sep: str = ".", width: int = 0, children: bool = True
) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for family, count in families.items():
        rows.append((family, ""))
        if children:
            rows += _numbered(family, count, family, sep, width)
    return rows


SOC2_CRITERIA = {
    "CC1": 5,
    "CC2": 3,
    "CC3": 4,
    "CC4": 2,
    "CC5": 3,
    "CC6": 8,
    "CC7": 5,
    "CC8": 1,
    "CC9": 2,
    "A1": 3,
    "C1": 2,
    "PI1": 5,
    "P1": 1,
    "P2": 1,
    "P3": 2,
    "P4": 3,
    "P5": 2,
    "P6": 7,
    "P7": 1,
    "P8": 1,
}
SOC2_GROUPS = {
    "CC": "security",
    "A": "availability",
    "C": "confidentiality",
    "PI": "processing_integrity",
    "P": "privacy",
}


def _soc2() -> tuple[list[tuple[str, str]], dict[str, str]]:
    rows = _families(SOC2_CRITERIA)
    # Each criterion's category is its letters: CC6.1 → CC (security), PI1.2 → PI (processing integrity).
    tags = {ref: SOC2_GROUPS[ref.rstrip("0123456789.")] for ref, _parent in rows}
    return rows, tags


TEMPLATES: dict[str, Template] = {
    t.key: t
    for t in (
        Template(
            "blank",
            "Blank framework",
            "",
            "",
            "MY-FRAMEWORK",
            rows=[("1", ""), ("1.1", "1"), ("1.2", "1")],
            note="A starting point for any framework: replace the example rows.",
        ),
        Template(
            "iso-27001-2022",
            "ISO/IEC 27001",
            "2022 (with Amendment 1:2024)",
            "ISO/IEC",
            "ISO-IEC-27001-2022",
            rows=_iso_27001(),
            note="Clauses 4 to 10 and the 93 Annex A controls (A.5 to A.8).",
        ),
        Template(
            "iso-27701",
            "ISO/IEC 27701",
            "your edition",
            "ISO/IEC",
            "ISO-IEC-27701",
            rows=[],
            note="The 2019 and 2025 editions are numbered differently: add the clauses and controls of "
            "your edition as rows.",
        ),
        Template(
            "soc-2",
            "SOC 2 — AICPA Trust Services Criteria",
            "2017 (revised points of focus 2022)",
            "AICPA",
            "AICPA-TSC-2017",
            rows=_soc2()[0],
            row_groups=_soc2()[1],
            groups=[
                ("security", "Security (common criteria)", True),
                ("availability", "Availability", False),
                ("confidentiality", "Confidentiality", False),
                ("processing_integrity", "Processing integrity", False),
                ("privacy", "Privacy", False),
            ],
            note="The common criteria CC1 to CC9 and the additional criteria A1, C1, PI1 and P1 to P8. "
            "Each criterion is in the group of its trust services category.",
        ),
        Template(
            "cis-controls-v8.1",
            "CIS Critical Security Controls",
            "v8.1",
            "Center for Internet Security",
            "CIS-CONTROLS-8.1",
            rows=_families(
                {
                    str(n): c
                    for n, c in enumerate(
                        (5, 7, 14, 12, 6, 8, 7, 12, 7, 7, 5, 8, 11, 9, 7, 14, 9, 5), start=1
                    )
                }
            ),
            groups=[("ig1", "IG1", True), ("ig2", "IG2", False), ("ig3", "IG3", False)],
            note="The 18 Controls and their 153 Safeguards. Put each Safeguard's Implementation Groups "
            "in the groups column, for example: ig1, ig2, ig3.",
        ),
        Template(
            "csa-ccm-v4",
            "CSA Cloud Controls Matrix",
            "v4.0",
            "Cloud Security Alliance",
            "CSA-CCM-4.0",
            rows=_families(
                {
                    "A&A": 6,
                    "AIS": 7,
                    "BCR": 11,
                    "CCC": 9,
                    "CEK": 21,
                    "DCS": 15,
                    "DSP": 19,
                    "GRC": 8,
                    "HRS": 13,
                    "IAM": 16,
                    "IPY": 4,
                    "IVS": 9,
                    "LOG": 13,
                    "SEF": 8,
                    "STA": 14,
                    "TVM": 10,
                    "UEM": 14,
                },
                sep="-",
                width=2,
            ),
            note="The 17 domains and 197 control IDs of CCM v4.0.",
        ),
        Template(
            "pci-dss-v4.0.1",
            "PCI DSS",
            "v4.0.1",
            "PCI Security Standards Council",
            "PCI-DSS-4.0.1",
            rows=[(str(n), "") for n in range(1, 13)] + [("A1", ""), ("A2", ""), ("A3", "")],
            note="The 12 principal requirements and Appendices A1 to A3. Add each defined requirement "
            "(for example 1.1.1) as a row under its principal requirement.",
        ),
        Template(
            "cobit-2019",
            "COBIT",
            "2019",
            "ISACA",
            "COBIT-2019",
            rows=_families({"EDM": 5, "APO": 14, "BAI": 11, "DSS": 6, "MEA": 4}, sep="", width=2),
            note="The 5 domains and 40 governance and management objectives.",
        ),
        Template(
            "hitrust-csf",
            "HITRUST CSF",
            "your version",
            "HITRUST Alliance",
            "HITRUST-CSF",
            rows=[(str(n).zfill(2), "") for n in range(0, 14)],
            note="The control categories 00 to 13. Add the control references of your version as rows.",
        ),
        Template(
            "nerc-cip",
            "NERC CIP Reliability Standards",
            "current versions",
            "NERC",
            "NERC-CIP",
            rows=[(f"CIP-{n:03d}", "") for n in range(2, 15)],
            note="One row per standard, CIP-002 to CIP-014. Add each requirement (R1, R2…) as rows "
            "under its standard, and any newer standard.",
        ),
    )
}

README = (
    "How to use this template",
    "",
    "1. This workbook contains no text from {title}. It gives only the numbering of {title} {edition}, so "
    "you can type or paste each name and description from the copy you are licensed to use.",
    "2. Check that your licence allows you to keep the text in Trioptix. Put whose text it is and on what "
    "licence you use it in the copyright field of the Library sheet.",
    "3. Requirements sheet: one row per heading or requirement. parent_ref_id is the ref_id of a row above. "
    "Leave assessable empty and rows with rows under them become headings. importance is mandatory, "
    "recommended, nice_to_have or undefined. groups lists implementation groups from the Groups sheet.",
    "4. Keep the ref_id columns as text, so Excel does not turn 5.10 into 5.1.",
    "5. Questions sheet (optional): questions an auditor answers on a requirement. One row per choice; "
    "rows with the same requirement_ref_id and question_id make one question, whose text and type come "
    "from its first row. type is single (one choice), multiple (any number) or text (free text: one row, "
    "no choices). A choice may carry a result (compliant, partially_compliant, non_compliant, "
    "not_applicable) and a whole-number score; the requirement's result and score are then worked out "
    "from the answers.",
    "6. Upload the workbook on the Libraries page, then load it. Every problem is listed with its row.",
)


def template_workbook(key: str) -> bytes:
    import openpyxl
    from openpyxl.styles import Font

    template = TEMPLATES[key]
    book = openpyxl.Workbook()
    bold = Font(bold=True)
    readme = book.active
    readme.title = README_SHEET
    for line in README:
        readme.append([line.format(title=template.title, edition=template.edition).replace("  ", " ")])
    readme.append([])
    readme.append([template.note])
    readme["A1"].font = bold
    readme.column_dimensions["A"].width = 120

    lib = book.create_sheet(LIBRARY_SHEET)
    lib.append(["field", "value"])
    title = f"{template.title} {template.edition}".strip() if template.key != "blank" else ""
    for name, value in (
        ("ref_id", template.ref_id),
        ("name", title),
        ("version", "1"),
        ("provider", template.provider),
        ("copyright", ""),
        ("description", ""),
        ("publication_date", ""),
        ("locale", "en"),
    ):
        lib.append([name, value])
    lib.column_dimensions["A"].width, lib.column_dimensions["B"].width = 20, 80

    req = book.create_sheet(REQUIREMENTS_SHEET)
    req.append(list(COLUMNS))
    parents = {p for _, p in template.rows if p}
    for ref, parent in template.rows:
        req.append(
            [
                ref,
                parent,
                "",
                "",
                "no" if ref in parents else "",
                "",
                template.row_groups.get(ref, ""),
                "",
                "",
            ]
        )
    for col, width in zip("ABCDEFGHI", (14, 14, 40, 60, 11, 13, 16, 30, 30), strict=True):
        req.column_dimensions[col].width = width
    for row in req.iter_rows(min_col=1, max_col=2):
        for cell in row:
            cell.number_format = "@"  # text, so 5.10 stays 5.10

    groups = book.create_sheet(GROUPS_SHEET)
    groups.append(list(GROUP_COLUMNS))
    for ref, name, default in template.groups:
        groups.append([ref, name, "", "yes" if default else "no"])
    questions = book.create_sheet(QUESTIONS_SHEET)
    questions.append(list(QUESTION_COLUMNS))
    for col, width in zip("ABCDEFGH", (18, 14, 50, 9, 12, 30, 20, 7), strict=True):
        questions.column_dimensions[col].width = width
    for row in questions.iter_rows(min_col=1, max_col=1):
        for cell in row:
            cell.number_format = "@"
    for sheet in (lib, req, groups, questions):
        for cell in sheet[1]:
            cell.font = bold
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
