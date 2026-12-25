"""R3-3 business impact analysis (docs/14 exit gate): tolerable downtime and gaps from fixtures."""

from __future__ import annotations

import io
from typing import Any

import pytest
from openpyxl import load_workbook

from conftest import grant
from core.models import Asset, Perimeter
from library import services
from library.models import RiskMatrix, StoredLibrary
from resilience import bia
from resilience.models import DEFAULT_TIME_POINTS, AssetAssessment, BusinessImpactAnalysis

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
BIA_URL = "/api/business-impact-analyses/"
ROW_URL = "/api/asset-assessments/"
H = 3600
D = 24 * H
POINTS = list(DEFAULT_TIME_POINTS)  # 1 h, 4 h, 1 day, 3 days, 1 week, 30 days

# Hand-computed: impacts on a 0-4 scale at the six default points, tolerance 3.
CASES = [
    ("reached at 1 day", {"3600": 1, "14400": 2, "86400": 3}, 3, (4 * H, "reached")),
    ("reached at the first point", {"3600": 3, "14400": 4}, 3, (0, "reached")),
    ("reached at 30 days", {str(p): 1 for p in POINTS[:-1]} | {str(30 * D): 4}, 3, (7 * D, "reached")),
    ("never reached", {"3600": 0, "86400": 2, str(30 * D): 2}, 3, (None, "not_reached")),
    ("a gap in the ratings is skipped", {"3600": 1, str(3 * D): 3}, 3, (H, "reached")),
    ("nothing rated", {}, 3, (None, "not_rated")),
    ("no tolerance", {"3600": 4}, None, (None, "no_tolerance")),
]


@pytest.mark.parametrize(("label", "impacts", "tolerance", "expected"), CASES, ids=[c[0] for c in CASES])
def test_tolerable_downtime_fixtures(
    label: str, impacts: dict[str, int], tolerance: Any, expected: Any
) -> None:
    assert bia.tolerable_downtime(impacts, POINTS, tolerance) == expected


def test_labels_and_point_checks() -> None:
    assert [bia.label(p) for p in POINTS] == ["1 h", "4 h", "1 day", "3 days", "1 week", "30 days"]
    assert bia.check_points([86400, 3600]) == [3600, 86400]
    for bad in ([], [3600, 3600], [30], ["3600"], [True], list(range(3600, 3600 * 22, 3600))):
        with pytest.raises(ValueError, match="time points"):
            bia.check_points(bad)
    with pytest.raises(ValueError, match="can't fall"):
        bia.check_impacts({"3600": 3, "86400": 2}, POINTS, 5)
    with pytest.raises(ValueError, match="between 0 and 4"):
        bia.check_impacts({"3600": 5}, POINTS, 5)
    assert bia.check_impacts({"3600": -1, "14400": 2}, POINTS, 5) == {"14400": 2}


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def matrix(root: Any) -> RiskMatrix:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    return RiskMatrix.objects.get()


@pytest.fixture
def perimeter(corp: Any) -> Perimeter:
    return Perimeter.objects.create(name="Office", folder=corp)


def _asset(corp: Any, name: str, kind: str = Asset.Type.PRIMARY, **objectives: int) -> Asset:
    dro = {"objectives": {k: {"value": v} for k, v in objectives.items()}}
    return Asset.objects.create(name=name, folder=corp, type=kind, disaster_recovery_objectives=dro)


def _analysis(client: Any, perimeter: Perimeter, matrix: RiskMatrix, **extra: Any) -> Any:
    response = client.post(
        BIA_URL,
        {"name": "BIA 2027", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk), **extra},
        format="json",
    )
    assert response.status_code == 201, response.json()
    return response.json()


def test_gaps_against_recovery_objectives(
    admin_client: Any, corp: Any, perimeter: Perimeter, matrix: RiskMatrix
) -> None:
    analysis = _analysis(admin_client, perimeter, matrix, tolerance=3)
    assert analysis["time_points"] == POINTS and analysis["folder"]["id"] == str(corp.pk)
    assert len(analysis["impact_scale"]) == 5
    # Tolerable downtime 4 h: an RTO of 8 h is a gap, an RPO of 1 h and an MTD of 4 h are not.
    erp = _asset(corp, "ERP", rto=8 * H, rpo=H, mtd=4 * H)
    created = admin_client.post(
        ROW_URL,
        {"bia": analysis["id"], "asset": str(erp.pk), "impacts": {"3600": 1, "14400": 2, "86400": 3}},
        format="json",
    )
    assert created.status_code == 201, created.json()
    row = created.json()
    assert row["tolerable_downtime"] == 4 * H and row["tolerance_state"] == "reached"
    assert row["objectives"] == [
        {"objective": "rto", "seconds": 8 * H, "gap": True},
        {"objective": "rpo", "seconds": H, "gap": False},
        {"objective": "mtd", "seconds": 4 * H, "gap": False},
    ]
    assert row["gap"] is True
    # Lowering the impacts moves the tolerable downtime past every objective: no gap left.
    patched = admin_client.patch(
        f"{ROW_URL}{row['id']}/", {"impacts": {"3600": 0, "14400": 1}}, format="json"
    )
    assert patched.status_code == 200
    assert patched.json()["tolerance_state"] == "not_reached" and patched.json()["gap"] is False


def test_checks_on_rows_and_analyses(
    admin_client: Any, corp: Any, perimeter: Perimeter, matrix: RiskMatrix
) -> None:
    analysis = _analysis(admin_client, perimeter, matrix, tolerance=2)
    server = _asset(corp, "Server", Asset.Type.SUPPORTING)
    crm = _asset(corp, "CRM")
    resp = admin_client.post(ROW_URL, {"bia": analysis["id"], "asset": str(server.pk)}, format="json")
    assert resp.status_code == 400 and resp.json() == {"asset": [bia.NOT_PRIMARY]}
    ok = admin_client.post(
        ROW_URL,
        {"bia": analysis["id"], "asset": str(crm.pk), "dependencies": [str(server.pk)]},
        format="json",
    )
    assert ok.status_code == 201
    again = admin_client.post(ROW_URL, {"bia": analysis["id"], "asset": str(crm.pk)}, format="json")
    assert again.json() == {"asset": [bia.ASSET_TAKEN]}
    bad = admin_client.patch(
        f"{ROW_URL}{ok.json()['id']}/", {"impacts": {"3600": 3, "86400": 1}}, format="json"
    )
    assert bad.status_code == 400 and "can't fall" in bad.json()["impacts"][0]
    # A time point that still carries a rating can't be taken away.
    admin_client.patch(f"{ROW_URL}{ok.json()['id']}/", {"impacts": {"86400": 1}}, format="json")
    drop = admin_client.patch(f"{BIA_URL}{analysis['id']}/", {"time_points": [3600, 14400]}, format="json")
    assert drop.status_code == 400 and "1 day" in drop.json()["time_points"][0]
    tol = admin_client.patch(f"{BIA_URL}{analysis['id']}/", {"tolerance": 9}, format="json")
    assert tol.status_code == 400
    assert admin_client.get(f"{BIA_URL}{analysis['id']}/").json()["assets_count"] == 1


def test_xlsx_report(admin_client: Any, corp: Any, perimeter: Perimeter, matrix: RiskMatrix) -> None:
    analysis = _analysis(admin_client, perimeter, matrix, tolerance=3)
    erp = _asset(corp, "ERP", rto=8 * H)
    admin_client.post(
        ROW_URL,
        {"bia": analysis["id"], "asset": str(erp.pk), "impacts": {"3600": 1, "14400": 2, "86400": 3}},
        format="json",
    )
    resp = admin_client.get(f"{BIA_URL}{analysis['id']}/export/xlsx/")
    assert resp.status_code == 200 and resp["Content-Disposition"].startswith(
        'attachment; filename="bia-bia-2027-'
    )
    book = load_workbook(io.BytesIO(resp.content))
    assert book.sheetnames == ["Summary", "Impact over time", "Objectives and gaps"]
    sheet = book["Impact over time"]
    assert [c.value for c in sheet[1]][1:3] == ["1 h", "4 h"]
    assert sheet["A2"].value == "ERP" and sheet["H2"].value == "4 h"
    gaps = [[c.value for c in r] for r in book["Objectives and gaps"].iter_rows(min_row=2)]
    assert gaps == [["ERP", "RTO", 8, 4, "Yes"]]


def test_roles(
    make_user: Any, client_for: Any, corp: Any, perimeter: Perimeter, matrix: RiskMatrix, make_domain: Any
) -> None:
    analyst, reader, outsider = make_user(), make_user(), make_user()
    grant(analyst, corp, "Analyst")
    grant(reader, corp, "Reader")
    grant(outsider, make_domain("Other"), "Analyst")
    analysis = _analysis(client_for(analyst), perimeter, matrix)
    crm = _asset(corp, "CRM")
    payload = {"bia": analysis["id"], "asset": str(crm.pk)}
    assert client_for(reader).post(ROW_URL, payload, format="json").status_code == 403
    assert client_for(reader).get(f"{BIA_URL}{analysis['id']}/").status_code == 200
    assert (
        client_for(reader).patch(f"{BIA_URL}{analysis['id']}/", {"tolerance": 1}, format="json").status_code
        == 403
    )
    assert client_for(outsider).get(f"{BIA_URL}{analysis['id']}/").status_code == 404
    assert client_for(outsider).get(BIA_URL).json()["count"] == 0
    assert client_for(analyst).post(ROW_URL, payload, format="json").status_code == 201
    assert AssetAssessment.objects.get().folder_id == corp.pk
    assert BusinessImpactAnalysis.objects.get().ref_id.startswith("BIA-")
