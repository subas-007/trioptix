"""R3-4 (docs/14 exit gate): Jira and ServiceNow tickets against recorded responses."""

from __future__ import annotations

import json
import socket
from typing import Any

import httpx
import pytest

from conftest import grant
from core.models import AppliedControl
from iam.models import Folder
from integrations import client as hub_client
from integrations.crypto import seal
from integrations.models import Connection, Ticket
from integrations.tasks import refresh_open_tickets

pytestmark = pytest.mark.django_db

URL = "/api/tickets/"
# Recorded answers (trimmed) from Jira's REST API v2 and ServiceNow's Table API.
JIRA_CREATED = {"id": "10042", "key": "SEC-12", "self": "https://jira.example/rest/api/2/issue/10042"}
JIRA_STATUS_OPEN = {
    "key": "SEC-12",
    "fields": {"status": {"name": "In Progress", "statusCategory": {"key": "indeterminate"}}},
}
JIRA_STATUS_DONE = {
    "key": "SEC-12",
    "fields": {"status": {"name": "Done", "statusCategory": {"key": "done"}}},
}
SN_CREATED = {"result": {"sys_id": "9d385017c611228701d22104cc95c371", "number": "INC0010023", "state": "1"}}
SN_STATUS = {"result": {"number": "INC0010023", "state": {"display_value": "Resolved", "value": "6"}}}


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def remote(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Names ending in .example resolve to a public address; answers come from `state["routes"]`."""
    real_dns = socket.getaddrinfo

    def fake_dns(host: str, port: Any, *args: Any, **kwargs: Any) -> Any:
        if host.endswith(".example"):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return real_dns(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake_dns)
    state: dict[str, Any] = {"routes": {}, "seen": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["seen"].append(request)
        key = f"{request.method} {request.url.path}"
        status, body = state["routes"].get(key, (404, {"errorMessages": ["not found"]}))
        return httpx.Response(status, json=body)

    real = hub_client._client
    monkeypatch.setattr(
        hub_client, "_client", lambda conn, transport: real(conn, httpx.MockTransport(handler))
    )
    return state


def _conn(kind: str, **config: Any) -> Connection:
    return Connection.objects.create(
        name=f"{kind} tickets",
        kind=kind,
        module="",
        folder=Folder.get_root_folder(),
        target_folder=Folder.get_root_folder(),
        base_url=f"https://{kind}.example",
        auth_type=Connection.Auth.BASIC,
        auth_config={"username": "bot@corp.example"},
        secret_blob=seal({"password": "api-token"}),
        ticket_config=config,
    )


def test_jira_create_refresh_and_activate(admin_client: Any, corp: Any, remote: dict[str, Any]) -> None:
    conn = _conn("jira", project_key="SEC", issue_type="Task", activate_control=True)
    control = AppliedControl.objects.create(name="MFA everywhere", folder=corp, description="Turn on MFA.")
    remote["routes"] = {
        "POST /rest/api/2/issue": (201, JIRA_CREATED),
        "GET /rest/api/2/issue/SEC-12": (200, JIRA_STATUS_OPEN),
    }
    resp = admin_client.post(
        URL,
        {"connection": str(conn.pk), "target_type": "applied_control", "target_id": str(control.pk)},
        format="json",
    )
    assert resp.status_code == 201, resp.json()
    body = resp.json()
    assert (body["key"], body["url"], body["status"], body["is_done"]) == (
        "SEC-12",
        "https://jira.example/browse/SEC-12",
        "In Progress",
        False,
    )
    sent = json.loads(remote["seen"][0].content)
    assert sent["fields"]["project"] == {"key": "SEC"} and sent["fields"]["summary"] == "MFA everywhere"
    assert "Turn on MFA." in sent["fields"]["description"]
    assert f"/applied-controls/{control.pk}" in sent["fields"]["description"]
    assert remote["seen"][0].headers["Authorization"].startswith("Basic ")
    # The worker's refresh: done in Jira, so the control becomes active.
    remote["routes"]["GET /rest/api/2/issue/SEC-12"] = (200, JIRA_STATUS_DONE)
    assert refresh_open_tickets.call_local() == 1
    control.refresh_from_db()
    assert control.status == AppliedControl.Status.ACTIVE
    ticket = Ticket.objects.get()
    assert ticket.is_done and ticket.status == "Done" and ticket.folder_id == corp.pk
    listed = admin_client.get(f"{URL}?target_id={control.pk}").json()
    assert [t["key"] for t in listed["results"]] == ["SEC-12"]


def test_servicenow_create_and_refresh(admin_client: Any, corp: Any, remote: dict[str, Any]) -> None:
    from governance.models import Incident

    conn = _conn("servicenow", table="incident")
    incident = Incident.objects.create(name="Phishing wave", folder=corp)
    sys_id = SN_CREATED["result"]["sys_id"]
    remote["routes"] = {
        "POST /api/now/table/incident": (201, SN_CREATED),
        f"GET /api/now/table/incident/{sys_id}": (200, SN_STATUS),
    }
    resp = admin_client.post(
        URL,
        {
            "connection": str(conn.pk),
            "target_type": "incident",
            "target_id": str(incident.pk),
            "summary": "Look",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.json()
    body = resp.json()
    assert body["key"] == "INC0010023" and body["status"] == "Resolved" and body["is_done"] is True
    assert sys_id in body["url"]
    assert json.loads(remote["seen"][0].content)["short_description"] == "Look"


def test_failures_are_shown_and_change_nothing(admin_client: Any, corp: Any, remote: dict[str, Any]) -> None:
    conn = _conn("jira", project_key="SEC")
    control = AppliedControl.objects.create(name="Backups", folder=corp)
    remote["routes"] = {"POST /rest/api/2/issue": (400, {"errors": {"project": "project is required"}})}
    payload = {"connection": str(conn.pk), "target_type": "applied_control", "target_id": str(control.pk)}
    resp = admin_client.post(URL, payload, format="json")
    assert resp.status_code == 502 and "project: project is required" in resp.json()["detail"]
    assert not Ticket.objects.exists()
    control.refresh_from_db()
    assert control.status == AppliedControl.Status.UNDEFINED
    # A refresh failure is kept on the ticket, with its last known status.
    ticket = Ticket.objects.create(
        folder=corp,
        connection=conn,
        target_type="applied_control",
        target_id=control.pk,
        key="SEC-1",
        summary="x",
        status="To Do",
    )
    remote["routes"] = {"GET /rest/api/2/issue/SEC-1": (401, {})}
    resp = admin_client.post(f"{URL}{ticket.pk}/refresh/")
    assert resp.status_code == 200 and "credentials" in resp.json()["last_error"]
    assert resp.json()["status"] == "To Do"


def test_nothing_sent_without_a_connection(
    admin_client: Any, corp: Any, remote: dict[str, Any], settings: Any
) -> None:
    control = AppliedControl.objects.create(name="Logging", folder=corp)
    payload = {"target_type": "applied_control", "target_id": str(control.pk)}
    assert (
        admin_client.post(URL, {**payload, "connection": str(control.pk)}, format="json").status_code == 400
    )
    disabled = _conn("jira", project_key="SEC")
    disabled.enabled = False
    disabled.save()
    assert (
        admin_client.post(URL, {**payload, "connection": str(disabled.pk)}, format="json").status_code == 400
    )
    assert admin_client.get(f"{URL}connections/").json() == []
    assert remote["seen"] == []
    # The address guard holds: an internal address is refused before anything is sent.
    settings.INTEGRATIONS_ALLOW_PRIVATE_NETWORKS = False
    internal = _conn("servicenow")
    internal.base_url = "http://127.0.0.1:8080"
    internal.save()
    resp = admin_client.post(URL, {**payload, "connection": str(internal.pk)}, format="json")
    assert resp.status_code == 502 and "internal address" in resp.json()["detail"]
    assert remote["seen"] == []


def test_connection_settings_and_roles(
    admin_client: Any, corp: Any, make_user: Any, client_for: Any, remote: dict[str, Any]
) -> None:
    resp = admin_client.post(
        "/api/integrations/connections/",
        {
            "name": "Jira",
            "kind": "jira",
            "base_url": "https://jira.example",
            "ticket_config": {"project_key": "sec"},
        },
        format="json",
    )
    assert resp.status_code == 400 and "ticket_config" in resp.json()
    resp = admin_client.post(
        "/api/integrations/connections/",
        {
            "name": "Jira",
            "kind": "jira",
            "base_url": "https://jira.example",
            "ticket_config": {"project_key": "SEC"},
        },
        format="json",
    )
    assert resp.status_code == 201, resp.json()
    assert resp.json()["ticket_config"] == {
        "activate_control": False,
        "project_key": "SEC",
        "issue_type": "Task",
    }
    conn_id = resp.json()["id"]
    assert admin_client.post(f"/api/integrations/connections/{conn_id}/import/").status_code == 409
    control = AppliedControl.objects.create(name="Patching", folder=corp)
    reader, analyst = make_user(), make_user()
    grant(reader, corp, "Reader")
    grant(analyst, corp, "Analyst")
    payload = {"connection": conn_id, "target_type": "applied_control", "target_id": str(control.pk)}
    assert client_for(reader).post(URL, payload, format="json").status_code == 403
    assert client_for(reader).get(f"{URL}connections/").json() == []
    assert [c["name"] for c in client_for(analyst).get(f"{URL}connections/").json()] == ["Jira"]
    remote["routes"] = {
        "POST /rest/api/2/issue": (201, JIRA_CREATED),
        "GET /rest/api/2/issue/SEC-12": (200, JIRA_STATUS_OPEN),
    }
    assert client_for(analyst).post(URL, payload, format="json").status_code == 201
    outsider = make_user()
    assert client_for(outsider).get(URL).json()["count"] == 0


def test_check_reads_the_project_and_records_it(admin_client: Any, remote: dict[str, Any]) -> None:
    conn = _conn("jira", project_key="SEC")
    remote["routes"] = {
        "GET /rest/api/2/project/SEC": (200, {"id": "10000", "key": "SEC", "name": "Security"})
    }
    resp = admin_client.post(f"/api/integrations/connections/{conn.pk}/test/", {}, format="json")
    assert resp.json() == {"ok": True, "message": "Connected. Issues go to the Jira project Security (SEC)."}
    conn.refresh_from_db()
    assert conn.last_test["ok"] is True
    # A dry run of unsaved settings is not recorded.
    resp = admin_client.post(
        f"/api/integrations/connections/{conn.pk}/test/",
        {"config": {"ticket_config": {"project_key": "OPS"}}},
        format="json",
    )
    assert resp.json()["ok"] is False and "404" in resp.json()["message"]
    conn.refresh_from_db()
    assert conn.last_test["ok"] is True
