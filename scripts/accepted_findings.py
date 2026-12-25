"""P3-1: read security/accepted-findings.yml for the CI scans.

python scripts/accepted_findings.py --check          fail if a review date has passed
python scripts/accepted_findings.py pip-audit        print --ignore-vuln flags
python scripts/accepted_findings.py trivy            print a .trivyignore (ids and aliases)
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parent.parent / "security" / "accepted-findings.yml"
REQUIRED = ("id", "tool", "package", "reason", "review_by")


def load() -> list[dict]:
    entries = yaml.safe_load(FILE.read_text(encoding="utf-8")) or []
    for n, entry in enumerate(entries, 1):
        missing = [k for k in REQUIRED if not entry.get(k)]
        if missing:
            sys.exit(f"{FILE.name} entry {n}: missing {', '.join(missing)}")
    return entries


def main(argv: list[str]) -> int:
    entries = load()
    if argv == ["--check"]:
        today = datetime.datetime.now(datetime.UTC).date()
        late = [e for e in entries if e["review_by"] < today]
        for e in late:
            print(f"Review due since {e['review_by']}: {e['id']} ({e['package']}). Fix it or set a new date.")
        print(f"{len(entries)} accepted finding(s), {len(late)} overdue.")
        return 1 if late else 0
    if len(argv) == 1 and argv[0] in ("pip-audit", "trivy"):
        mine = [e for e in entries if e["tool"] == argv[0]]
        if argv[0] == "pip-audit":
            print(" ".join(f"--ignore-vuln {e['id']}" for e in mine))
        else:
            for e in mine:
                for vid in [e["id"], *e.get("aliases", [])]:
                    print(f"{vid}  # {e['package']}, review by {e['review_by']}")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
