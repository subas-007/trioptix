"""The bundled frameworks (Spec §2.5, FR-LIB-11/12): only redistributable text, valid and loadable."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from core.models import ComplianceAssessment, Perimeter, RequirementAssessment
from library import services
from library.models import Framework, LoadedLibrary, RequirementNode, StoredLibrary

pytestmark = pytest.mark.django_db

# (assessable requirements, all nodes): a regeneration that changes these must be reviewed.
EXPECTED = {
    "urn:trioptix:risk:library:nist-csf-2.0": (106, 134),
    "urn:trioptix:risk:library:nist-sp-800-53-rev5": (1014, 1034),
    "urn:trioptix:risk:library:nist-sp-800-37-rev2": (47, 54),
    "urn:trioptix:risk:library:nist-sp-800-61-rev3": (106, 134),
    "urn:trioptix:risk:library:cmmc-2.0": (149, 163),
    "urn:trioptix:risk:library:hipaa-security-rule": (48, 66),
    "urn:trioptix:risk:library:eu-gdpr": (40, 64),
    "urn:trioptix:risk:library:eu-nis2": (14, 26),
    "urn:trioptix:risk:library:eu-dora": (23, 37),
}
# Publishers whose standards are copyrighted and may not be bundled without a licence (§2.5).
COPYRIGHTED = (
    "ISO",
    "IEC",
    "PCI",
    "AICPA",
    "ISACA",
    "Center for Internet Security",
    "Cloud Security Alliance",
    "HITRUST",
    "NERC",
    "Open Group",
)


def _docs() -> list[tuple[Path, dict[str, Any]]]:
    return [(p, services.parse(p.read_bytes())[0]) for p in sorted(services.BUNDLED_DIR.glob("*.yaml"))]


def test_every_bundled_file_is_valid_and_redistributable():
    docs = _docs()
    assert {d["urn"] for _, d in docs} == set(EXPECTED)
    for path, doc in docs:
        assert services.validate(doc) == [], path.name
        assert doc["copyright"] and doc["provider"] and doc["packager"] == "Trioptix", path.name  # FR-LIB-12
        assert "Public domain" in doc["copyright"] or "Decision 2011/833/EU" in doc["copyright"], path.name
        assert not any(name in doc["provider"] for name in COPYRIGHTED), path.name
        text = path.read_text(encoding="utf-8")
        assert text.startswith("# ") and "sha256 " in text.split("urn:", 1)[0], (
            f"{path.name}: no source record"
        )
        nodes = doc["objects"]["framework"]["requirement_nodes"]
        assert (sum(n["assessable"] for n in nodes), len(nodes)) == EXPECTED[doc["urn"]], path.name


def test_bundled_frameworks_are_registered_once():
    stored = StoredLibrary.objects.filter(urn__in=EXPECTED)
    assert stored.count() == len(EXPECTED) and all(s.builtin and not s.is_loaded for s in stored)
    assert services.register_bundled() == []  # unchanged files are skipped


def test_sp_800_53_loads_with_fisma_baselines(root):
    loaded = services.import_library(
        StoredLibrary.objects.get(urn="urn:trioptix:risk:library:nist-sp-800-53-rev5")
    )
    framework = Framework.objects.get(library=loaded)
    ac2 = RequirementNode.objects.get(framework=framework, ref_id="AC-2")
    assert ac2.name == "Account Management" and ac2.implementation_groups == ["low", "moderate", "high"]
    assert "[Assignment: organization-defined" in ac2.description
    enh = RequirementNode.objects.get(framework=framework, ref_id="AC-2(1)")
    assert enh.parent_urn == ac2.urn and enh.depth == 3
    # A control in no baseline is never selected by default (a node without groups always would be).
    assert all(
        n.implementation_groups for n in RequirementNode.objects.filter(framework=framework, assessable=True)
    )
    groups = {g["ref_id"]: g for g in framework.implementation_groups_definition}
    assert [k for k, g in groups.items() if g.get("default_selected")] == ["moderate"]


def test_cmmc_levels_and_an_audit_on_level_2(root, make_domain):
    loaded = services.import_library(StoredLibrary.objects.get(urn="urn:trioptix:risk:library:cmmc-2.0"))
    framework = Framework.objects.get(library=loaded)
    by_group: dict[str, int] = {}
    for groups in RequirementNode.objects.filter(framework=framework, assessable=True).values_list(
        "implementation_groups", flat=True
    ):
        for g in groups:
            by_group[g] = by_group.get(g, 0) + 1
    assert by_group == {"l1": 15, "l2": 110, "l3": 24}  # 32 CFR 170.14(c)(2)-(4)

    from core.compliance import create_audit

    perimeter = Perimeter.objects.create(name="Plant", folder=make_domain("Corp"))
    audit = create_audit({"name": "CMMC L2", "perimeter": perimeter, "framework": framework})
    assert isinstance(audit, ComplianceAssessment)
    selected = RequirementAssessment.objects.filter(
        compliance_assessment=audit, selected=True, requirement__assessable=True
    )
    assert selected.count() == 110 and audit.selected_implementation_groups == ["l2"]


def test_hipaa_required_and_addressable(root):
    loaded = services.import_library(
        StoredLibrary.objects.get(urn="urn:trioptix:risk:library:hipaa-security-rule")
    )
    nodes = RequirementNode.objects.filter(framework__library=loaded)
    risk_analysis = nodes.get(ref_id="164.308(a)(1)(ii)(A)")
    assert risk_analysis.name == "Risk analysis" and risk_analysis.importance == "mandatory"
    logoff = nodes.get(ref_id="164.312(a)(2)(iii)")
    assert logoff.name == "Automatic logoff" and logoff.importance == "recommended"
    assert "164.306(d)(3)" in logoff.annotation
    assert nodes.get(ref_id="164.308(a)(8)").assessable  # a standard without specifications


def test_every_bundled_library_imports_and_unloads(root):
    for urn in EXPECTED:
        library = services.import_library(StoredLibrary.objects.get(urn=urn))
        assert RequirementNode.objects.filter(framework__library=library).count() == EXPECTED[urn][1]
        services.unload(library)
    assert not LoadedLibrary.objects.filter(urn__in=EXPECTED).exists()
