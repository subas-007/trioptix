"""Release 2, request 4: API connections, the troubleshooter's dry run and the manual import."""

from __future__ import annotations

import json
import socket
from typing import Any

import httpx
import pytest

from conftest import grant
from core.models import Vulnerability
from integrations import client as hub_client
from integrations import mapping
from integrations.models import Connection

pytestmark = pytest.mark.django_db

URL = "/api/integrations/connections/"
API = "https://api.scanner.example/v1/findings"

FINDINGS = {
    "data": {
        "items": [
            {"title": "OpenSSL CVE-2026-0001", "sev": "High", "cvss": "8.1", "seen": "2026-11-02T10:00:00Z"},
            {"title": "nginx CVE-2026-0002", "sev": "critical", "cvss": 9.8, "seen": 1764547200},
        ]
    }
}
MAPPING = [
    {"source": "title", "target": "name"},
    {"source": "sev", "target": "severity"},
    {"source": "cvss", "target": "cvss_score", "transform": "number"},
    {"source": "seen", "target": "detected_at", "transform": "date"},
]


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every name resolves to a public address (no network in tests)."""
    real = socket.getaddrinfo

    def fake(host: str, port: Any, *args: Any, **kwargs: Any) -> Any:
        if host.endswith(".example"):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return real(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake)


@pytest.fixture
def upstream(monkeypatch: pytest.MonkeyPatch, public_dns: None) -> dict[str, Any]:
    """The remote API, answering with whatever `state` says; it records the requests it got."""
    state: dict[str, Any] = {"status": 200, "json": FINDINGS, "seen": [], "headers": {}}

    def handler(request: httpx.Request) -> httpx.Response:
        state["seen"].append(request)
        if state.get("raise"):
            raise state["raise"]
        if "text" in state:
            return httpx.Response(state["status"], text=state["text"], headers=state["headers"])
        return httpx.Response(state["status"], json=state["json"], headers=state["headers"])

    real = hub_client._client

    def fake_client(conn: Connection, transport: Any) -> httpx.Client:
        made = real(conn, httpx.MockTransport(handler))
        return made

    monkeypatch.setattr(hub_client, "_client", fake_client)
    return state


def _create(client: Any, corp: Any, **extra: Any) -> Any:
    body = {
        "name": "Scanner",
        "module": "vulnerabilities",
        "target_folder": str(corp.pk),
        "base_url": API,
        "auth_type": "bearer",
        "secrets": {"token": "tok-abcdefghijkl-1234"},
        "records_path": "data.items",
        "mapping": MAPPING,
        **extra,
    }
    return client.post(URL, body, format="json")


def test_admin_only(admin_client, corp, make_user, client_for):
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    as_analyst = client_for(analyst)
    assert as_analyst.get(URL).json()["count"] == 0
    assert _create(as_analyst, corp).status_code == 403
    assert as_analyst.get("/api/integrations/targets/").status_code == 403
    assert _create(admin_client, corp).status_code == 201
    targets = admin_client.get("/api/integrations/targets/").json()
    assert [c["module"] for c in targets["categories"]] == [
        "patches",
        "vulnerabilities",
        "assets",
        "risk-scenarios",
        "threat-intel",
    ]
    vuln = next(m for m in targets["modules"] if m["module"] == "vulnerabilities")
    assert {"name", "severity", "cvss_score"} <= {f["id"] for f in vuln["fields"]}


def test_secrets_are_write_only_and_encrypted(admin_client, corp):
    made = _create(
        admin_client, corp, headers=[{"name": "X-Tenant", "value": "acme-secret-9999", "secret": True}]
    )
    assert made.status_code == 201, made.json()
    body = made.json()
    assert "secrets" not in body
    assert body["secrets_set"] == {"token": "••••1234"}
    row = Connection.objects.get(pk=body["id"])
    assert "tok-abcdefghijkl" not in row.secret_blob and row.secrets["token"] == "tok-abcdefghijkl-1234"
    # The header's value was not given as a secret yet: set it, keep the token.
    upd = admin_client.patch(
        f"{URL}{body['id']}/", {"secrets": {"header:X-Tenant": "acme-secret-9999"}}, format="json"
    )
    assert set(upd.json()["secrets_set"]) == {"token", "header:X-Tenant"}
    cleared = admin_client.patch(f"{URL}{body['id']}/", {"secrets": {"token": None}}, format="json")
    assert set(cleared.json()["secrets_set"]) == {"header:X-Tenant"}
    log = admin_client.get("/api/audit-log/").content.decode()
    assert "tok-abcdefghijkl" not in log and "secret_blob" not in log


def test_validation(admin_client, corp):
    bad = _create(admin_client, corp, mapping=[{"source": "x", "target": "nope"}])
    assert bad.status_code == 400 and "mapping" in bad.json()
    creds = _create(admin_client, corp, base_url="https://u:p@api.scanner.example/")
    assert creds.status_code == 400 and "base_url" in creds.json()
    assert _create(admin_client, corp, base_url="ftp://files.example/").status_code == 400
    # A single-label internal host is a valid URL (the address guard decides if it may be called).
    assert (
        _create(admin_client, corp, name="Internal", base_url="http://scanner:8080/api/").status_code == 201
    )
    oauth = _create(admin_client, corp, auth_type="oauth2")
    assert oauth.status_code == 400 and "auth_config" in oauth.json()
    poll = _create(admin_client, corp, polling_minutes=2)
    assert poll.status_code == 400 and "polling_minutes" in poll.json()
    module = _create(admin_client, corp, module="users")
    assert module.status_code == 400


def test_dry_run_success(admin_client, corp, upstream):
    conn = _create(admin_client, corp).json()
    report = admin_client.post(f"{URL}{conn['id']}/test/", {}, format="json").json()
    assert report["ok"] and report["status"] == 200 and report["records"] == 2
    sent = upstream["seen"][0]
    assert sent.headers["authorization"] == "Bearer tok-abcdefghijkl-1234"
    assert report["request"]["headers"]["Authorization"] == "Bearer ••••1234"
    assert report["preview"][0] == {
        "name": "OpenSSL CVE-2026-0001",
        "severity": 2,
        "cvss_score": 8.1,
        "detected_at": "2026-11-02",
    }
    assert report["preview"][1]["severity"] == 3 and report["preview"][1]["detected_at"] == "2025-12-01"
    assert "sev" in report["sample_keys"] and json.loads(report["body"]) == FINDINGS
    codes = {d["code"] for d in report["diagnostics"]}
    assert {"server_side", "status", "records"} <= codes
    assert Vulnerability.objects.count() == 0  # a dry run writes nothing
    assert Connection.objects.get(pk=conn["id"]).last_test["ok"] is True


def test_dry_run_with_unsaved_changes(admin_client, corp, upstream):
    conn = _create(admin_client, corp).json()
    report = admin_client.post(
        f"{URL}{conn['id']}/test/",
        {"config": {"records_path": "data.missing", "secrets": {"token": "other-token-0000"}}},
        format="json",
    ).json()
    assert not report["ok"]
    assert any(d["code"] == "schema_mismatch" and d["level"] == "error" for d in report["diagnostics"])
    assert upstream["seen"][0].headers["authorization"] == "Bearer other-token-0000"
    stored = Connection.objects.get(pk=conn["id"])
    assert stored.records_path == "data.items" and stored.last_test is None  # nothing saved


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "auth_mismatch"),
        (403, "forbidden"),
        (404, "not_found"),
        (429, "rate_limited"),
        (503, "upstream"),
    ],
)
def test_status_diagnostics(admin_client, corp, upstream, status, code):
    upstream["status"] = status
    upstream["headers"] = {"Retry-After": "30"} if status == 429 else {}
    conn = _create(admin_client, corp).json()
    report = admin_client.post(f"{URL}{conn['id']}/test/", {}, format="json").json()
    assert not report["ok"] and report["status"] == status
    assert code in {d["code"] for d in report["diagnostics"]}


def test_redirect_not_followed_and_not_json(admin_client, corp, upstream):
    upstream.update(status=302, headers={"Location": "https://login.example/"}, text="")
    conn = _create(admin_client, corp).json()
    report = admin_client.post(f"{URL}{conn['id']}/test/", {}, format="json").json()
    assert "redirect" in {d["code"] for d in report["diagnostics"]} and len(upstream["seen"]) == 1
    upstream.update(status=200, headers={"Content-Type": "text/html"}, text="<html>login</html>")
    report = admin_client.post(f"{URL}{conn['id']}/test/", {}, format="json").json()
    assert not report["ok"] and "not_json" in {d["code"] for d in report["diagnostics"]}


def test_timeout_and_refused(admin_client, corp, upstream):
    upstream["raise"] = httpx.ConnectTimeout("slow")
    conn = _create(admin_client, corp).json()
    report = admin_client.post(f"{URL}{conn['id']}/test/", {}, format="json").json()
    assert "timeout" in {d["code"] for d in report["diagnostics"]} and report["status"] is None
    upstream["raise"] = httpx.ConnectError("refused")
    report = admin_client.post(f"{URL}{conn['id']}/test/", {}, format="json").json()
    assert "connection" in {d["code"] for d in report["diagnostics"]}


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/api/",
        "http://10.0.0.5/",
        "http://169.254.169.254/latest/",
        "file:///etc/passwd",
    ],
)
def test_internal_addresses_blocked(admin_client, corp, url, settings, monkeypatch):
    sent: list[Any] = []
    monkeypatch.setattr(hub_client, "_client", lambda *a: sent.append(a))
    conn = _create(admin_client, corp, base_url="https://api.scanner.example/").json()
    report = admin_client.post(f"{URL}{conn['id']}/test/", {"config": {"base_url": url}}, format="json")
    if url.startswith("file:"):
        assert report.status_code == 400
        return
    assert "blocked" in {d["code"] for d in report.json()["diagnostics"]} and not sent
    if "169.254" in url:  # cloud metadata: never, even with private networks allowed
        settings.INTEGRATIONS_ALLOW_PRIVATE_NETWORKS = True
        again = admin_client.post(f"{URL}{conn['id']}/test/", {"config": {"base_url": url}}, format="json")
        assert "blocked" in {d["code"] for d in again.json()["diagnostics"]}


def test_import_creates_then_updates(admin_client, corp, upstream):
    conn = _create(admin_client, corp).json()
    first = admin_client.post(f"{URL}{conn['id']}/import/")
    assert first.status_code == 200, first.json()
    assert first.json()["created"] == 2 and first.json()["failed"] == 0
    vuln = Vulnerability.objects.get(name="OpenSSL CVE-2026-0001")
    assert vuln.folder_id == corp.pk and vuln.severity == 2 and str(vuln.cvss_score) == "8.1"
    assert vuln.ref_id
    upstream["json"] = {
        "data": {
            "items": [
                {"title": "openssl cve-2026-0001", "sev": "Low", "cvss": "3.0", "seen": "2026-11-03"},
                {"title": "Broken", "sev": "High", "cvss": "42", "seen": "2026-11-03"},
            ]
        }
    }
    second = admin_client.post(f"{URL}{conn['id']}/import/").json()
    assert (second["created"], second["updated"], second["failed"]) == (0, 1, 1)
    assert second["errors"][0]["row"] == 2 and "cvss_score" in second["errors"][0]["errors"]
    vuln.refresh_from_db()
    assert vuln.severity == 0 and Vulnerability.objects.count() == 2
    assert Connection.objects.get(pk=conn["id"]).last_import["updated"] == 1


def test_import_refuses_bad_answers(admin_client, corp, upstream):
    conn = _create(admin_client, corp).json()
    upstream["status"] = 401
    refused = admin_client.post(f"{URL}{conn['id']}/import/")
    assert refused.status_code == 409 and Vulnerability.objects.count() == 0
    admin_client.patch(f"{URL}{conn['id']}/", {"enabled": False}, format="json")
    assert admin_client.post(f"{URL}{conn['id']}/import/").status_code == 409


def test_mapping_helpers():
    record = {"a": {"b": [{"c": 5}]}, "s": "  Mixed  "}
    assert mapping.get_path(record, "a.b[0].c") == 5
    assert not mapping.found(mapping.get_path(record, "a.x"))
    assert mapping.transform(record["s"], "lowercase") == "mixed"
    assert mapping.transform(mapping.get_path(record, "zz"), "default", "n/a") == "n/a"
    assert mapping.transform("31/12/2026", "date") == "2026-12-31"
    assert mapping.transform("7", "number") == 7 and mapping.transform("x", "number") is None
    rows, note = mapping.records({"results": [{"x": 1}]}, "")
    assert rows == [{"x": 1}] and "results" in note
    assert mapping.records({"x": 1}, "x")[0] is None
