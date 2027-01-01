"""AT-RSK-* (FR-RSK-01…07; Spec §6.7, §7.8, §7.10; LG-20)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import pytest

from conftest import grant
from core import risk
from core.models import AppliedControl, Asset, Perimeter, RiskAssessment, RiskScenario
from core.vulnerability_views import CVE_FORMAT, REFERENCES_SHAPE
from library import services
from library.models import RiskMatrix, StoredLibrary, Threat

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
RA_URL = "/api/risk-assessments/"
RS_URL = "/api/risk-scenarios/"
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "risk_lg20.json").read_text(encoding="utf-8"))
VALID_ROWS = [r for r in FIXTURE["rows"] if r.get("valid", True)]
INVALID_ROWS = [r for r in FIXTURE["rows"] if not r.get("valid", True)]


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


@pytest.fixture
def assessment(admin_client: Any, perimeter: Perimeter, matrix: RiskMatrix) -> RiskAssessment:
    response = admin_client.post(
        RA_URL,
        {"name": "Risks 2027", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)},
        format="json",
    )
    assert response.status_code == 201, response.json()
    return RiskAssessment.objects.get(pk=response.json()["id"])


def _scenario(client: Any, assessment: RiskAssessment, name: str = "Ransomware", **extra: Any) -> Any:
    return client.post(RS_URL, {"name": name, "risk_assessment": str(assessment.pk), **extra}, format="json")


def test_fixture_matrix_is_the_demo_matrix(matrix):
    assert matrix.json_definition["grid"] == FIXTURE["definition"]["grid"]
    assert len(FIXTURE["rows"]) == 30


# --- FR-RSK-01 -------------------------------------------------------------------------------------


def test_assessment_numbers_folder_and_counts(admin_client, assessment, corp):
    detail = admin_client.get(f"{RA_URL}{assessment.pk}/").json()
    assert detail["ref_id"] == "RA-1"
    assert detail["folder"]["id"] == str(corp.pk)
    assert detail["scenarios_count"] == 0
    assert detail["permissions"] == {
        "change": True,
        "delete": True,
        "lock": True,
        "unlock": False,
        "add_scenario": True,
    }


def test_matrix_is_immutable(admin_client, assessment, root):
    other = RiskMatrix.objects.create(
        name="Other", folder=root, urn="urn:t:risk:matrix:other", json_definition=FIXTURE["definition"]
    )
    response = admin_client.patch(f"{RA_URL}{assessment.pk}/", {"risk_matrix": str(other.pk)}, format="json")
    assert response.status_code == 400
    assert response.json() == {"risk_matrix": [risk.MATRIX_IMMUTABLE]}
    same = admin_client.patch(
        f"{RA_URL}{assessment.pk}/", {"risk_matrix": str(assessment.risk_matrix_id)}, format="json"
    )
    assert same.status_code == 200


def test_disabled_matrix_is_refused(admin_client, perimeter, matrix):
    matrix.is_enabled = False
    matrix.save()
    response = admin_client.post(
        RA_URL, {"name": "X", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)}, format="json"
    )
    assert response.status_code == 400
    assert response.json() == {"risk_matrix": [risk.MATRIX_DISABLED]}


@pytest.mark.parametrize(("tolerance", "ok"), [(0, True), (3, True), (4, False), (-1, False), (None, True)])
def test_risk_tolerance_range(admin_client, assessment, tolerance, ok):
    response = admin_client.patch(f"{RA_URL}{assessment.pk}/", {"risk_tolerance": tolerance}, format="json")
    assert response.status_code == (200 if ok else 400)
    if not ok:
        assert response.json() == {"risk_tolerance": [risk.tolerance_out_of_range(4)]}


def test_name_version_unique_per_perimeter(admin_client, assessment, perimeter, matrix):
    response = admin_client.post(
        RA_URL,
        {"name": "Risks 2027", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)},
        format="json",
    )
    assert response.status_code == 400
    assert response.json() == {"name": [risk.NAME_VERSION_TAKEN]}


def test_unloading_the_library_is_blocked_while_used(assessment):
    from library.models import LoadedLibrary
    from library.services import LibraryError

    with pytest.raises(LibraryError):
        services.unload(LoadedLibrary.objects.get(urn=DEMO_URN))


# --- LG-20 levels: the 30-row truth table ----------------------------------------------------------


@pytest.mark.parametrize("row", VALID_ROWS, ids=lambda r: f"p{r['p']}-i{r['i']}")
def test_level_cells(admin_client, assessment, row):
    p, i = row["p"], row["i"]
    body = _scenario(
        admin_client,
        assessment,
        inherent_proba=p,
        inherent_impact=i,
        current_proba=p,
        current_impact=i,
        residual_proba=p,
        residual_impact=i,
    ).json()
    assert body["inherent_level"] == body["current_level"] == body["residual_level"] == row["level"]
    names = {r["id"]: r["name"] for r in FIXTURE["definition"]["risk"]}
    expected = None if row["level"] == -1 else names[row["level"]]
    assert (body["risk_levels"]["current"] or {}).get("name") == expected
    assert risk.level(FIXTURE["definition"], p, i) == row["level"]


@pytest.mark.parametrize("row", INVALID_ROWS, ids=lambda r: f"p{r['p']}-i{r['i']}")
def test_out_of_range_is_400(admin_client, assessment, row):
    response = _scenario(admin_client, assessment, current_proba=row["p"], current_impact=row["i"])
    assert response.status_code == 400
    body = response.json()
    if not -1 <= row["p"] <= 4:
        assert body["current_proba"] == [risk.out_of_range("probability", 5)]
    if not -1 <= row["i"] <= 4:
        assert body["current_impact"] == [risk.out_of_range("impact", 5)]
    assert RiskScenario.objects.count() == 0


def test_levels_follow_every_save(assessment):
    scenario = RiskScenario.objects.create(
        risk_assessment=assessment, folder=assessment.folder, name="S", current_proba=4, current_impact=4
    )
    assert scenario.current_level == 3
    scenario.current_impact = 0
    scenario.save(update_fields=["current_impact"])
    scenario.refresh_from_db()
    assert scenario.current_level == 1


def test_bulk_path_recomputes(assessment):
    scenario = RiskScenario.objects.create(risk_assessment=assessment, folder=assessment.folder, name="S")
    RiskScenario.objects.filter(pk=scenario.pk).update(residual_proba=2, residual_impact=3, residual_level=-1)
    assert risk.recompute(RiskScenario.objects.filter(pk=scenario.pk)) == 1
    scenario.refresh_from_db()
    assert scenario.residual_level == 2


def test_levels_are_read_only(admin_client, assessment):
    body = _scenario(admin_client, assessment, current_level=3).json()
    assert body["current_level"] == -1


# --- LG-20 warning ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "residual", "warned"),
    [((1, 1), (4, 4), True), ((4, 4), (1, 1), False), ((2, 2), (2, 2), False), ((-1, 0), (4, 4), False)],
)
def test_residual_above_current_warns_without_blocking(admin_client, assessment, current, residual, warned):
    response = _scenario(
        admin_client,
        assessment,
        current_proba=current[0],
        current_impact=current[1],
        residual_proba=residual[0],
        residual_impact=residual[1],
    )
    assert response.status_code == 201
    assert response.json()["warnings"] == ([risk.RESIDUAL_ABOVE_CURRENT] if warned else [])


# --- scenarios: links, immutability, lock ----------------------------------------------------------


def test_scenario_links_and_folder(admin_client, assessment, corp, matrix):
    asset = Asset.objects.create(name="CRM", folder=corp, ref_id="AST-1")
    threat = Threat.objects.first()
    control = AppliedControl.objects.create(name="Backups", folder=corp, ref_id="AC-1")
    body = _scenario(
        admin_client,
        assessment,
        assets=[str(asset.pk)],
        threats=[str(threat.pk)],
        existing_applied_controls=[str(control.pk)],
        qualifications=["legal", "confidentiality", "legal"],
        treatment="mitigate",
    ).json()
    assert body["ref_id"] == "R-1"
    assert body["folder"]["id"] == str(corp.pk)
    assert [a["str"] for a in body["assets"]] == ["CRM"]
    assert body["qualifications"] == ["confidentiality", "legal"]
    assert body["existing_applied_controls"][0]["id"] == str(control.pk)
    assert _scenario(admin_client, assessment, name="ransomware").json() == {
        "name": [risk.SCENARIO_NAME_TAKEN]
    }


def test_scenarios_filter_by_control_in_either_list(admin_client, assessment, corp):
    """A control's detail page lists every scenario it treats, existing or additional (UAT-CTL-06)."""
    control = AppliedControl.objects.create(name="MFA", folder=corp, ref_id="AC-1")
    other = AppliedControl.objects.create(name="Backups", folder=corp, ref_id="AC-2")
    _scenario(admin_client, assessment, name="Phishing", existing_applied_controls=[str(control.pk)])
    _scenario(
        admin_client,
        assessment,
        name="Account takeover",
        existing_applied_controls=[str(control.pk)],
        applied_controls=[str(control.pk)],
    )
    _scenario(admin_client, assessment, name="Stolen laptop", applied_controls=[str(control.pk)])
    _scenario(admin_client, assessment, name="Ransomware", existing_applied_controls=[str(other.pk)])
    rows = admin_client.get(RS_URL, {"control": str(control.pk)}).json()["results"]
    assert sorted(r["name"] for r in rows) == ["Account takeover", "Phishing", "Stolen laptop"]


def test_scenarios_filter_by_heatmap_cell(admin_client, assessment, matrix):
    """The dashboard's heatmap opens one cell: its matrix, current probability and impact."""
    _scenario(admin_client, assessment, name="Ransomware", current_proba=4, current_impact=4)
    _scenario(admin_client, assessment, name="Phishing", current_proba=4, current_impact=3)
    _scenario(admin_client, assessment, name="Unrated")
    names = lambda cell: sorted(r["name"] for r in admin_client.get(RS_URL, {"cell": cell}).json()["results"])  # noqa: E731
    assert names(f"{matrix.pk}:4:4") == ["Ransomware"]
    assert names(f"{matrix.pk}:0:0") == []
    # Another matrix's cell, or a malformed value, matches nothing rather than everything.
    assert names("00000000-0000-0000-0000-000000000000:4:4") == []
    assert names("not-a-matrix:4:4") == [] and names(f"{matrix.pk}:x:4") == []


def test_scenario_cannot_move_assessment(admin_client, assessment, perimeter, matrix):
    other = RiskAssessment.objects.create(
        name="Other", perimeter=perimeter, folder=perimeter.folder, risk_matrix=matrix, ref_id="RA-9"
    )
    scenario_id = _scenario(admin_client, assessment).json()["id"]
    response = admin_client.patch(
        f"{RS_URL}{scenario_id}/", {"risk_assessment": str(other.pk)}, format="json"
    )
    assert response.status_code == 400
    assert response.json() == {"risk_assessment": [risk.ASSESSMENT_IMMUTABLE]}


def test_lock_makes_scenarios_read_only(admin_client, assessment):
    scenario_id = _scenario(admin_client, assessment).json()["id"]
    assert admin_client.post(f"{RA_URL}{assessment.pk}/lock/").status_code == 200
    assert admin_client.post(f"{RA_URL}{assessment.pk}/lock/").status_code == 409
    for response in (
        admin_client.patch(f"{RS_URL}{scenario_id}/", {"description": "x"}, format="json"),
        admin_client.delete(f"{RS_URL}{scenario_id}/"),
        _scenario(admin_client, assessment, name="New"),
        admin_client.post(f"{RS_URL}{scenario_id}/create-applied-control/", {"name": "C"}, format="json"),
        admin_client.patch(f"{RA_URL}{assessment.pk}/", {"description": "x"}, format="json"),
    ):
        assert response.status_code == 403
        assert response.json() == {"detail": risk.LOCKED}
    detail = admin_client.get(f"{RS_URL}{scenario_id}/").json()
    assert detail["permissions"]["change"] is False and detail["permissions"]["create_control"] is False
    assert admin_client.post(f"{RA_URL}{assessment.pk}/unlock/").status_code == 200
    assert (
        admin_client.patch(f"{RS_URL}{scenario_id}/", {"description": "x"}, format="json").status_code == 200
    )


def test_moving_the_assessment_moves_its_scenarios(admin_client, assessment, make_domain, matrix):
    _scenario(admin_client, assessment)
    elsewhere = Perimeter.objects.create(name="Cloud", folder=make_domain("Cloud"))
    response = admin_client.patch(
        f"{RA_URL}{assessment.pk}/", {"perimeter": str(elsewhere.pk)}, format="json"
    )
    assert response.status_code == 200
    assert set(RiskScenario.objects.values_list("folder_id", flat=True)) == {elsewhere.folder_id}


# --- FR-RSK-05 matrix and CSV ----------------------------------------------------------------------


def test_matrix_endpoint_places_scenarios(admin_client, assessment):
    a = _scenario(
        admin_client, assessment, "A", current_proba=4, current_impact=4, residual_proba=1, residual_impact=1
    )
    b = _scenario(admin_client, assessment, "B", current_proba=4, current_impact=4)
    a_id, b_id = a.json()["id"], b.json()["id"]
    body = admin_client.get(f"{RA_URL}{assessment.pk}/matrix/").json()
    assert len(body["cells"]) == 25
    cell = {(c["probability"], c["impact"]): c for c in body["cells"]}
    assert set(cell[(4, 4)]["current"]) == {a_id, b_id} and cell[(4, 4)]["level"] == 3
    assert cell[(1, 1)]["residual"] == [a_id]
    assert body["unrated"] == {"current": [], "residual": [b_id]}
    assert body["definition"]["grid"] == FIXTURE["definition"]["grid"]


def test_scenario_csv(admin_client, assessment):
    _scenario(admin_client, assessment, "=cmd", current_proba=2, current_impact=3, treatment="accept")
    response = admin_client.get(f"{RA_URL}{assessment.pk}/export/csv/")
    assert response.status_code == 200
    assert 'filename="risks-risks-2027-' in response["Content-Disposition"]
    text = b"".join(response.streaming_content).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert list(rows[0]) == list(risk.SCENARIO_CSV_HEADER)
    assert rows[0]["name"] == "'=cmd"
    assert rows[0]["current_probability"] == "Possible" and rows[0]["current_impact"] == "Major"
    assert rows[0]["current_level"] == "High" and rows[0]["inherent_level"] == ""
    assert rows[0]["treatment"] == "Accept"


# --- FR-RSK-06 gap → control -----------------------------------------------------------------------


def test_scenario_gap_to_control(admin_client, assessment, corp):
    scenario_id = _scenario(admin_client, assessment).json()["id"]
    response = admin_client.post(
        f"{RS_URL}{scenario_id}/create-applied-control/", {"name": "EDR", "priority": 1}, format="json"
    )
    assert response.status_code == 201, response.json()
    assert response.json()["status"] == "to_do" and response.json()["folder"]["id"] == str(corp.pk)
    scenario = admin_client.get(f"{RS_URL}{scenario_id}/").json()
    assert [c["str"] for c in scenario["applied_controls"]] == ["EDR"]
    assert scenario["existing_applied_controls"] == []


def test_gap_control_needs_add_appliedcontrol(make_user, client_for, assessment, corp):
    approver = make_user("ap@example.test")
    grant(approver, corp, "Approver")
    scenario = RiskScenario.objects.create(risk_assessment=assessment, folder=corp, name="S")
    response = client_for(approver).post(
        f"{RS_URL}{scenario.pk}/create-applied-control/", {"name": "EDR"}, format="json"
    )
    assert response.status_code == 403


# --- FR-RSK-07 vulnerabilities ---------------------------------------------------------------------

VULN_URL = "/api/vulnerabilities/"


def test_vulnerability_crud_and_references(admin_client, corp):
    asset = Asset.objects.create(name="CRM", folder=corp, ref_id="AST-1")
    response = admin_client.post(
        VULN_URL,
        {
            "name": "Old TLS",
            "folder": str(corp.pk),
            "severity": 2,
            "status": "exploitable",
            "assets": [str(asset.pk)],
            "references": [
                {
                    "ref_id": "cve-2026-12345",
                    "is_cve": True,
                    "is_kev": True,
                    "reference_link": "https://x.test/1",
                },
                {"ref_id": "VENDOR-7"},
            ],
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["ref_id"] == "VUL-1"
    assert body["references"] == [
        {"ref_id": "CVE-2026-12345", "reference_link": "https://x.test/1", "is_cve": True, "is_kev": True},
        {"ref_id": "VENDOR-7", "reference_link": "", "is_cve": False, "is_kev": False},
    ]
    assert admin_client.get(f"{VULN_URL}severity/").json()[0] == {"value": -1, "label": "Undefined"}


@pytest.mark.parametrize(
    ("references", "error"),
    [
        ([{"ref_id": "X", "is_cve": True}], CVE_FORMAT),
        ([{"is_cve": False}], REFERENCES_SHAPE),
        ({"ref_id": "X"}, REFERENCES_SHAPE),
        ([{"ref_id": "X", "extra": 1}], REFERENCES_SHAPE),
        ([{"ref_id": "X", "is_kev": "yes"}], REFERENCES_SHAPE),
    ],
)
def test_vulnerability_references_are_checked(admin_client, corp, references, error):
    response = admin_client.post(
        VULN_URL, {"name": "V", "folder": str(corp.pk), "references": references}, format="json"
    )
    assert response.status_code == 400
    assert response.json() == {"references": [error]}


def test_vulnerability_reference_link_must_be_http(admin_client, corp):
    response = admin_client.post(
        VULN_URL,
        {
            "name": "V",
            "folder": str(corp.pk),
            "references": [{"ref_id": "X", "reference_link": "file:///etc"}],
        },
        format="json",
    )
    assert response.status_code == 400


def test_scenario_links_a_vulnerability(admin_client, assessment, corp):
    vuln = admin_client.post(VULN_URL, {"name": "Old TLS", "folder": str(corp.pk)}, format="json").json()
    body = _scenario(admin_client, assessment, vulnerabilities=[vuln["id"]]).json()
    assert [v["str"] for v in body["vulnerabilities"]] == ["Old TLS"]


# --- roles -----------------------------------------------------------------------------------------


def test_reader_reads_and_auditee_sees_nothing(make_user, client_for, assessment, corp):
    RiskScenario.objects.create(risk_assessment=assessment, folder=corp, name="S")
    reader, auditee = make_user("r@example.test"), make_user("au@example.test")
    grant(reader, corp, "Reader")
    grant(auditee, corp, "Auditee")
    assert client_for(reader).get(RS_URL).json()["count"] == 1
    assert (
        client_for(reader).patch(f"{RA_URL}{assessment.pk}/", {"description": "x"}, format="json").status_code
        == 403
    )
    assert client_for(auditee).get(RS_URL).json()["count"] == 0
    assert client_for(auditee).get(f"{RA_URL}{assessment.pk}/matrix/").status_code == 404


def test_scenario_in_a_hidden_assessment_is_refused(make_user, client_for, assessment, make_domain):
    analyst = make_user("an@example.test")
    grant(analyst, make_domain("Mine"), "Analyst")
    response = _scenario(client_for(analyst), assessment)
    assert response.status_code == 400
    assert response.json() == {"risk_assessment": ["Object not found or not accessible."]}
