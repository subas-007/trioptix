"""R3-5 (docs/14 exit gate): metrics equal their list, readers see their scope, feeds take a PAT."""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from rest_framework.test import APIClient

from conftest import grant
from core.models import AppliedControl
from reporting.models import Metric, MetricSnapshot
from reporting.snapshots import take_snapshots
from reporting.tasks import snapshot_metrics

pytestmark = pytest.mark.django_db

URL = "/api/metrics/"


@pytest.fixture
def domains(make_domain: Any) -> tuple[Any, Any, Any]:
    corp = make_domain("Corp")
    return corp, make_domain("Payroll", parent=corp), make_domain("Other")


@pytest.fixture
def controls(domains: tuple[Any, Any, Any]) -> None:
    corp, payroll, other = domains
    rows = [
        (corp, "active", 3), (corp, "active", 5), (corp, "to_do", 1),
        (payroll, "active", 7), (payroll, "deprecated", 2), (other, "active", 11),
    ]  # fmt: skip
    for i, (folder, status, progress) in enumerate(rows):
        AppliedControl.objects.create(
            name=f"Control {i}", folder=folder, status=status, progress_field=progress * 5
        )


def _metric(client: Any, folder: Any, **extra: Any) -> Any:
    body = {"name": "Active controls", "folder": str(folder.pk), "source": "applied-controls", **extra}
    return client.post(URL, body, format="json")


def _pat(client: Any) -> str:
    resp = client.post("/api/iam/auth-tokens/", {"name": "Power BI", "days": 30}, format="json")
    assert resp.status_code == 201, resp.json()
    return str(resp.json()["token"])


def test_a_metric_equals_its_list(admin_client: Any, root: Any, domains: Any, controls: None) -> None:
    for filters in ({"status": "active"}, {"status": ["active", "deprecated"]}, {"search": "Control 1"}, {}):
        made = _metric(admin_client, root, filters=filters, target=3, direction="higher")
        assert made.status_code == 201, made.json()
        query = "&".join(
            f"{k}={v}" for k, vals in filters.items() for v in (vals if isinstance(vals, list) else [vals])
        )
        listed = admin_client.get(f"/api/applied-controls/?{query}").json()["count"]
        assert made.json()["value"] == listed
    one = admin_client.get(f"{URL}{made.json()['id']}/").json()
    assert one["state"] == "on_target" and one["ref_id"].startswith("MET-")


def test_a_reader_sees_their_scope(
    admin_client: Any, domains: Any, controls: None, make_user: Any, client_for: Any
) -> None:
    corp, payroll, _ = domains
    metric_id = _metric(admin_client, corp, filters={"status": "active"}).json()["id"]
    take_snapshots()
    reader = make_user()
    grant(reader, payroll, "Reader")
    grant(reader, corp, "Reader")
    assert client_for(reader).get(f"{URL}{metric_id}/").json()["value"] == 3  # corp 2 + payroll 1
    # Only Payroll: the metric's domain is out of sight, so the metric is too.
    narrow = make_user()
    grant(narrow, payroll, "Reader")
    assert client_for(narrow).get(f"{URL}{metric_id}/").status_code == 404
    # A metric in Payroll: its value and its history are Payroll's.
    sub = _metric(admin_client, payroll, filters={"status": "active"}).json()
    take_snapshots()
    seen = client_for(narrow).get(f"{URL}{sub['id']}/").json()
    assert seen["value"] == 1 and [p["value"] for p in seen["history"]] == [1.0]


def test_history_needs_the_whole_domain(
    admin_client: Any, domains: Any, controls: None, make_user: Any, client_for: Any
) -> None:
    corp = domains[0]
    metric = Metric.objects.get(pk=_metric(admin_client, corp).json()["id"])
    MetricSnapshot.objects.create(metric=metric, date=datetime.date(2026, 12, 1), value=4)
    assert snapshot_metrics.call_local() == 1
    snaps = list(metric.snapshots.order_by("date").values_list("value", flat=True))
    assert snaps == [4.0, 5.0]  # corp and payroll, every status
    approver = make_user()
    grant(approver, corp, "Approver")
    assert client_for(approver).get(f"{URL}{metric.pk}/").json()["history"][-1]["value"] == 5.0


def test_sum_and_average(admin_client: Any, domains: Any, controls: None) -> None:
    corp = domains[0]
    flt = {"status": "active"}
    total = _metric(admin_client, corp, aggregate="sum", field="progress_field", filters=flt).json()
    assert total["value"] == (3 + 5 + 7) * 5
    mean = _metric(admin_client, corp, aggregate="avg", field="progress_field", filters=flt).json()
    assert mean["value"] == 25.0
    low = _metric(admin_client, corp, aggregate="avg", field="progress_field", target=15, direction="lower")
    assert low.json()["state"] == "off_target"


def test_bad_definitions_are_refused(admin_client: Any, domains: Any) -> None:
    corp = domains[0]
    resp = _metric(admin_client, corp, filters={"password": "x"})
    assert resp.status_code == 400 and "password" in str(resp.json()["filters"])
    resp = _metric(admin_client, corp, aggregate="sum", field="name")
    assert resp.status_code == 400 and "field" in resp.json()
    resp = _metric(admin_client, corp, source="users")
    assert resp.status_code == 400
    sources = admin_client.get(f"{URL}sources/").json()
    controls = next(s for s in sources if s["key"] == "applied-controls")
    status = next(f for f in controls["filters"] if f["id"] == "status")
    assert status["kind"] == "choice" and {"value": "active", "label": "Active"} in status["choices"]


def test_feeds_take_a_personal_access_token(
    admin_client: Any, domains: Any, controls: None, make_user: Any, client_for: Any
) -> None:
    payroll = domains[1]
    reader = make_user()
    grant(reader, payroll, "Reader")
    as_reader = client_for(reader)
    # A session token is refused, and so is no token.
    assert as_reader.get("/api/feeds/applied-controls/").status_code == 401
    assert APIClient().get("/api/feeds/").status_code == 401
    pat = APIClient()
    pat.credentials(HTTP_AUTHORIZATION=f"Token {_pat(as_reader)}")
    keys = [d["key"] for d in pat.get("/api/feeds/").json()]
    assert {"audits", "requirement-results", "applied-controls", "risk-scenarios", "vendors"} <= set(keys)
    rows = pat.get("/api/feeds/applied-controls/")
    assert rows["Content-Type"] == "application/json"
    data = __import__("json").loads(b"".join(rows.streaming_content))
    assert sorted(r["name"] for r in data) == ["Control 3", "Control 4"]  # Payroll only
    assert data[0]["folder"] == "Payroll"  # refs flattened to their label
    csv = b"".join(pat.get("/api/feeds/applied-controls/csv/").streaming_content).decode("utf-8-sig")
    assert csv.splitlines()[0].startswith("id,") and len(csv.splitlines()) == 3
    assert pat.get("/api/feeds/users/").status_code == 404


def test_metric_history_feed(admin_client: Any, domains: Any, controls: None) -> None:
    corp = domains[0]
    _metric(admin_client, corp, unit="controls")
    take_snapshots(datetime.date(2026, 12, 20))
    pat = APIClient()
    pat.credentials(HTTP_AUTHORIZATION=f"Token {_pat(admin_client)}")
    data = __import__("json").loads(b"".join(pat.get("/api/feeds/metric-history/").streaming_content))
    assert data == [
        {
            "metric_id": data[0]["metric_id"],
            "metric": "Active controls",
            "source": "applied-controls",
            "domain": "Corp",
            "date": "2026-12-20",
            "value": 5.0,
            "target": None,
            "direction": "higher",
            "unit": "controls",
        }
    ]
