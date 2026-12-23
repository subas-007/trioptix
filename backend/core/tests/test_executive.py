"""Executive overview (release 2, request 7): GET /api/analytics/executive/ on the demo world."""

from __future__ import annotations

from typing import Any

import pytest

from core import demo, executive
from core.models import RiskSnapshot, Vulnerability
from iam.models import Folder, User

pytestmark = pytest.mark.django_db
URL = "/api/analytics/executive/"


@pytest.fixture(autouse=True)
def _demo(settings: Any, tmp_path: Any, root: Folder) -> None:
    settings.DEMO_PASSWORD = "Demo-Fixture-Pass-2026!"
    settings.ATTACHMENT_ROOT = str(tmp_path)
    demo.seed()


def _user(email: str) -> User:
    return User.objects.get(email=email)


def test_trend_ends_with_live_counts_and_follows_the_range(client_for: Any) -> None:
    analyst = client_for(_user("analyst@demo.local"))
    body = analyst.get(URL).json()
    trend = body["risk_trend"]
    assert trend["days"] == executive.DEFAULT_RANGE
    assert len(trend["points"]) == executive.DEFAULT_RANGE + 1  # history, then today
    today = trend["points"][-1]
    assert today["date"] == body["today"]
    assert (today["scenarios"], today["high"]) == (8, 3)  # the pinned analytics numbers
    assert all(p["high"] <= p["rated"] <= p["scenarios"] for p in trend["points"])
    # Further back, more high risks: the synthetic history has a shape.
    assert trend["points"][0]["high"] > today["high"]
    year = analyst.get(URL, {"days": 365}).json()["risk_trend"]
    assert len(year["points"]) == 366


def test_figures_follow_what_the_caller_may_view(client_for: Any) -> None:
    analyst = client_for(_user("analyst@demo.local")).get(URL).json()
    reader = client_for(_user("reader@demo.local")).get(URL).json()
    # The reader views the cloud domain only; the demo's risk register is in the corporate one.
    assert reader["risk_trend"] is not None
    assert {p["scenarios"] for p in reader["risk_trend"]["points"]} == {0}
    assert reader["vendor_tiers"]["total"] < analyst["vendor_tiers"]["total"]
    cloud = Folder.objects.get(name=demo.CLOUD)
    narrowed = client_for(_user("analyst@demo.local")).get(URL, {"folder": str(cloud.pk)}).json()
    assert narrowed["risk_trend"]["points"][-1] == reader["risk_trend"]["points"][-1]
    assert narrowed["vendor_tiers"] == reader["vendor_tiers"]


def test_a_user_with_no_role_sees_no_blocks(client_for: Any, make_user: Any) -> None:
    body = client_for(make_user("nobody@example.com")).get(URL).json()
    assert {
        k: body[k] for k in ("risk_trend", "vulnerability_aging", "patch_compliance", "vendor_tiers")
    } == {
        "risk_trend": None,
        "vulnerability_aging": None,
        "patch_compliance": None,
        "vendor_tiers": None,
    }


def test_aging_patches_and_tiers_add_up(client_for: Any) -> None:
    body = client_for(_user("analyst@demo.local")).get(URL).json()
    aging = body["vulnerability_aging"]
    assert [b["band"] for b in aging["bands"]] == ["0_30", "31_60", "61_90", "over_90"]
    open_ = Vulnerability.objects.filter(
        status__in=executive.OPEN_VULNERABILITY, severity__in=executive.SEVERITIES
    ).count()
    assert aging["total"] == open_ > 0
    assert sum(1 for b in aging["bands"] if sum(b["by_severity"].values())) >= 2  # varied ages
    patches = body["patch_compliance"]
    assert patches["deployed"] + patches["overdue"] + patches["pending"] == patches["total"] > 0
    assert patches["compliance"] == round(100 * patches["deployed"] / patches["total"])
    tiers = body["vendor_tiers"]
    assert set(tiers["by_tier"]) == {"critical", "high", "medium", "low"}
    assert sum(tiers["by_tier"].values()) == tiers["total"] > 0


def test_snapshots_are_written_once_a_day() -> None:
    from core import clock

    today = clock.today()
    assert executive.record_snapshots(today) == 1  # one domain holds risk scenarios
    assert executive.record_snapshots(today) == 0  # already written today
    row = RiskSnapshot.objects.get(date=today)
    assert (row.scenarios, row.high) == (8, 3)
    # The seed's history ends the day before.
    assert RiskSnapshot.objects.filter(folder=row.folder).count() == demo.HISTORY_DAYS + 1


def test_bad_parameters_are_refused(client_for: Any, make_domain: Any) -> None:
    client = client_for(_user("reader@demo.local"))
    assert client.get(URL, {"days": 45}).status_code == 400
    assert client.get(URL, {"days": "x"}).status_code == 400
    corp = Folder.objects.get(name=demo.CORP)
    assert client.get(URL, {"folder": str(corp.pk)}).status_code == 400  # not the reader's
