"""Release 2, request 4: the patch and threat-intelligence registers."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from global_settings.models import FeatureFlags

pytestmark = pytest.mark.django_db


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


def _post(client: Any, url: str, folder: Any, **extra: Any) -> Any:
    return client.post(url, {"folder": str(folder.pk), **extra}, format="json")


def test_patch_lifecycle(admin_client, corp):
    created = _post(admin_client, "/api/patches/", corp, name="KB5034441", vendor="Microsoft", severity=3)
    assert created.status_code == 201, created.json()
    body = created.json()
    assert body["ref_id"] == "PAT-1" and body["status"] == "pending"
    deployed = admin_client.patch(f"/api/patches/{body['id']}/", {"status": "deployed"}, format="json")
    assert deployed.status_code == 400 and "deployed_date" in deployed.json()
    ok = admin_client.patch(
        f"/api/patches/{body['id']}/", {"status": "deployed", "deployed_date": "2026-12-01"}, format="json"
    )
    assert ok.status_code == 200
    clash = _post(admin_client, "/api/patches/", corp, name="kb5034441")
    assert clash.status_code == 400 and "name" in clash.json()


def test_indicator_dates_and_choices(admin_client, corp):
    bad = _post(
        admin_client,
        "/api/threat-intel/",
        corp,
        name="C2 server",
        indicator_type="ip",
        value="203.0.113.7",
        first_seen="2026-12-10",
        last_seen="2026-12-01",
    )
    assert bad.status_code == 400 and "last_seen" in bad.json()
    good = _post(
        admin_client, "/api/threat-intel/", corp, name="C2 server", indicator_type="ip", value="203.0.113.7"
    )
    assert good.status_code == 201 and good.json()["ref_id"] == "TI-1"
    assert {c["value"] for c in admin_client.get("/api/threat-intel/indicator_type/").json()} >= {"ip", "cve"}


def test_reader_reads_only(make_user, client_for, admin_client, corp):
    _post(admin_client, "/api/patches/", corp, name="P1")
    reader = make_user()
    grant(reader, corp, "Reader")
    client = client_for(reader)
    assert client.get("/api/patches/").json()["count"] == 1
    assert _post(client, "/api/patches/", corp, name="P2").status_code == 403


def test_feature_flags_switch_the_modules_off(admin_client, corp):
    flags = FeatureFlags.load()
    flags.value = {"patches": False}
    flags.save()
    assert admin_client.get("/api/patches/").status_code in (403, 404)
    assert admin_client.get("/api/threat-intel/").status_code == 200


def test_vulnerability_score_is_bounded(admin_client, corp):
    bad = _post(admin_client, "/api/vulnerabilities/", corp, name="Log4Shell", cvss_score="10.5")
    assert bad.status_code == 400 and "cvss_score" in bad.json()
    ok = _post(
        admin_client,
        "/api/vulnerabilities/",
        corp,
        name="Log4Shell",
        cvss_score="10.0",
        detected_at="2026-11-02",
    )
    assert ok.status_code == 201 and ok.json()["cvss_score"] == "10.0"
