"""Build Trioptix's bundled framework libraries from the publishers' own files.

Only frameworks whose text may be redistributed are built here (Spec §2.5): U.S. Government works
(NIST publications, the CFR) are in the public domain in the United States, and EU legislation on
EUR-Lex may be reused with acknowledgement (Commission Decision 2011/833/EU). Copyrighted standards
(ISO, PCI, CIS, CSA, AICPA, ISACA, HITRUST, NERC) are not built: users import their licensed copy.

    uv run --no-project --with openpyxl,pyyaml,pdfplumber,pypdf,beautifulsoup4 \
        python tools/libraries/build.py fetch SOURCES_DIR
    uv run --no-project --with openpyxl,pyyaml,pdfplumber,pypdf,beautifulsoup4 \
        python tools/libraries/build.py build SOURCES_DIR backend/library/bundled [name ...]

`fetch` downloads every source into SOURCES_DIR (kept out of the repository); `build` writes one
YAML file per framework. The source URL and the SHA-256 of the file used go into each file, so a
reviewer can check the text against the original.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import yaml

PACKAGER = "Trioptix"
NS = "trioptix"
OSCAL = "https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov/SP800-53/rev5/json/"
ECFR = "https://www.ecfr.gov/api/renderer/v1/content/enhanced/current/"
EURLEX = "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:"

SOURCES = {
    "csf2.xlsx": "https://csrc.nist.gov/extensions/nudp/services/json/csf/download?olirids=all",
    "53_catalog.json": OSCAL + "NIST_SP-800-53_rev5_catalog.json",
    "53_low.json": OSCAL + "NIST_SP-800-53_rev5_LOW-baseline_profile.json",
    "53_moderate.json": OSCAL + "NIST_SP-800-53_rev5_MODERATE-baseline_profile.json",
    "53_high.json": OSCAL + "NIST_SP-800-53_rev5_HIGH-baseline_profile.json",
    "53_privacy.json": OSCAL + "NIST_SP-800-53_rev5_PRIVACY-baseline_profile.json",
    "171r2.xlsx": "https://csrc.nist.gov/files/pubs/sp/800/171/r2/upd1/final/docs/sp800-171r2-security-reqs.xlsx",
    "far.html": ECFR + "title-48?part=52&section=52.204-21",
    "cmmc170.html": ECFR + "title-32?part=170&section=170.14",
    "800-37r2.pdf": "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-37r2.pdf",
    "800-61r3.pdf": "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf",
    "hipaa.html": ECFR + "title-45?part=164&subpart=C",
    "gdpr.html": EURLEX + "32016R0679",
    "nis2.html": EURLEX + "32022L2555",
    "dora.html": EURLEX + "32022R2554",
}

US_GOV = (
    "Public domain in the United States: a work of the U.S. Government (17 U.S.C. 105). "
    "Converted by Trioptix from the publisher's file; no endorsement by {who} is implied."
)
EU_LAW = (
    "© European Union, https://eur-lex.europa.eu/. Reused under Commission Decision 2011/833/EU. "
    "Only the text published in the Official Journal of the European Union is authentic. "
    "Converted by Trioptix; the European Union does not endorse this product."
)


# --- helpers ---------------------------------------------------------------------------------


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-")


def squash(text: str) -> str:
    """One line, single spaces."""
    return re.sub(r"\s+", " ", text or "").strip()


def short(text: str, limit: int = 255) -> str:
    text = squash(text)
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def clean_block(text: str) -> str:
    """Multi-line text: trim every line, drop runs of empty lines; keeps the publisher's lines."""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in (text or "").splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


class Tree:
    """Requirement nodes in file order, with URNs derived from ref_ids."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.nodes: list[dict[str, Any]] = []
        self.urns: set[str] = set()

    def add(
        self,
        ref: str,
        name: str,
        *,
        parent: str | None = None,
        assessable: bool = True,
        depth: int = 1,
        **fields: Any,
    ) -> str:
        urn = f"urn:{NS}:risk:req_node:{self.key}:{slug(ref)}"
        if urn in self.urns:
            raise SystemExit(f"duplicate node {urn}")
        self.urns.add(urn)
        node: dict[str, Any] = {"urn": urn}
        if parent:
            node["parent_urn"] = parent
        node |= {"assessable": assessable, "depth": depth, "ref_id": ref, "name": short(name)}
        node |= {k: v for k, v in fields.items() if v not in (None, "", [])}
        self.nodes.append(node)
        return urn


def library(
    key: str,
    *,
    ref_id: str,
    name: str,
    description: str,
    copyright: str,
    provider: str,
    publication_date: str,
    tree: Tree,
    version: int = 1,
    **framework: Any,
) -> dict[str, Any]:
    return {
        "urn": f"urn:{NS}:risk:library:{key}",
        "locale": "en",
        "ref_id": ref_id,
        "name": name,
        "description": description,
        "copyright": copyright,
        "version": version,
        "publication_date": publication_date,
        "provider": provider,
        "packager": PACKAGER,
        "dependencies": [],
        "objects": {
            "framework": {
                "urn": f"urn:{NS}:risk:framework:{key}",
                "ref_id": ref_id,
                "name": name,
                "description": description,
                **framework,
                "requirement_nodes": tree.nodes,
            }
        },
    }


def _str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    """Multi-line text as a YAML block, so it stays readable in review."""
    if "\n" in value:
        value = "\n".join(ln.rstrip() for ln in value.splitlines())
        return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", value)


yaml.SafeDumper.add_representer(str, _str)


def write(doc: dict[str, Any], out: Path, sources: list[tuple[str, Path]]) -> None:
    head = [
        f"# {doc['name']}",
        "# Generated by tools/libraries/build.py. Do not edit by hand: change the generator and rebuild.",
        "# Sources (URL, then the SHA-256 of the file used):",
        *(f"#   {SOURCES[name]}\n#     sha256 {sha256(path)}" for name, path in sources),
    ]
    body = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=4096)
    path = out / f"{doc['ref_id'].lower()}.yaml"
    path.write_text("\n".join(head) + "\n" + body, encoding="utf-8", newline="\n")
    nodes = doc["objects"]["framework"]["requirement_nodes"]
    print(
        f"{path.name}: {len(nodes)} nodes, {sum(n['assessable'] for n in nodes)} assessable, "
        f"{path.stat().st_size // 1024} KiB"
    )


# --- NIST CSF 2.0 ----------------------------------------------------------------------------


def csf_rows(src: Path) -> Iterator[tuple[str, str, str, str]]:
    """(level, id, name or statement, text) from the CSF 2.0 Reference Tool export."""
    import openpyxl

    sheet = openpyxl.load_workbook(src / "csf2.xlsx", read_only=True)["CSF 2.0"]
    for row in sheet.iter_rows(min_row=3, values_only=True):
        func, cat, sub, examples, refs = (str(c).strip() if c else "" for c in row[:5])
        if func:
            m = re.match(r"(.+?) \((\w\w)\): (.+)", func, re.S)
            if m is None:  # the function name repeated alone after its last row
                assert re.fullmatch(r"[A-Z]+ \(\w\w\)", func), func
                continue
            yield "function", m[2], m[1].title(), squash(m[3])
        elif cat:
            m = re.match(r"(.+?) \((\w\w\.\w\w)\): (.+)", cat, re.S)
            assert m, cat
            if "[Withdrawn" not in m[3]:  # CSF 1.1 categories that CSF 2.0 withdrew
                yield "category", m[2], m[1], squash(m[3])
        elif sub:
            m = re.match(r"(\w\w\.\w\w-\d\d): (.+)", sub, re.S)
            assert m, sub
            if "[Withdrawn" not in m[2]:
                yield "subcategory", m[1], squash(m[2]), clean_block(examples) + "\x00" + clean_block(refs)


def build_csf(src: Path, out: Path) -> None:
    tree = Tree("nist-csf-2.0")
    parents: dict[str, str] = {}
    for level, ref, name, extra in csf_rows(src):
        if level == "function":
            parents[ref] = tree.add(ref, name, assessable=False, depth=1, description=extra)
        elif level == "category":
            parents[ref] = tree.add(
                ref, name, parent=parents[ref[:2]], assessable=False, depth=2, description=extra
            )
        else:
            examples, refs = extra.split("\x00")
            notes = []
            if examples:
                notes.append("Implementation examples (NIST):\n" + examples)
            if refs:
                notes.append("Informative references (NIST):\n" + refs)
            tree.add(
                ref, name, parent=parents[ref[:5]], depth=3, description=name, annotation="\n\n".join(notes)
            )
    doc = library(
        "nist-csf-2.0",
        ref_id="NIST-CSF-2.0",
        name="NIST Cybersecurity Framework (CSF) 2.0",
        description=(
            "The CSF 2.0 Core: 6 Functions, 22 Categories and 106 Subcategories of cybersecurity "
            "outcomes, with NIST's implementation examples and informative references. "
            "Source: the NIST CSF 2.0 Reference Tool export."
        ),
        copyright=US_GOV.format(who="NIST"),
        provider="NIST",
        publication_date="2024-02-26",
        tree=tree,
    )
    write(doc, out, [("csf2.xlsx", src / "csf2.xlsx")])


# --- NIST SP 800-53 Rev. 5 (with the FISMA baselines) -----------------------------------------


def _param_text(param: dict[str, Any], params: dict[str, dict[str, Any]]) -> str:
    if "select" in param:
        sel = param["select"]
        kind = "Selection (one or more)" if sel.get("how-many") == "one-or-more" else "Selection"
        return f"[{kind}: {'; '.join(_insert(c, params) for c in sel.get('choice', []))}]"
    label = _insert(param.get("label", param["id"]), params)
    # SP 800-53 prints assignments as "[Assignment: organization-defined <label>]".
    if not label.startswith("organization-defined"):
        label = f"organization-defined {label}"
    return f"[Assignment: {label}]"


def _insert(text: str, params: dict[str, dict[str, Any]]) -> str:
    return re.sub(
        r"\{\{\s*insert:\s*param,\s*([\w.-]+)\s*\}\}",
        lambda m: _param_text(params[m[1]], params) if m[1] in params else m[0],
        text,
    )


def _label(obj: dict[str, Any]) -> str:
    """The label as SP 800-53 prints it (AC-2(1)), not the zero-padded or SP 800-53A variants."""
    labels = [p for p in obj.get("props", []) if p["name"] == "label"]
    plain = [p["value"] for p in labels if "class" not in p]
    return (plain or [p["value"] for p in labels] or [""])[0]


def _statement(part: dict[str, Any], params: dict[str, Any], indent: int = 0) -> list[str]:
    lines = []
    label = _label(part)
    prose = squash(_insert(part.get("prose", ""), params))
    if prose or label:
        lines.append("  " * indent + " ".join(x for x in (label, prose) if x))
    for sub in part.get("parts", []):
        if sub.get("name") == "item":
            lines += _statement(sub, params, indent + (1 if label else 0))
    return lines


def _withdrawn(ctrl: dict[str, Any]) -> bool:
    return any(
        p["name"] == "status" and p["value"] in ("withdrawn", "moved-to") for p in ctrl.get("props", [])
    )


def build_800_53(src: Path, out: Path) -> None:
    catalog = json.loads((src / "53_catalog.json").read_text(encoding="utf-8"))["catalog"]
    baselines: dict[str, set[str]] = {}
    for key in ("low", "moderate", "high", "privacy"):
        profile = json.loads((src / f"53_{key}.json").read_text(encoding="utf-8"))["profile"]
        baselines[key] = {
            i for inc in profile["imports"] for c in inc["include-controls"] for i in c["with-ids"]
        }
    tree = Tree("nist-sp-800-53-rev5")

    def add_control(ctrl: dict[str, Any], parent: str, depth: int, params: dict[str, Any]) -> None:
        if _withdrawn(ctrl):
            return
        params = params | {p["id"]: p for p in ctrl.get("params", [])}
        statement = next((p for p in ctrl.get("parts", []) if p["name"] == "statement"), None)
        guidance = next((p for p in ctrl.get("parts", []) if p["name"] == "guidance"), None)
        groups = [k for k in ("low", "moderate", "high", "privacy") if ctrl["id"] in baselines[k]]
        urn = tree.add(
            _label(ctrl),
            ctrl["title"],
            parent=parent,
            depth=depth,
            description="\n".join(_statement(statement, params)) if statement else "",
            annotation=("Discussion (NIST):\n" + squash(_insert(guidance.get("prose", ""), params)))
            if guidance
            else "",
            implementation_groups=groups or ["none"],
            importance="mandatory" if groups else "nice_to_have",
        )
        for sub in ctrl.get("controls", []):
            add_control(sub, urn, depth + 1, params)

    for group in catalog["groups"]:
        family = tree.add(group["id"].upper(), group["title"], assessable=False, depth=1)
        for ctrl in group["controls"]:
            add_control(ctrl, family, 2, {})
    meta = catalog["metadata"]
    doc = library(
        "nist-sp-800-53-rev5",
        ref_id="NIST-SP-800-53-R5",
        name="NIST SP 800-53 Rev. 5 — Security and Privacy Controls (FISMA baselines)",
        description=(
            f"Every current control and control enhancement of SP 800-53 Rev. 5 (catalog version "
            f"{meta.get('version', '')}), with NIST's discussion. The implementation groups are the "
            "SP 800-53B baselines used for FISMA: Low, Moderate, High and Privacy. Controls in no "
            "baseline are in the group 'Not in a baseline'. Withdrawn controls are left out. "
            "Source: NIST OSCAL content."
        ),
        copyright=US_GOV.format(who="NIST"),
        provider="NIST",
        publication_date=str(meta.get("last-modified", "2020-09-23"))[:10],
        tree=tree,
        implementation_groups_definition=[
            {"ref_id": "low", "name": "Low baseline", "default_selected": False},
            {"ref_id": "moderate", "name": "Moderate baseline", "default_selected": True},
            {"ref_id": "high", "name": "High baseline", "default_selected": False},
            {"ref_id": "privacy", "name": "Privacy baseline", "default_selected": False},
            {
                "ref_id": "none",
                "name": "Not in a baseline",
                "default_selected": False,
                "description": "Controls and enhancements that SP 800-53B assigns to no baseline.",
            },
        ],
    )
    write(
        doc,
        out,
        [(f"53_{k}.json", src / f"53_{k}.json") for k in ("catalog", "low", "moderate", "high", "privacy")],
    )


# --- CMMC 2.0 (FAR 52.204-21, NIST SP 800-171 R2, selected SP 800-172) --------------------------

FAMILIES = {
    "3.1": "AC",
    "3.2": "AT",
    "3.3": "AU",
    "3.4": "CM",
    "3.5": "IA",
    "3.6": "IR",
    "3.7": "MA",
    "3.8": "MP",
    "3.9": "PS",
    "3.10": "PE",
    "3.11": "RA",
    "3.12": "CA",
    "3.13": "SC",
    "3.14": "SI",
}
# 48 CFR 52.204-21(b)(1) paragraph → CMMC domain (32 CFR 170.14(c)(1): DD.L1-REQ).
FAR_DOMAINS = {
    "i": "AC",
    "ii": "AC",
    "iii": "AC",
    "iv": "AC",
    "v": "IA",
    "vi": "IA",
    "vii": "MP",
    "viii": "PE",
    "ix": "PE",
    "x": "SC",
    "xi": "SC",
    "xii": "SI",
    "xiii": "SI",
    "xiv": "SI",
    "xv": "SI",
}


def _ecfr_text(path: Path) -> list[str]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    return [squash(p.get_text(" ")) for p in soup.find_all(["p", "td"]) if squash(p.get_text(" "))]


def build_cmmc(src: Path, out: Path) -> None:
    import openpyxl

    tree = Tree("cmmc-2.0")
    sheet = openpyxl.load_workbook(src / "171r2.xlsx", read_only=True)["SP 800-171"]
    rows = [r for r in sheet.iter_rows(min_row=2, values_only=True) if r[2]]
    domains: dict[str, str] = {}
    for r in rows:
        dd = FAMILIES[".".join(str(r[2]).split(".")[:2])]
        if dd not in domains:
            domains[dd] = tree.add(dd, str(r[0]).strip(), assessable=False, depth=1)

    far = [t for t in _ecfr_text(src / "far.html") if re.match(r"\([ivx]+\) ", t)][:15]
    assert len(far) == 15, far
    for text in far:
        m = re.match(r"\(([ivx]+)\) (.+)", text)
        assert m
        dd = FAR_DOMAINS[m[1]]
        tree.add(
            f"{dd}.L1-b.1.{m[1]}",
            m[2],
            parent=domains[dd],
            depth=2,
            description=m[2],
            implementation_groups=["l1"],
            importance="mandatory",
            annotation=f"48 CFR 52.204-21(b)(1)({m[1]}).",
        )
    for r in rows:
        req = str(r[2]).strip()
        dd = FAMILIES[".".join(req.split(".")[:2])]
        text = squash(str(r[4]))
        tree.add(
            f"{dd}.L2-{req}",
            text,
            parent=domains[dd],
            depth=2,
            description=text,
            implementation_groups=["l2"],
            importance="mandatory",
            annotation=f"NIST SP 800-171 R2 {req} ({r[1]} security requirement).\n\n"
            f"Discussion (NIST):\n{squash(str(r[5] or ''))}",
        )
    lines = _ecfr_text(src / "cmmc170.html")
    l3 = [
        (m[2], lines[i + 1])
        for i, ln in enumerate(lines)
        if (m := re.match(r"\(([ivx]+)\) ([A-Z]{2}\.L3-[\d.]+e)$", ln))
    ]
    assert len(l3) == 24, len(l3)
    for ref, text in l3:
        tree.add(
            ref,
            text,
            parent=domains[ref[:2]],
            depth=2,
            description=text,
            implementation_groups=["l3"],
            importance="mandatory",
            annotation="Selected NIST SP 800-172 requirement with DoD-defined parameters "
            "(32 CFR 170.14(c)(4), Table 1).",
        )
    # Keep each domain's requirements together, in level order.
    tops = [n for n in tree.nodes if n["depth"] == 1]
    children: dict[str, list[dict[str, Any]]] = {}
    for n in tree.nodes:
        if n["depth"] == 2:
            children.setdefault(n["parent_urn"], []).append(n)
    tree.nodes = [x for top in tops for x in (top, *children.get(top["urn"], []))]
    doc = library(
        "cmmc-2.0",
        ref_id="CMMC-2.0",
        name="CMMC 2.0 — Cybersecurity Maturity Model Certification",
        description=(
            "The security requirements of CMMC Levels 1–3 as set by 32 CFR 170.14: Level 1 is the 15 "
            "basic safeguarding requirements of FAR 52.204-21(b)(1); Level 2 is the 110 requirements "
            "of NIST SP 800-171 R2 (with NIST's discussion); Level 3 is the 24 selected SP 800-172 "
            "requirements with DoD-defined parameters. A Level 3 assessment also needs Level 2: "
            "select both groups."
        ),
        copyright=US_GOV.format(who="the U.S. Department of Defense or NIST"),
        provider="U.S. Department of Defense; NIST",
        publication_date="2024-12-16",
        tree=tree,
        implementation_groups_definition=[
            {
                "ref_id": "l1",
                "name": "Level 1",
                "default_selected": False,
                "description": "FAR 52.204-21 basic safeguarding of Federal Contract Information.",
            },
            {
                "ref_id": "l2",
                "name": "Level 2",
                "default_selected": True,
                "description": "NIST SP 800-171 R2, for Controlled Unclassified Information.",
            },
            {
                "ref_id": "l3",
                "name": "Level 3",
                "default_selected": False,
                "description": "Selected NIST SP 800-172 requirements; Level 2 is also required.",
            },
        ],
    )
    write(doc, out, [(n, src / n) for n in ("171r2.xlsx", "far.html", "cmmc170.html")])


# --- NIST SP 800-37 Rev. 2 (RMF tasks) ---------------------------------------------------------

RMF_STEPS = [
    ("P", "Prepare"),
    ("C", "Categorize"),
    ("S", "Select"),
    ("I", "Implement"),
    ("A", "Assess"),
    ("R", "Authorize"),
    ("M", "Monitor"),
]
RMF_TASKS = {"P": 18, "C": 3, "S": 6, "I": 2, "A": 6, "R": 5, "M": 7}
RMF_NOISE = re.compile(
    r"^(=====PAGE.*|NIST SP 800-37, REVISION 2.*|_{5,}.*|CHAPTER THREE.*PAGE.*|This publication is available.*|"
    r"A System Life Cycle Approach.*|RISK MANAGEMENT FRAMEWORK FOR INFORMATION SYSTEMS AND ORGANIZATIONS.*)$"
)
RMF_FIELDS = (
    "Potential Inputs",
    "Expected Outputs",
    "Primary Responsibility",
    "Supporting Roles",
    "System Development Life Cycle Phase",
    "Discussion",
    "References",
)


def build_800_37(src: Path, out: Path) -> None:
    lines = [ln.rstrip() for ln in (src / "800-37r2.txt").read_text(encoding="utf-8").splitlines()]
    start = next(i for i, ln in enumerate(lines) if re.match(r"TASK P-1\s+Identify and assign", ln))
    end = next(i for i, ln in enumerate(lines) if i > start and re.match(r"^APPENDIX A\b", ln.strip()))
    purposes: dict[str, str] = {}
    keep: list[str] = []
    box: list[str] | None = None
    for i, ln in enumerate(lines):
        if ln.strip() == "Purpose":  # a step's purpose box, which runs to the end of its page
            box = []
            continue
        if box is not None:
            if ln.startswith("=====PAGE"):
                m = re.match(r"The purpose of the (\w+) step is (.+)", squash(" ".join(box)))
                if m:
                    purposes.setdefault(m[1], f"The purpose of the {m[1]} step is {m[2]}")
                box = None
            else:
                box.append(ln)
            continue
        if start <= i < end:
            keep.append(ln)
    tasks: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None
    field = "title"
    for ln in (x.strip() for x in keep if not RMF_NOISE.match(x.strip())):
        m = re.match(r"^TASK ([PCSIARM]-\d+)\s+(.+)$", ln, re.I)  # the PDF writes "Task M-2"
        if m and m[1] not in tasks:
            current, field = tasks.setdefault(m[1], {"title": m[2]}), "title"
            continue
        if current is None:
            continue
        fm = re.match(r"^(%s):\s*(.*)$" % "|".join(RMF_FIELDS), ln)
        if fm:
            field = fm[1]
            current[field] = fm[2]
        elif re.match(r"^\d{2,3} \S", ln) and field == "Discussion":
            field = "_footnote"  # footnote text at the bottom of a page
        elif ln.isupper() and len(ln) > 3 and field in ("References", "_footnote"):
            field = "_heading"  # the next task's topic heading, e.g. RISK MANAGEMENT STRATEGY
        elif not field.startswith("_"):
            current[field] = current.get(field, "") + " " + ln
    assert len(purposes) == 7, sorted(purposes)
    tree = Tree("nist-sp-800-37-rev2")
    for code, name in RMF_STEPS:
        step = tree.add(code, name, assessable=False, depth=1, description=purposes[name])
        for n in range(1, RMF_TASKS[code] + 1):
            t = tasks[f"{code}-{n}"]
            title = squash(t["title"])
            notes = [
                f"{f}: {squash(t[f])}"
                for f in (
                    "Potential Inputs",
                    "Primary Responsibility",
                    "Supporting Roles",
                    "System Development Life Cycle Phase",
                    "References",
                )
                if t.get(f)
            ]
            groups = ["organization"] if code == "P" and n <= 7 else ["system"]
            tree.add(
                f"{code}-{n}",
                title,
                parent=step,
                depth=2,
                description=title,
                typical_evidence=squash(t.get("Expected Outputs", "")),
                annotation="\n".join(notes),
                implementation_groups=groups,
                importance="mandatory",
            )
    doc = library(
        "nist-sp-800-37-rev2",
        ref_id="NIST-SP-800-37-R2",
        name="NIST SP 800-37 Rev. 2 — Risk Management Framework (RMF)",
        description=(
            "The 47 tasks of the seven RMF steps (Prepare, Categorize, Select, Implement, Assess, "
            "Authorize, Monitor), each with its expected outputs (as typical evidence), inputs, roles "
            "and life-cycle phase. Prepare tasks P-1 to P-7 are organization-level; all others are "
            "system-level. Source: the NIST SP 800-37 Rev. 2 PDF."
        ),
        copyright=US_GOV.format(who="NIST"),
        provider="NIST",
        publication_date="2018-12-20",
        tree=tree,
        implementation_groups_definition=[
            {"ref_id": "organization", "name": "Organization level", "default_selected": True},
            {"ref_id": "system", "name": "System level", "default_selected": True},
        ],
    )
    write(doc, out, [("800-37r2.pdf", src / "800-37r2.pdf")])


# --- NIST SP 800-61 Rev. 3 (incident response CSF 2.0 Community Profile) -----------------------


def _profile_61(src: Path) -> dict[str, dict[str, str]]:
    """CSF element → {priority, notes}, read by column position from Tables 2 and 3."""
    import pdfplumber

    found: dict[str, dict[str, str]] = {}
    current: str | None = None
    with pdfplumber.open(src / "800-61r3.pdf") as pdf:
        for page in pdf.pages:
            words = page.extract_words()
            head = [w for w in words if w["text"] in ("Priority", "Recommendations,")]
            if len(head) < 2:
                continue
            prio_x = next(w["x0"] for w in head if w["text"] == "Priority") - 4
            rec_x = next(w["x0"] for w in head if w["text"] == "Recommendations,") - 4
            head_bottom = min(w["bottom"] for w in head)  # a page may hold the end of one table and the next
            desc_x = min((w["x0"] for w in words if w["text"] == "Description"), default=prio_x) - 70
            rows: list[list[dict[str, Any]]] = []  # words on one line, within 2 pt of its first word
            for w in sorted(
                (w for w in words if head_bottom < w["top"] <= page.height - 60), key=lambda w: w["top"]
            ):
                if rows and w["top"] - rows[-1][0]["top"] <= 2:
                    rows[-1].append(w)
                else:
                    rows.append([w])
            for line in rows:
                row = sorted(line, key=lambda w: w["x0"])
                first = " ".join(w["text"] for w in row if w["x0"] < desc_x)
                prio = " ".join(w["text"] for w in row if prio_x <= w["x0"] < rec_x)
                notes = " ".join(w["text"] for w in row if w["x0"] >= rec_x)
                whole = " ".join(w["text"] for w in row)
                if re.match(r"^(\d+\.\d|Table \d|Note:|CSF Element)", whole):
                    current = None  # body text or a repeated header between tables
                    continue
                m = re.match(r"^([A-Z]{2}(?:\.[A-Z]{2}(?:-\d\d)?)?)\b", first)
                if m:
                    current = m[1]
                    found.setdefault(current, {"priority": "", "notes": ""})
                if current is None:
                    continue
                if prio in ("High", "Medium", "Low") and not found[current]["priority"]:
                    found[current]["priority"] = prio
                if notes:
                    found[current]["notes"] += " " + notes
    for v in found.values():
        v["notes"] = re.sub(r"\s+([RCN]\d+:)", r"\n\1", squash(v["notes"])).strip()
    return found


def build_800_61(src: Path, out: Path) -> None:
    profile = _profile_61(src)
    tree = Tree("nist-sp-800-61-rev3")
    parents: dict[str, str] = {}
    missing = []
    for level, ref, name, extra in csf_rows(src):
        entry = profile.get(ref, {"priority": "", "notes": ""})
        if level == "function":
            parents[ref] = tree.add(ref, name, assessable=False, depth=1, description=extra)
        elif level == "category":
            parents[ref] = tree.add(
                ref,
                name,
                parent=parents[ref[:2]],
                assessable=False,
                depth=2,
                description=extra,
                annotation=entry["notes"],
            )
        else:
            if not entry["priority"]:
                missing.append(ref)
            notes = entry["notes"]
            tree.add(
                ref,
                name,
                parent=parents[ref[:5]],
                depth=3,
                description=name + ("\n\n" + notes if notes else ""),
                annotation=f"Priority for incident response (SP 800-61r3): {entry['priority'] or 'not set'}. "
                "R = recommendation, C = consideration, N = note.",
                implementation_groups=[(entry["priority"] or "low").lower()],
            )
    print(f"  800-61r3: no priority found for {missing or 'none'}")
    doc = library(
        "nist-sp-800-61-rev3",
        ref_id="NIST-SP-800-61-R3",
        name="NIST SP 800-61 Rev. 3 — Incident Response Recommendations (CSF 2.0 Community Profile)",
        description=(
            "SP 800-61 Rev. 3 organizes incident response around the CSF 2.0 outcomes. Each "
            "Subcategory carries its priority for incident response (High, Medium or Low: the "
            "implementation groups) and NIST's recommendations (R), considerations (C) and notes (N). "
            "Source: the NIST SP 800-61 Rev. 3 PDF, Tables 2 and 3."
        ),
        copyright=US_GOV.format(who="NIST"),
        provider="NIST",
        publication_date="2025-04-03",
        tree=tree,
        implementation_groups_definition=[
            {"ref_id": "high", "name": "High priority", "default_selected": True},
            {"ref_id": "medium", "name": "Medium priority", "default_selected": True},
            {"ref_id": "low", "name": "Low priority", "default_selected": False},
        ],
    )
    write(doc, out, [("800-61r3.pdf", src / "800-61r3.pdf"), ("csf2.xlsx", src / "csf2.xlsx")])


# --- HIPAA Security Rule (45 CFR Part 164 Subpart C) -------------------------------------------

HIPAA_SECTIONS = ("164.308", "164.310", "164.312", "164.314", "164.316")
ADDRESSABLE = (
    "Addressable: implement it if reasonable and appropriate; otherwise document why and implement "
    "an equivalent alternative measure if reasonable and appropriate (45 CFR 164.306(d)(3))."
)


def build_hipaa(src: Path, out: Path) -> None:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup((src / "hipaa.html").read_text(encoding="utf-8"), "html.parser")
    tree = Tree("hipaa-security-rule")
    for sec in HIPAA_SECTIONS:
        heading = soup.find(lambda t, s=sec: t.name == "h4" and t.get_text().strip().startswith(f"§ {s} "))
        title = squash(heading.get_text()).removeprefix(f"§ {sec} ").rstrip(".")
        sec_urn = tree.add(sec, title, assessable=False, depth=1)
        own = {  # paragraph id → its own text; get_text("") keeps "(i)" whole
            d["id"].removeprefix("p-"): squash(
                " ".join(p.get_text("") for p in d.find_all("p", recursive=False))
            )
            for d in soup.find_all("div", id=re.compile(rf"^p-{re.escape(sec)}\("))
        }
        standard: str | None = None
        specs: dict[str, list[tuple[str, str, str, str]]] = {}
        standards: list[tuple[str, str, str]] = []
        for pid, text in own.items():
            m = re.match(r"^\([0-9a-z]+\) Standard: ([^.]+)\. ?(.*)$", text)
            if m is None and pid == "164.308(b)(1)":
                # A standard (see Appendix A) whose text does not begin "Standard:".
                m = re.match(r"^\(1\) (Business associate contracts and other arrangements)\. ?(.*)$", text)
            if m:
                standard = pid.rsplit("(", 1)[0] if pid.endswith("(i)") else pid
                standards.append((standard, m[1], m[2]))
                specs[standard] = []
                continue
            m = re.match(
                r"^\([A-Za-z0-9]+\) (?:Implementation specifications?: )?([^()]+?) "
                r"\((Required|Addressable)\)\. ?(.*)$",
                text,
            )
            if m and standard and not m[1].startswith("Implementation specification"):
                specs[standard].append((pid, m[1], m[2], m[3]))
        for ref, name, text in standards:
            if specs[ref]:
                parent = tree.add(
                    ref, name, parent=sec_urn, assessable=False, depth=2, description=f"Standard: {text}"
                )
                for pid, sname, kind, stext in specs[ref]:
                    tree.add(
                        pid,
                        sname,
                        parent=parent,
                        depth=3,
                        description=stext or sname,
                        importance="mandatory" if kind == "Required" else "recommended",
                        annotation=f"Implementation specification ({kind})."
                        + (" " + ADDRESSABLE if kind == "Addressable" else ""),
                    )
            else:  # assessed as one requirement, with every paragraph under it
                # § 164.314(a)(1) is the standard of all of § 164.314(a): take (a)(2) too.
                base = ref.removesuffix("(1)") if ref.endswith("(1)") else ref
                body = "\n".join(t for pid, t in own.items() if pid == base or pid.startswith(base + "("))
                tree.add(
                    ref,
                    name,
                    parent=sec_urn,
                    depth=2,
                    description=body,
                    importance="mandatory",
                    annotation="Standard without separate implementation specifications.",
                )
    doc = library(
        "hipaa-security-rule",
        ref_id="HIPAA-SECURITY-RULE",
        name="HIPAA Security Rule — 45 CFR Part 164, Subpart C",
        description=(
            "The administrative, physical and technical safeguards, organizational requirements and "
            "documentation requirements of the HIPAA Security Rule (45 CFR 164.308–164.316). Each "
            "standard and implementation specification is a requirement: Required specifications are "
            "mandatory and Addressable ones recommended (see each annotation). Text from the eCFR as "
            f"retrieved on {dt.date.today().isoformat()}."
        ),
        copyright=(
            "Public domain in the United States: a U.S. federal regulation (45 CFR Part 164). "
            "Converted by Trioptix from the eCFR, which is not an official legal edition of the CFR."
        ),
        provider="U.S. Department of Health and Human Services",
        publication_date="2013-01-25",
        tree=tree,
    )
    write(doc, out, [("hipaa.html", src / "hipaa.html")])


# --- EU law: GDPR, NIS2, DORA -------------------------------------------------------------------


def _render(el: Any, indent: int = 0) -> list[str]:
    """EUR-Lex article body → lines, with points such as (a) or (i) on their own indented lines."""
    from bs4 import Tag

    lines: list[str] = []
    pad = "  " * indent
    for child in el.children:
        if not isinstance(child, Tag):
            continue
        if child.name == "p":
            text = squash(child.get_text(" "))
            if text and not {"oj-ti-art", "oj-sti-art"} & set(child.get("class", [])):
                lines.append(pad + text)
        elif child.name == "table":
            for tr in child.select(":scope > tbody > tr") or child.find_all("tr", recursive=False):
                cells = tr.find_all("td", recursive=False)
                if len(cells) >= 2:
                    inner = _render(cells[1], 0)
                    if inner:
                        lines.append(f"{pad}  {squash(cells[0].get_text(' '))} {inner[0].strip()}")
                        lines += [pad + "    " + x.strip() for x in inner[1:]]
        elif child.name == "div" and "eli-title" not in child.get("class", []):
            lines += _render(child, indent)
    return lines


def _eu_articles(path: Path) -> list[dict[str, Any]]:
    """Chapters, sections and articles of the enacting terms, in document order."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    items: list[dict[str, Any]] = []
    for div in soup.find_all("div", id=re.compile(r"^(cpt_[^.]+|cpt_[^.]+\.sct_\d+|art_\d+)$")):
        ident = div["id"]
        if ident.startswith("art_"):
            title_div = div.find("div", class_="eli-title")
            num = ident.removeprefix("art_")
            items.append(
                {
                    "kind": "article",
                    "num": int(num),
                    "title": squash(title_div.get_text(" ")) if title_div else f"Article {num}",
                    "text": "\n".join(_render(div)),
                }
            )
        else:
            ps = [squash(p.get_text(" ")) for p in div.find_all("p", recursive=False)]
            tit = div.find("div", id=f"{ident}.tit_1")
            items.append(
                {
                    "kind": "section" if ".sct_" in ident else "chapter",
                    "label": ps[0] if ps else ident,
                    "title": squash(tit.get_text(" ")) if tit else "",
                }
            )
    return items


def _points(text: str, paragraph: str) -> list[tuple[str, str]]:
    """The lettered points (a), (b)… of one numbered paragraph, e.g. NIS2 Art. 21(2)."""
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.strip().startswith(f"{paragraph}."))
    out = []
    for ln in lines[start + 1 :]:
        s = ln.strip()
        if re.match(r"^\d+\.\s", s):
            break
        m = re.match(r"^\(([a-z])\) (.+)$", s)
        if m:
            out.append((f"({paragraph})({m[1]})", m[2]))
    assert out, paragraph
    return out


def build_eu(
    src: Path,
    out: Path,
    *,
    key: str,
    file: str,
    ref_id: str,
    name: str,
    description: str,
    date: str,
    assessable: set[int],
    include: Callable[[int], bool],
    split: dict[int, str] | None = None,
) -> None:
    tree = Tree(key)
    chapter: dict[str, Any] | None = None
    section: dict[str, Any] | None = None
    for it in _eu_articles(src / file):
        if it["kind"] == "chapter":
            chapter, section = dict(it), None
            continue
        if it["kind"] == "section":
            section = dict(it)
            continue
        num = it["num"]
        if not include(num) or chapter is None:
            continue
        if "urn" not in chapter:
            roman = chapter["label"].split()[-1]
            title = chapter["title"].capitalize() if chapter["title"].isupper() else chapter["title"]
            chapter["ref"] = f"Ch. {roman}"
            chapter["urn"] = tree.add(chapter["ref"], f"Chapter {roman} — {title}", assessable=False, depth=1)
        if section is not None and "urn" not in section:
            number = section["label"].split()[-1]
            section["urn"] = tree.add(
                f"{chapter['ref']} Sec. {number}",
                f"Section {number} — {section['title']}",
                parent=chapter["urn"],
                assessable=False,
                depth=2,
            )
        parent, depth = (section["urn"], 3) if section else (chapter["urn"], 2)
        ref = f"Art. {num}"
        if split and num in split:
            art = tree.add(
                ref, it["title"], parent=parent, depth=depth, assessable=False, description=it["text"]
            )
            for pref, ptext in _points(it["text"], split[num]):
                label = re.sub(r"[;,]?( and| or)?$", "", ptext.strip())  # the list's own punctuation
                tree.add(
                    f"{ref}{pref}",
                    label[:1].upper() + label[1:],
                    parent=art,
                    depth=depth + 1,
                    description=ptext,
                    importance="mandatory",
                )
        else:
            is_req = num in assessable
            tree.add(
                ref,
                it["title"],
                parent=parent,
                depth=depth,
                assessable=is_req,
                description=it["text"],
                importance="mandatory" if is_req else "undefined",
            )
    doc = library(
        key,
        ref_id=ref_id,
        name=name,
        description=description,
        copyright=EU_LAW,
        provider="European Union",
        publication_date=date,
        tree=tree,
    )
    write(doc, out, [(file, src / file)])


def build_gdpr(src: Path, out: Path) -> None:
    build_eu(
        src,
        out,
        key="eu-gdpr",
        file="gdpr.html",
        ref_id="EU-GDPR",
        name="GDPR — Regulation (EU) 2016/679 (General Data Protection Regulation)",
        description=(
            "Chapters I–V of the GDPR: general provisions, principles, data subject rights, controller "
            "and processor obligations, and international transfers. The controller and processor "
            "obligations are assessable; Chapter I, Art. 23 (restrictions by law) and the voluntary "
            "codes and certification (Art. 40–43) are included for reference only. Chapters VI–XI "
            "(supervisory authorities, remedies, final provisions) are not included."
        ),
        date="2016-04-27",
        include=lambda n: 1 <= n <= 49,
        assessable=set(range(5, 23)) | set(range(24, 40)) | set(range(44, 50)),
    )


def build_nis2(src: Path, out: Path) -> None:
    build_eu(
        src,
        out,
        key="eu-nis2",
        file="nis2.html",
        ref_id="EU-NIS2",
        name="NIS2 — Directive (EU) 2022/2555",
        description=(
            "The NIS2 obligations on essential and important entities: governance (Art. 20), "
            "cybersecurity risk-management measures (Art. 21, one requirement per measure of "
            "Art. 21(2)), reporting obligations (Art. 23), use of certification (Art. 24) and the "
            "registry of entities (Art. 27). Chapter I is included for scope and definitions. NIS2 "
            "is a directive: also check the national law of each Member State you operate in."
        ),
        date="2022-12-27",
        include=lambda n: n <= 6 or 20 <= n <= 25 or n == 27,
        assessable={20, 23, 24, 27},
        split={21: "2"},
    )


def build_dora(src: Path, out: Path) -> None:
    build_eu(
        src,
        out,
        key="eu-dora",
        file="dora.html",
        ref_id="EU-DORA",
        name="DORA — Regulation (EU) 2022/2554 (Digital Operational Resilience Act)",
        description=(
            "The DORA obligations on financial entities: ICT risk management (Ch. II), ICT-related "
            "incident management, classification and reporting (Ch. III), digital operational "
            "resilience testing (Ch. IV), key principles for ICT third-party risk (Ch. V, Art. 28–30) "
            "and information sharing (Ch. VI). Articles addressed to authorities are included for "
            "reference only; the oversight framework for critical ICT third-party providers "
            "(Art. 31–44) is not included."
        ),
        date="2022-12-27",
        include=lambda n: n <= 30 or n == 45,
        # Art. 15, 20-22 task the ESAs and authorities; they are kept for reference.
        assessable=(set(range(5, 20)) - {15}) | {23} | set(range(24, 31)) | {45},
    )


BUILDERS: dict[str, Callable[[Path, Path], None]] = {
    "csf": build_csf,
    "800-53": build_800_53,
    "cmmc": build_cmmc,
    "800-37": build_800_37,
    "800-61": build_800_61,
    "hipaa": build_hipaa,
    "gdpr": build_gdpr,
    "nis2": build_nis2,
    "dora": build_dora,
}


def fetch(src: Path) -> None:
    from pypdf import PdfReader

    src.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (library build)"})
        with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 - fixed, known URLs
            (src / name).write_bytes(resp.read())
        print("fetched", name)
    with (src / "800-37r2.txt").open("w", encoding="utf-8", newline="\n") as fh:
        for i, page in enumerate(PdfReader(src / "800-37r2.pdf").pages):
            fh.write(f"\n=====PAGE {i + 1}\n" + (page.extract_text() or ""))


def main(argv: list[str]) -> None:
    if len(argv) >= 2 and argv[0] == "fetch":
        fetch(Path(argv[1]))
    elif len(argv) >= 3 and argv[0] == "build":
        src, out = Path(argv[1]), Path(argv[2])
        out.mkdir(parents=True, exist_ok=True)
        for key in argv[3:] or list(BUILDERS):
            BUILDERS[key](src, out)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
