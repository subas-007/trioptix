"""FAIR-style quantitative analysis (Release 3): the simulation, its validation and its API."""

from __future__ import annotations

import math
import time
from typing import Any

import pytest

from conftest import grant
from core import fair
from core.models import Perimeter, RiskAssessment, RiskScenario
from library import services
from library.models import RiskMatrix, StoredLibrary

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
RS_URL = "/api/risk-scenarios/"


def fixed(value: float) -> dict[str, float]:
    return {"min": value, "likely": value, "max": value}


# --- the simulation ---------------------------------------------------------------------------


def test_pert_mean_and_samples_stay_in_range():
    est = fair.Range(10, 20, 60)
    assert est.mean == pytest.approx((10 + 80 + 60) / 6)
    rng = fair.random.Random(1)
    assert all(10 <= est.sample(rng) <= 60 for _ in range(2000))


def test_one_event_a_year_of_fixed_size():
    """Poisson(1) events of 1,000: expected loss 1,000; a year with a loss 1 - e^-1 of the time."""
    out = fair.simulate({"lef": fixed(1), "primary_loss": fixed(1000)}, seed=7)
    assert out["mean"] == pytest.approx(1000, rel=0.04)
    assert out["loss_year_probability"] == pytest.approx(1 - math.exp(-1), abs=0.015)
    assert out["p10"] <= out["p50"] <= out["p90"] <= out["p95"] <= out["p99"] <= out["max"]
    probabilities = [p for _, p in out["exceedance"]]
    assert (
        probabilities == sorted(probabilities, reverse=True)
        and len(out["exceedance"]) == fair.CURVE_POINTS + 1
    )


def test_threat_frequency_times_vulnerability_and_secondary_loss():
    """10 threat events x 10 % = 1 loss event; half of them add a secondary loss of 2,000."""
    data = {
        "tef": fixed(10),
        "vulnerability": fixed(10),
        "primary_loss": fixed(1000),
        "secondary_probability": fixed(50),
        "secondary_loss": fixed(2000),
    }
    out = fair.simulate(data, seed=3)
    assert out["lef_mean"] == pytest.approx(1)
    assert out["loss_per_event_mean"] == pytest.approx(2000)
    assert out["mean"] == pytest.approx(2000, rel=0.05)


def test_frequent_events_are_fast_and_accurate():
    start = time.perf_counter()
    out = fair.simulate({"lef": {"min": 100, "likely": 300, "max": 1000}, "primary_loss": fixed(50)}, seed=1)
    assert time.perf_counter() - start < 5
    lef_mean = (100 + 4 * 300 + 1000) / 6
    assert out["mean"] == pytest.approx(lef_mean * 50, rel=0.03)


def test_same_estimates_same_results():
    data = {
        "lef": {"min": 0.1, "likely": 0.5, "max": 2},
        "primary_loss": {"min": 1e4, "likely": 5e4, "max": 1e6},
    }
    seed = fair.seed_for("abc", "current", data)
    assert fair.simulate(data, seed=seed) == fair.simulate(data, seed=fair.seed_for("abc", "current", data))


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"lef": {"min": 3, "likely": 2, "max": 4}, "primary_loss": fixed(1)}, "min ≤ likely ≤ max"),
        ({"lef": fixed(1)}, "primary_loss is required"),
        (
            {"lef": fixed(1), "tef": fixed(1), "primary_loss": fixed(1)},
            "either lef, or tef and vulnerability",
        ),
        ({"tef": fixed(1), "vulnerability": fixed(150), "primary_loss": fixed(1)}, "cannot be above 100"),
        ({"lef": fixed(5000), "primary_loss": fixed(1)}, "cannot be above 1000"),
        ({"lef": fixed(1), "primary_loss": {"min": -1, "likely": 0, "max": 1}}, "cannot be negative"),
        (
            {"lef": fixed(1), "primary_loss": fixed(1), "secondary_loss": fixed(1)},
            "both secondary_probability",
        ),
        ({"lef": fixed(1), "primary_loss": {"min": 1}}, "give min, likely and max"),
    ],
)
def test_validation(data, message):
    assert any(message in e for e in fair.stage_errors(data, "current"))


# --- the API ----------------------------------------------------------------------------------


@pytest.fixture
def scenario(admin_client: Any, make_domain: Any, root: Any) -> RiskScenario:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=make_domain("Corp"))
    assessment = admin_client.post(
        "/api/risk-assessments/",
        {"name": "Risks", "perimeter": str(perimeter.pk), "risk_matrix": str(RiskMatrix.objects.get().pk)},
        format="json",
    ).json()
    resp = admin_client.post(
        RS_URL, {"name": "Ransomware", "risk_assessment": assessment["id"]}, format="json"
    )
    return RiskScenario.objects.get(pk=resp.json()["id"])


BODY = {
    "current": {
        "lef": {"min": 0.2, "likely": 0.5, "max": 2},
        "primary_loss": {"min": 2e4, "likely": 1e5, "max": 2e6},
    },
    "residual": {
        "lef": {"min": 0.05, "likely": 0.1, "max": 0.5},
        "primary_loss": {"min": 2e4, "likely": 1e5, "max": 2e6},
    },
}


def test_save_simulate_and_summarise(admin_client, scenario):
    assert admin_client.get(f"{RS_URL}{scenario.pk}/").json()["fair"] is None
    resp = admin_client.put(f"{RS_URL}{scenario.pk}/fair/", BODY, format="json")
    assert resp.status_code == 200, resp.content
    analysis = resp.json()["fair"]
    assert analysis["currency"] == "€" and analysis["iterations"] == fair.ITERATIONS
    current, residual = analysis["current"]["results"], analysis["residual"]["results"]
    assert residual["mean"] < current["mean"]
    again = admin_client.put(f"{RS_URL}{scenario.pk}/fair/", BODY, format="json").json()["fair"]
    assert again["current"]["results"] == current  # repeatable

    summary = admin_client.get(f"/api/risk-assessments/{scenario.risk_assessment_id}/fair-summary/").json()
    assert summary == {
        "currency": "€",
        "scenarios": 1,
        "quantified": 1,
        "current_ale": current["mean"],
        "residual_ale": residual["mean"],
    }
    assert admin_client.delete(f"{RS_URL}{scenario.pk}/fair/").status_code == 204
    assert RiskScenario.objects.get(pk=scenario.pk).fair is None


def test_errors_are_listed(admin_client, scenario):
    bad = {"current": {"lef": {"min": 5, "likely": 1, "max": 9}}, "residual": {"lef": fixed(1)}}
    resp = admin_client.put(f"{RS_URL}{scenario.pk}/fair/", bad, format="json")
    assert resp.status_code == 400
    errors = resp.json()["errors"]
    assert any(e.startswith("current.lef") for e in errors) and any(
        "residual: primary_loss" in e for e in errors
    )
    no_current = admin_client.put(
        f"{RS_URL}{scenario.pk}/fair/", {"residual": BODY["residual"]}, format="json"
    )
    assert no_current.status_code == 400 and "current risk are required" in no_current.json()["errors"][0]


def test_locked_assessment_and_readers_cannot_change_it(admin_client, scenario, make_user, client_for):
    reader = make_user()
    grant(reader, scenario.folder, "Reader")
    assert client_for(reader).put(f"{RS_URL}{scenario.pk}/fair/", BODY, format="json").status_code == 403
    RiskAssessment.objects.filter(pk=scenario.risk_assessment_id).update(is_locked=True)
    assert admin_client.put(f"{RS_URL}{scenario.pk}/fair/", BODY, format="json").status_code == 403
