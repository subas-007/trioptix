"""R3-3 EBIOS RM studies (docs/14 exit gate): workshop 5 makes the study's risk scenarios."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from conftest import grant
from core.models import AppliedControl, Asset, Perimeter, RiskAssessment, RiskScenario
from ebios import treatment
from ebios.models import OperationalScenario, RoTo, Stakeholder
from library import services
from library.models import RiskMatrix, StoredLibrary, Threat

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
API = "/api"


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


def _post(client: Any, path: str, payload: dict[str, Any], status: int = 201) -> dict[str, Any]:
    response = client.post(f"{API}/{path}/", payload, format="json")
    assert response.status_code == status, response.json()
    body: dict[str, Any] = response.json()
    return body


@pytest.fixture
def study(admin_client: Any, perimeter: Perimeter, matrix: RiskMatrix) -> dict[str, Any]:
    return _post(
        admin_client,
        "ebios-studies",
        {"name": "Payments 2027", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)},
    )


def test_ratings() -> None:
    roto = RoTo(motivation=4, resources=3, activity=1)
    assert roto.pertinence == 3  # 8 / 3 rounded up
    assert RoTo(motivation=1, resources=1, activity=1).pertinence == 1
    sh = Stakeholder(dependency=3, penetration=4, maturity=2, trust=3)
    assert sh.threat_level == Decimal("2.00")
    assert Stakeholder(dependency=1, penetration=1, maturity=3, trust=3).threat_level == Decimal("0.11")


def test_workshops_to_risk_scenarios(
    admin_client: Any, corp: Any, study: dict[str, Any], matrix: RiskMatrix
) -> None:
    sid = study["id"]
    assert study["folder"]["id"] == str(corp.pk) and len(study["scales"]["impact"]) == 5
    payments = Asset.objects.create(name="Payments", folder=corp, type=Asset.Type.PRIMARY)
    gateway = Asset.objects.create(name="Gateway", folder=corp, type=Asset.Type.SUPPORTING)
    threat = Threat.objects.first()
    control = AppliedControl.objects.create(name="MFA", folder=corp)
    # Workshop 1: two feared events, the worse one (severity 3) not selected.
    leak = _post(
        admin_client,
        "feared-events",
        {
            "study": sid,
            "name": "Card data leak",
            "gravity": 2,
            "assets": [str(payments.pk)],
            "qualifications": ["confidentiality"],
        },
    )
    _post(admin_client, "feared-events", {"study": sid, "name": "Halt", "gravity": 3, "is_selected": False})
    # Workshop 2 and 3.
    roto = _post(
        admin_client,
        "ro-to",
        {
            "study": sid,
            "name": "Steal card data",
            "risk_origin": "organised_crime",
            "motivation": 4,
            "resources": 3,
            "activity": 2,
            "feared_events": [leak["id"]],
        },
    )
    assert roto["pertinence"] == 3
    provider = _post(
        admin_client,
        "stakeholders",
        {
            "study": sid,
            "name": "Hosting provider",
            "dependency": 4,
            "penetration": 3,
            "maturity": 2,
            "trust": 2,
        },
    )
    assert provider["threat_level"] == "3.00"
    halt = admin_client.get(f"{API}/feared-events/?study={sid}").json()
    halt_id = next(r["id"] for r in halt["results"] if r["name"] == "Halt")
    strategic = _post(
        admin_client,
        "strategic-scenarios",
        {
            "study": sid,
            "name": "Through the host",
            "ro_to": roto["id"],
            "feared_events": [leak["id"], halt_id],
            "stakeholders": [provider["id"]],
        },
    )
    assert strategic["gravity"] == 2  # the unselected severity 3 does not count
    # Workshop 4: one selected operational scenario, one not.
    op = _post(
        admin_client,
        "operational-scenarios",
        {
            "study": sid,
            "name": "Stolen admin session",
            "strategic_scenario": strategic["id"],
            "likelihood": 3,
            "assets": [str(gateway.pk)],
            "threats": [str(threat.pk)] if threat else [],
            "applied_controls": [str(control.pk)],
        },
    )
    assert op["gravity"] == 2 and op["risk_level"]["id"] == matrix.json_definition["grid"][3][2]
    _post(
        admin_client,
        "operational-scenarios",
        {"study": sid, "name": "Skip me", "strategic_scenario": strategic["id"], "is_selected": False},
    )

    # Workshop 5.
    result = _post(admin_client, f"ebios-studies/{sid}/risk-assessment", {}, status=200)
    assert result["created"] == 1 and result["updated"] == 0
    ra = RiskAssessment.objects.get(pk=result["risk_assessment"]["id"])
    assert str(ra.perimeter_id) == study["perimeter"]["id"]
    assert ra.risk_matrix_id == matrix.pk and ra.folder_id == corp.pk
    scenario = RiskScenario.objects.get(risk_assessment=ra)
    assert (scenario.current_proba, scenario.current_impact) == (3, 2)
    assert scenario.current_level == matrix.json_definition["grid"][3][2]
    assert set(scenario.assets.all()) == {payments, gateway}
    assert list(scenario.existing_applied_controls.all()) == [control]
    assert scenario.qualifications == ["confidentiality"]
    assert OperationalScenario.objects.get(pk=op["id"]).risk_scenario_id == scenario.pk
    assert admin_client.get(f"{API}/ebios-studies/{sid}/").json()["risk_assessment"]["id"] == str(ra.pk)

    # Changing the study's ratings and running again updates the same scenario.
    admin_client.patch(f"{API}/operational-scenarios/{op['id']}/", {"likelihood": 1}, format="json")
    admin_client.patch(f"{API}/feared-events/{halt_id}/", {"is_selected": True}, format="json")
    again = _post(admin_client, f"ebios-studies/{sid}/risk-assessment", {}, status=200)
    assert (again["created"], again["updated"]) == (0, 1)
    scenario.refresh_from_db()
    assert (scenario.current_proba, scenario.current_impact) == (1, 3)
    assert RiskScenario.objects.filter(risk_assessment=ra).count() == 1


def test_checks(
    admin_client: Any, perimeter: Perimeter, matrix: RiskMatrix, study: dict[str, Any], corp: Any
) -> None:
    other = _post(
        admin_client,
        "ebios-studies",
        {"name": "Other", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)},
    )
    foreign = _post(admin_client, "feared-events", {"study": other["id"], "name": "Elsewhere"})
    resp = admin_client.post(
        f"{API}/ro-to/",
        {"study": study["id"], "name": "X", "risk_origin": "activist", "feared_events": [foreign["id"]]},
        format="json",
    )
    assert resp.status_code == 400 and resp.json() == {"feared_events": ["Choose items of this study."]}
    resp = admin_client.post(
        f"{API}/feared-events/", {"study": study["id"], "name": "Bad", "gravity": 9}, format="json"
    )
    assert resp.status_code == 400 and "gravity" in resp.json()
    _post(admin_client, "feared-events", {"study": study["id"], "name": "Dup"})
    dup = admin_client.post(f"{API}/feared-events/", {"study": study["id"], "name": "dup"}, format="json")
    assert dup.status_code == 400 and "name" in dup.json()
    moved = admin_client.patch(f"{API}/feared-events/{foreign['id']}/", {"study": study["id"]}, format="json")
    assert moved.status_code == 400
    taken = admin_client.post(
        f"{API}/ebios-studies/",
        {"name": "payments 2027", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)},
        format="json",
    )
    assert taken.status_code == 400
    empty = admin_client.post(f"{API}/ebios-studies/{study['id']}/risk-assessment/", format="json")
    assert empty.status_code == 400 and empty.json() == {"non_field_errors": [treatment.NOTHING_SELECTED]}


def test_roles(
    make_user: Any, client_for: Any, corp: Any, perimeter: Perimeter, matrix: RiskMatrix, make_domain: Any
) -> None:
    analyst, reader, outsider = make_user(), make_user(), make_user()
    grant(analyst, corp, "Analyst")
    grant(reader, corp, "Reader")
    grant(outsider, make_domain("Other"), "Analyst")
    study = _post(
        client_for(analyst),
        "ebios-studies",
        {"name": "S", "perimeter": str(perimeter.pk), "risk_matrix": str(matrix.pk)},
    )
    rights = client_for(analyst).get(f"{API}/ebios-studies/{study['id']}/").json()["permissions"]
    assert rights["risk_assessment"] is True
    seen = client_for(reader).get(f"{API}/ebios-studies/{study['id']}/").json()
    assert seen["permissions"]["risk_assessment"] is False
    assert (
        client_for(reader)
        .post(f"{API}/feared-events/", {"study": study["id"], "name": "x"}, format="json")
        .status_code
        == 403
    )
    assert client_for(reader).post(f"{API}/ebios-studies/{study['id']}/risk-assessment/").status_code == 403
    assert client_for(outsider).get(f"{API}/ebios-studies/{study['id']}/").status_code == 404
    assert client_for(outsider).post(
        f"{API}/feared-events/", {"study": study["id"], "name": "x"}, format="json"
    ).status_code in {400, 403}
