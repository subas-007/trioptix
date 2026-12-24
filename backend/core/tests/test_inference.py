"""R2-5: inferring an audit's results from another audit through mapping sets."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from conftest import grant
from core.compliance import create_audit
from core.inference import combine
from core.models import ComplianceAssessment, Perimeter, RequirementAssessment
from library import services
from library.models import Framework

pytestmark = pytest.mark.django_db


def _lib(key: str, nodes: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "urn": f"urn:t:risk:library:{key}",
        "locale": "en",
        "ref_id": key.upper(),
        "name": f"Library {key}",
        "version": 1,
        "copyright": "CC0",
        "provider": "Tests",
        "objects": {
            "framework": {
                "urn": f"urn:t:risk:framework:{key}",
                "name": f"Framework {key}",
                "requirement_nodes": [
                    {
                        "urn": f"urn:t:risk:req_node:{key}:{n}",
                        "assessable": True,
                        "ref_id": n.upper(),
                        "name": n,
                    }
                    for n in nodes
                ],
            }
        },
        **extra,
    }


def _a(n: str) -> str:
    return f"urn:t:risk:req_node:a:{n}"


def _b(n: str) -> str:
    return f"urn:t:risk:req_node:b:{n}"


RULES = [
    (_a("a1"), _b("b1"), "equal"),
    (_a("a2"), _b("b2"), "subset"),
    (_a("a3"), _b("b3"), "superset"),
    (_a("a4"), _b("b3"), "superset"),
    (_a("a4"), _b("b4"), "not_related"),
]


def _load(doc: dict[str, Any]) -> None:
    services.import_library(services.store(yaml.safe_dump(doc, sort_keys=False).encode("utf-8")))


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def frameworks(db: Any) -> tuple[Framework, Framework]:
    _load(_lib("a", ["a1", "a2", "a3", "a4"]))
    mapping = {
        "urn": "urn:t:risk:req_mapping_set:a-b",
        "name": "A to B",
        "source_framework_urn": "urn:t:risk:framework:a",
        "target_framework_urn": "urn:t:risk:framework:b",
        "mapping_rules": [
            {"source_requirement_urn": s, "target_requirement_urn": t, "relationship": r} for s, t, r in RULES
        ],
    }
    doc = _lib("b", ["b1", "b2", "b3", "b4"], dependencies=["urn:t:risk:library:a"])
    doc["objects"]["requirement_mapping_sets"] = [mapping]
    _load(doc)
    return Framework.objects.get(urn="urn:t:risk:framework:a"), Framework.objects.get(
        urn="urn:t:risk:framework:b"
    )


def _audit(corp: Any, framework: Framework, name: str) -> ComplianceAssessment:
    perimeter, _ = Perimeter.objects.get_or_create(name="Site", folder=corp)
    return create_audit({"name": name, "perimeter": perimeter, "framework": framework})


def _set(audit: ComplianceAssessment, results: dict[str, str]) -> None:
    for urn, result in results.items():
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__urn=urn).update(
            result=result, observation="by hand"
        )


def _ra(audit: ComplianceAssessment, urn: str) -> RequirementAssessment:
    return RequirementAssessment.objects.get(compliance_assessment=audit, requirement__urn=urn)


def _infer(client: Any, target: ComplianceAssessment, source: ComplianceAssessment, dry: bool = False) -> Any:
    return client.post(
        f"/api/compliance-assessments/{target.pk}/infer/",
        {"source": str(source.pk), "dry_run": dry},
        format="json",
    )


@pytest.mark.parametrize(
    ("full", "partial", "result"),
    [
        (["compliant", "compliant"], [], "compliant"),
        (["compliant", "not_applicable"], [], "compliant"),
        (["not_applicable"], [], "not_applicable"),
        (["non_compliant"], ["compliant"], "non_compliant"),
        (["compliant", "non_compliant"], [], "partially_compliant"),
        ([], ["compliant"], "partially_compliant"),
        ([], ["non_compliant"], None),
        ([], [], None),
    ],
)
def test_combine(full: list[str], partial: list[str], result: str | None) -> None:
    assert combine(full, partial) == result


def test_infer_forward_preview_then_apply(admin_client, corp, frameworks):
    fa, fb = frameworks
    source, target = _audit(corp, fa, "Source"), _audit(corp, fb, "Target")
    _set(
        source,
        {_a("a1"): "compliant", _a("a2"): "compliant", _a("a3"): "compliant", _a("a4"): "non_compliant"},
    )
    _set(target, {_b("b1"): "non_compliant"})  # set by hand: never overwritten

    sources = admin_client.get(f"/api/compliance-assessments/{target.pk}/infer-sources/").json()
    assert [(s["str"], s["mapping_sets"]) for s in sources] == [("Source", ["A to B"])]

    dry = _infer(admin_client, target, source, dry=True)
    assert dry.status_code == 200, dry.content
    preview = dry.json()
    assert preview["applied"] is False and preview["kept_manual"] == 1
    assert [(c["ref_id"], c["from"], c["to"]) for c in preview["changes"]] == [
        ("B2", "not_assessed", "partially_compliant"),
        ("B3", "not_assessed", "partially_compliant"),
    ]
    assert _ra(target, _b("b2")).result == "not_assessed"  # nothing written yet

    done = _infer(admin_client, target, source).json()
    assert done["applied"] is True and done["changes"] == preview["changes"]
    b1, b2, b4 = _ra(target, _b("b1")), _ra(target, _b("b2")), _ra(target, _b("b4"))
    assert (b1.result, b1.inferred_from_id) == ("non_compliant", None)
    assert (b2.result, b2.inferred_from_id) == ("partially_compliant", source.pk)
    assert b4.result == "not_assessed"  # not_related
    tree = admin_client.get(f"/api/compliance-assessments/{target.pk}/tree/").json()
    marks = {c["ref_id"]: c["assessment"]["inferred"] for c in tree["children"]}
    assert marks == {"B1": False, "B2": True, "B3": True, "B4": False}
    body = admin_client.get(f"/api/requirement-assessments/{b2.pk}/").json()
    assert body["inferred_from"] == str(source.pk) and body["inferred_from_str"] == "Source"

    # A change in the source flows again into inferred results only.
    _set(source, {_a("a4"): "compliant"})
    again = _infer(admin_client, target, source).json()
    assert [(c["ref_id"], c["to"]) for c in again["changes"]] == [("B3", "compliant")]

    # Setting the result by hand makes it manual: the mark goes, and inference leaves it alone.
    resp = admin_client.patch(
        f"/api/requirement-assessments/{b2.pk}/", {"result": "compliant"}, format="json"
    )
    assert resp.status_code == 200 and resp.json()["inferred_from"] is None
    _set(source, {_a("a2"): "non_compliant"})
    _infer(admin_client, target, source)
    assert _ra(target, _b("b2")).result == "compliant"


def test_infer_reverse_and_same_framework(admin_client, corp, frameworks):
    fa, fb = frameworks
    b_audit, a_audit = _audit(corp, fb, "B audit"), _audit(corp, fa, "A audit")
    _set(b_audit, {_b("b1"): "compliant", _b("b2"): "compliant", _b("b3"): "not_applicable"})
    changes = _infer(admin_client, a_audit, b_audit).json()["changes"]
    # Read in reverse: a2 ⊂ b2 becomes full cover; a3 ⊃ b3 becomes partial (N/A gives nothing).
    assert [(c["ref_id"], c["to"]) for c in changes] == [("A1", "compliant"), ("A2", "compliant")]

    copy = _audit(corp, fb, "B audit, next year")
    changes = _infer(admin_client, copy, b_audit).json()["changes"]
    assert [(c["ref_id"], c["to"]) for c in changes] == [
        ("B1", "compliant"),
        ("B2", "compliant"),
        ("B3", "not_applicable"),
    ]
    assert _ra(copy, _b("b3")).observation == "Inferred as not applicable from B audit."


def test_infer_refusals(admin_client, corp, frameworks, make_user, client_for, make_domain):
    fa, fb = frameworks
    source, target = _audit(corp, fa, "Source"), _audit(corp, fb, "Target")
    assert _infer(admin_client, target, target).status_code == 400
    _load(_lib("c", ["c1"]))
    lonely = _audit(corp, Framework.objects.get(urn="urn:t:risk:framework:c"), "Lonely")
    resp = _infer(admin_client, lonely, source)
    assert resp.status_code == 400 and "No mapping set" in resp.json()["source"][0]

    reader = make_user()
    grant(reader, corp, "Reader")
    assert _infer(client_for(reader), target, source).status_code == 403
    outsider = make_user()
    grant(outsider, make_domain("Other"), "Analyst")
    assert _infer(client_for(outsider), target, source).status_code == 404
    # Analyst on the target only: the source is not visible.
    split = make_user()
    other = make_domain("Split")
    grant(split, other, "Analyst")
    hidden_target = _audit(other, fb, "Hidden target")
    assert _infer(client_for(split), hidden_target, source).status_code == 400

    target.is_locked = True
    target.save()
    assert _infer(admin_client, target, source).status_code == 403
