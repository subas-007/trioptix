"""AT-AST-* (FR-AST-01…05; Spec §6.7; LG-18 hierarchy, LG-19 DR objectives, inheritance)."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from core import assets
from core.models import Asset

pytestmark = pytest.mark.django_db

URL = "/api/assets/"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


def _post(client: Any, folder: Any, name: str, **extra: Any) -> Any:
    return client.post(URL, {"name": name, "folder": str(folder.pk), **extra}, format="json")


def _make(folder: Any, name: str, kind: str = "SP", parents: tuple[Asset, ...] = (), **extra: Any) -> Asset:
    asset = Asset.objects.create(name=name, folder=folder, type=kind, ref_id=f"AST-{name}", **extra)
    asset.parent_assets.set(parents)
    return asset


def _objectives(**values: int) -> dict[str, Any]:
    return {"objectives": {k: {"value": v, "is_enabled": True} for k, v in values.items()}}


# --- FR-AST-01 -------------------------------------------------------------------------------------


def test_create_numbers_and_unique_name(admin_client, corp):
    first = _post(admin_client, corp, "CRM", criticality=3)
    assert first.status_code == 201, first.json()
    assert first.json()["ref_id"] == "AST-1"
    assert first.json()["type"] == "PR"
    assert _post(admin_client, corp, "Laptop", type="SP").json()["ref_id"] == "AST-2"
    clash = _post(admin_client, corp, "crm")
    assert clash.status_code == 400
    assert clash.json() == {"name": [assets.NAME_TAKEN]}


def test_asset_must_live_in_a_domain(admin_client, root):
    response = _post(admin_client, root, "Root asset")
    assert response.status_code == 400 and "folder" in response.json()


def test_reference_link_must_be_http(admin_client, corp):
    response = _post(admin_client, corp, "CRM", reference_link="javascript:alert(1)")
    assert response.status_code == 400 and "reference_link" in response.json()


def test_criticality_range(admin_client, corp):
    assert _post(admin_client, corp, "CRM", criticality=5).status_code == 400
    assert _post(admin_client, corp, "CRM", criticality=4).status_code == 201


# --- LG-18 hierarchy -------------------------------------------------------------------------------


def test_primary_cannot_have_parents(admin_client, corp):
    parent = _make(corp, "Server")
    response = _post(admin_client, corp, "CRM", type="PR", parent_assets=[str(parent.pk)])
    assert response.status_code == 400
    assert response.json() == {"parent_assets": [assets.PRIMARY_NO_PARENTS]}


def test_turning_a_child_primary_needs_its_parents_cleared(admin_client, corp):
    parent = _make(corp, "CRM", "PR")
    child = _make(corp, "Server", parents=(parent,))
    refused = admin_client.patch(f"{URL}{child.pk}/", {"type": "PR"}, format="json")
    assert refused.status_code == 400 and refused.json()["parent_assets"] == [assets.PRIMARY_NO_PARENTS]
    ok = admin_client.patch(f"{URL}{child.pk}/", {"type": "PR", "parent_assets": []}, format="json")
    assert ok.status_code == 200 and ok.json()["parent_assets"] == []


def test_self_link_is_refused(admin_client, corp):
    asset = _make(corp, "Server")
    response = admin_client.patch(f"{URL}{asset.pk}/", {"parent_assets": [str(asset.pk)]}, format="json")
    assert response.status_code == 400
    assert response.json() == {"parent_assets": [assets.SELF_PARENT]}


@pytest.mark.parametrize("depth", [1, 2, 4])
def test_cycles_are_refused_at_any_depth(admin_client, corp, depth):
    top = _make(corp, "Top")
    chain = [top]
    for n in range(depth):
        chain.append(_make(corp, f"Level {n}", parents=(chain[-1],)))
    bottom = chain[-1]
    response = admin_client.patch(f"{URL}{top.pk}/", {"parent_assets": [str(bottom.pk)]}, format="json")
    assert response.status_code == 400
    assert response.json() == {"parent_assets": [assets.cycle_message([bottom.name])]}
    assert list(top.parent_assets.all()) == []


def test_diamond_is_not_a_cycle(admin_client, corp):
    crm = _make(corp, "CRM", "PR")
    app, db = _make(corp, "App", parents=(crm,)), _make(corp, "DB", parents=(crm,))
    server = _post(admin_client, corp, "Server", type="SP", parent_assets=[str(app.pk), str(db.pk)]).json()
    assert {p["str"] for p in server["parent_assets"]} == {"App", "DB"}
    detail = admin_client.get(f"{URL}{crm.pk}/").json()
    assert {c["str"] for c in detail["child_assets"]} == {"App", "DB"}


def test_replacing_parents_ignores_the_links_being_replaced(admin_client, corp):
    a, b = _make(corp, "A"), _make(corp, "B")
    child = _make(corp, "Child", parents=(a,))
    response = admin_client.patch(f"{URL}{child.pk}/", {"parent_assets": [str(b.pk)]}, format="json")
    assert response.status_code == 200
    assert [p["str"] for p in response.json()["parent_assets"]] == ["B"]


# --- FR-AST-03 objectives and inheritance ----------------------------------------------------------


def test_objectives_shape_is_checked(admin_client, corp):
    for bad in (
        {"objectives": {"confidentiality": {"value": 5}}},
        {"objectives": {"beauty": {"value": 1}}},
        {"objectives": {"integrity": {"value": True}}},
        {"objectives": {"integrity": {"value": 1, "is_enabled": "yes"}}},
        {"other": {}},
        [1, 2],
    ):
        response = _post(admin_client, corp, "CRM", security_objectives=bad)
        assert response.status_code == 400, bad
        assert response.json() == {"security_objectives": [assets.OBJECTIVES_SHAPE]}


def test_supporting_assets_cannot_hold_objectives(admin_client, corp):
    response = _post(admin_client, corp, "Server", type="SP", security_objectives=_objectives(integrity=2))
    assert response.status_code == 400
    assert response.json() == {"security_objectives": [assets.SUPPORTING_NO_OBJECTIVES]}


def test_supporting_inherits_the_max_over_primary_ancestors(admin_client, corp):
    crm = _make(corp, "CRM", "PR", security_objectives=_objectives(confidentiality=3, availability=1))
    payroll = _make(
        corp,
        "Payroll",
        "PR",
        security_objectives={
            "objectives": {
                "confidentiality": {"value": 4, "is_enabled": False},  # disabled: not inherited
                "availability": {"value": 2, "is_enabled": True},
                "integrity": {"value": 2, "is_enabled": True},
            }
        },
    )
    app = _make(corp, "App", parents=(crm,))
    server = _make(corp, "Server", parents=(app, payroll))
    lonely = _make(corp, "Lonely")

    by_name = {a["name"]: a for a in admin_client.get(URL).json()["results"]}
    assert by_name["CRM"]["effective_security_objectives"] == {"confidentiality": 3, "availability": 1}
    assert by_name["App"]["effective_security_objectives"] == {"confidentiality": 3, "availability": 1}
    assert by_name["Server"]["effective_security_objectives"] == {
        "confidentiality": 3,
        "integrity": 2,
        "availability": 2,
    }
    assert by_name["Lonely"]["effective_security_objectives"] == {}
    assert server.security_objectives == {} and lonely.pk


def test_primary_turned_supporting_drops_its_own_objectives(admin_client, corp):
    asset = _make(corp, "CRM", "PR", security_objectives=_objectives(integrity=3))
    response = admin_client.patch(f"{URL}{asset.pk}/", {"type": "SP"}, format="json")
    assert response.status_code == 200
    assert response.json()["security_objectives"] == {}


def test_objectives_are_normalised(admin_client, corp):
    body = _post(
        admin_client, corp, "CRM", security_objectives={"objectives": {"proof": {"value": 2}}}
    ).json()
    assert body["security_objectives"] == {"objectives": {"proof": {"value": 2, "is_enabled": True}}}


# --- LG-19 DR objectives ---------------------------------------------------------------------------


def _dro(rpo: int | None, rto: int | None, mtd: int | None) -> dict[str, Any]:
    values = {"rpo": rpo, "rto": rto, "mtd": mtd}
    return {"objectives": {k: {"value": v} for k, v in values.items() if v is not None}}


@pytest.mark.parametrize(
    ("rpo", "rto", "mtd", "ok"),
    [
        (3600, 7200, 86400, True),
        (7200, 3600, None, False),
        (None, 7200, 3600, False),
        (7200, None, 3600, False),
        (None, None, None, True),
        (3600, 3600, 3600, True),
    ],
)
def test_dr_objectives_truth_table(admin_client, corp, rpo, rto, mtd, ok):
    assert assets.dro_ok(rpo, rto, mtd) is ok
    response = _post(admin_client, corp, "CRM", disaster_recovery_objectives=_dro(rpo, rto, mtd))
    if ok:
        assert response.status_code == 201, response.json()
    else:
        assert response.status_code == 400
        assert response.json() == {"disaster_recovery_objectives": [assets.DRO_ORDER]}


@pytest.mark.parametrize(
    "bad",
    [
        {"objectives": {"rto": {"value": -1}}},
        {"objectives": {"rto": {"value": "1h"}}},
        {"objectives": {"rto": 3600}},
        {"objectives": {"wrt": {"value": 1}}},
    ],
)
def test_dr_objectives_shape(admin_client, corp, bad):
    response = _post(admin_client, corp, "CRM", disaster_recovery_objectives=bad)
    assert response.status_code == 400
    assert response.json() == {"disaster_recovery_objectives": [assets.DRO_SHAPE]}


# --- FR-AST-05 display scale -----------------------------------------------------------------------


def test_display_scale_setting_is_validated(admin_client):
    assert (
        admin_client.patch(
            "/api/settings/global/", {"value": {"security_objective_scale": "1-10"}}, format="json"
        ).status_code
        == 400
    )
    for scale in assets.DISPLAY_SCALES:
        response = admin_client.patch(
            "/api/settings/global/", {"value": {"security_objective_scale": scale}}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["value"]["security_objective_scale"] == scale


def test_every_scale_maps_all_five_stored_values():
    assert all(len(values) == assets.MAX_OBJECTIVE + 1 for values in assets.DISPLAY_SCALES.values())


# --- scope and roles -------------------------------------------------------------------------------


def test_parents_must_be_viewable(make_domain, make_user, client_for, corp):
    secret = _make(make_domain("Other"), "Secret", "PR")
    analyst = make_user("a@example.test")
    grant(analyst, corp, "Analyst")
    response = _post(client_for(analyst), corp, "Server", type="SP", parent_assets=[str(secret.pk)])
    assert response.status_code == 400
    assert response.json() == {"parent_assets": ["Object not found or not accessible."]}


def test_auditee_sees_no_assets(make_user, client_for, corp):
    _make(corp, "CRM", "PR")
    auditee = make_user("au@example.test")
    grant(auditee, corp, "Auditee")
    assert client_for(auditee).get(URL).json()["count"] == 0


def test_objective_values_follow_the_display_scale(admin_client):
    url = "/api/assets/security_objective_values/"
    assert [v["label"] for v in admin_client.get(url).json()] == ["1", "2", "3", "4", "4"]  # default 1-4
    admin_client.patch(
        "/api/settings/global/", {"value": {"security_objective_scale": "FIPS-199"}}, format="json"
    )
    body = admin_client.get(url).json()
    assert body[0] == {"value": 0, "label": "low"} and body[4] == {"value": 4, "label": "high"}
