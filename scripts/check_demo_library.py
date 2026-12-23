"""Phase 0 structural check of the synthetic demo library (WBS 0.4, OQ-11).

This is not the Phase 2 loader or JSON Schema (FR-LIB-01). It checks only the
facts the R1 pack pins: object counts, URN format and uniqueness, references,
tree shape, enumerations, and that the 5x5 grid follows its stated band rule.

Usage: uv run --no-project --with pyyaml python scripts/check_demo_library.py [path]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

DEFAULT = Path(__file__).resolve().parent.parent / "backend/library/demo/demo-security-baseline.yaml"

URN_RE = re.compile(r"^urn:[a-z0-9-]+:risk:(library|framework|req_node|reference_control|threat|matrix):[a-z0-9:._-]+$")
CATEGORIES = {"policy", "process", "technical", "physical", "procedure"}
CSF = {"govern", "identify", "protect", "detect", "respond", "recover"}
IMPORTANCE = {"mandatory", "recommended", "nice_to_have", "undefined"}
TOP_KEYS = {"urn", "locale", "ref_id", "name", "description", "copyright", "version",
            "publication_date", "provider", "packager", "translations", "dependencies", "objects"}
EXPECTED = {"sections": 4, "requirements": 16, "reference_controls": 10, "threats": 6, "matrices": 1}


def band(p: int, i: int) -> int:
    score = (p + 1) * (i + 1)
    return 0 if score <= 4 else 1 if score <= 9 else 2 if score <= 16 else 3


def check(doc: dict) -> list[str]:
    errors: list[str] = []
    err = errors.append

    unknown = set(doc) - TOP_KEYS
    if unknown:
        err(f"unknown top-level keys: {sorted(unknown)}")
    for key in ("urn", "name", "version", "copyright", "provider", "packager", "locale"):
        if not doc.get(key):
            err(f"missing top-level '{key}'")

    objs = doc.get("objects", {})
    rcs, threats = objs.get("reference_controls", []), objs.get("threats", [])
    fw, matrices = objs.get("framework", {}), objs.get("risk_matrix", [])
    nodes = fw.get("requirement_nodes", [])

    all_urns = [doc.get("urn")] + [fw.get("urn")] + [o.get("urn") for o in rcs + threats + nodes + matrices]
    for u in all_urns:
        if not u or not URN_RE.match(u) or u != u.lower():
            err(f"bad URN: {u!r}")
    dupes = {u for u in all_urns if all_urns.count(u) > 1}
    if dupes:
        err(f"duplicate URNs: {sorted(dupes)}")
    ref_ids = [o.get("ref_id") for o in rcs + threats + nodes]
    if len(ref_ids) != len(set(ref_ids)):
        err("duplicate ref_ids among controls/threats/nodes")

    for rc in rcs:
        if rc.get("category") not in CATEGORIES:
            err(f"{rc.get('ref_id')}: bad category {rc.get('category')!r}")
        if rc.get("csf_function") not in CSF:
            err(f"{rc.get('ref_id')}: bad csf_function {rc.get('csf_function')!r}")

    rc_urns, th_urns = {r["urn"] for r in rcs}, {t["urn"] for t in threats}
    igs = {g["ref_id"] for g in fw.get("implementation_groups_definition", [])}
    seen: dict[str, int] = {}
    used_rc: set[str] = set()
    used_th: set[str] = set()
    for n in nodes:
        rid = n.get("ref_id")
        parent = n.get("parent_urn")
        if parent is None:
            if n.get("depth") != 1:
                err(f"{rid}: root node must have depth 1")
        elif parent not in seen:
            err(f"{rid}: parent_urn not defined earlier in the file: {parent}")
        elif n.get("depth") != seen[parent] + 1:
            err(f"{rid}: depth {n.get('depth')} != parent depth + 1")
        seen[n["urn"]] = n.get("depth", 0)
        if n.get("assessable"):
            if n.get("importance") not in IMPORTANCE:
                err(f"{rid}: bad importance {n.get('importance')!r}")
            if not n.get("description"):
                err(f"{rid}: assessable requirement without description")
        if not isinstance(n.get("weight", 1), int) or n.get("weight", 1) < 1:
            err(f"{rid}: weight must be an int >= 1")
        for g in n.get("implementation_groups") or []:
            if g not in igs:
                err(f"{rid}: undefined implementation group {g!r}")
        for r in n.get("reference_controls") or []:
            if r not in rc_urns:
                err(f"{rid}: unknown reference control {r}")
            used_rc.add(r)
        for t in n.get("threats") or []:
            if t not in th_urns:
                err(f"{rid}: unknown threat {t}")
            used_th.add(t)
    if rc_urns - used_rc:
        err(f"reference controls not linked to any requirement: {sorted(rc_urns - used_rc)}")
    if th_urns - used_th:
        err(f"threats not linked to any requirement: {sorted(th_urns - used_th)}")

    for m in matrices:
        prob, imp, risk, grid = m.get("probability", []), m.get("impact", []), m.get("risk", []), m.get("grid", [])
        risk_ids = {r["id"] for r in risk}
        if len(grid) != len(prob) or any(len(row) != len(imp) for row in grid):
            err(f"{m.get('ref_id')}: grid shape does not match probability x impact")
            continue
        for p, row in enumerate(grid):
            for i, v in enumerate(row):
                if v not in risk_ids:
                    err(f"{m.get('ref_id')}: grid[{p}][{i}]={v} is not a risk id")
                elif len(prob) == len(imp) == 5 and v != band(p, i):
                    err(f"{m.get('ref_id')}: grid[{p}][{i}]={v} breaks the band rule (expected {band(p, i)})")

    counts = {
        "sections": sum(1 for n in nodes if not n.get("assessable")),
        "requirements": sum(1 for n in nodes if n.get("assessable")),
        "reference_controls": len(rcs),
        "threats": len(threats),
        "matrices": len(matrices),
    }
    for k, v in EXPECTED.items():
        if counts[k] != v:
            err(f"expected {v} {k}, found {counts[k]}")
    print("counts:", counts)
    return errors


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    errors = check(doc)
    for e in errors:
        print("ERROR:", e)
    print("OK" if not errors else f"FAILED ({len(errors)} errors)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
