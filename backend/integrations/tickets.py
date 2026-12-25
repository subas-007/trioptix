"""R3-4: tickets in Jira (Cloud and Data Center, REST API v2) and ServiceNow (Table API).

Each call goes through the hub's guards: the address check before connecting and on the peer,
no redirects, the configured timeout, and the connection's sealed secrets. Errors become a
`TicketError` with a message fit to show; nothing here changes the object the ticket is for.

- Jira: `POST /rest/api/2/issue` with project, issue type, summary and a plain-text description;
  `GET /rest/api/2/issue/<key>?fields=status`. Done when the status category is `done`.
  The link is `<base>/browse/<key>`.
- ServiceNow: `POST /api/now/table/<table>` with short_description and description;
  `GET /api/now/table/<table>/<sys_id>?sysparm_fields=number,state&sysparm_display_value=true`.
  Done when the state's display value is one of `done_statuses` (Resolved, Closed by default).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from django.conf import settings

from integrations import client as hub
from integrations.models import Connection

DEFAULT_TABLE = "incident"
DEFAULT_DONE = ("Resolved", "Closed", "Canceled")
SUMMARY_MAX = 255


class TicketError(Exception):
    pass


@dataclass
class Remote:
    key: str
    remote_id: str
    url: str
    status: str = ""
    is_done: bool = False


def _base(conn: Connection) -> str:
    return conn.base_url.rstrip("/")


def _request(
    conn: Connection, method: str, url: str, *, body: dict[str, Any] | None = None, transport: Any = None
) -> Any:
    try:
        hub.check_url(url)
    except hub.Blocked as exc:
        raise TicketError(str(exc)) from exc
    except LookupError as exc:
        raise TicketError(f"The host name {urlsplit(url).hostname} could not be resolved.") from exc
    secrets = conn.secrets
    overrides: dict[str, Any] = {}
    if conn.auth_type == Connection.Auth.OAUTH2:
        out = hub.Outcome()
        token = hub._oauth_token(conn, secrets, out, transport)
        if token is None:
            raise TicketError(
                next((d.message for d in out.diagnostics if d.level == "error"), "OAuth 2.0 failed.")
            )
        overrides["_oauth_token"] = token
    send, _shown = hub._headers(conn, secrets, overrides)
    content = None
    if body is not None:
        content = json.dumps(body).encode()
        send["Content-Type"] = "application/json"
    limit = settings.INTEGRATIONS_MAX_RESPONSE_KB * 1024
    try:
        with (
            hub._client(conn, transport) as client,
            client.stream(method, url, headers=send, content=content) as res,
        ):
            if not hub._peer_allowed(res):
                raise TicketError("The server connected to an internal address; the answer was discarded.")
            raw = b""
            for chunk in res.iter_bytes():
                raw += chunk
                if len(raw) > limit:
                    raise TicketError("The answer is larger than the hub accepts.")
            status = res.status_code
    except httpx.TimeoutException as exc:
        raise TicketError("The ticket system did not answer in time.") from exc
    except httpx.HTTPError as exc:
        raise TicketError(f"The request failed: {type(exc).__name__}.") from exc
    if status in (401, 403):
        raise TicketError(f"The ticket system answered {status}: check the credentials and their rights.")
    if status == 404:
        raise TicketError(
            "The ticket system answered 404: check the address, the project or table, or the ticket."
        )
    if status >= 300:
        raise TicketError(f"The ticket system answered {status}{_detail(raw)}.")
    try:
        return json.loads(raw or b"{}")
    except ValueError as exc:
        raise TicketError("The ticket system's answer is not JSON.") from exc


def _detail(raw: bytes) -> str:
    """Jira's errorMessages / errors, or ServiceNow's error.message, briefly."""
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    parts: list[str] = []
    if isinstance(data, dict):
        parts += [str(m) for m in data.get("errorMessages") or []]
        parts += [f"{k}: {v}" for k, v in (data.get("errors") or {}).items()]
        err = data.get("error")
        if isinstance(err, dict) and err.get("message"):
            parts.append(str(err["message"]))
    text = "; ".join(parts)[:300]
    return f": {text}" if text else ""


def create(conn: Connection, summary: str, description: str, *, transport: Any = None) -> Remote:
    cfg = conn.ticket_config or {}
    base = _base(conn)
    if conn.kind == Connection.Kind.JIRA:
        body: dict[str, Any] = {
            "fields": {
                "project": {"key": cfg.get("project_key", "")},
                "issuetype": {"name": cfg.get("issue_type") or "Task"},
                "summary": summary[:SUMMARY_MAX],
                "description": description,
            }
        }
        data = _request(conn, "POST", f"{base}/rest/api/2/issue", body=body, transport=transport)
        key = str(data.get("key") or "")
        if not key:
            raise TicketError("Jira's answer has no issue key.")
        return Remote(key=key, remote_id=str(data.get("id") or ""), url=f"{base}/browse/{quote(key)}")
    if conn.kind == Connection.Kind.SERVICENOW:
        table = cfg.get("table") or DEFAULT_TABLE
        body = {"short_description": summary[:SUMMARY_MAX], "description": description}
        data = _request(conn, "POST", f"{base}/api/now/table/{quote(table)}", body=body, transport=transport)
        result = data.get("result") if isinstance(data, dict) else None
        if not isinstance(result, dict) or not result.get("sys_id"):
            raise TicketError("ServiceNow's answer has no record.")
        sys_id = str(result["sys_id"])
        number = str(result.get("number") or sys_id)
        url = f"{base}/nav_to.do?uri={quote(f'{table}.do?sys_id={sys_id}', safe='')}"
        return Remote(key=number, remote_id=sys_id, url=url)
    raise TicketError("This connection does not create tickets.")


def status(conn: Connection, key: str, remote_id: str, *, transport: Any = None) -> tuple[str, bool]:
    cfg = conn.ticket_config or {}
    base = _base(conn)
    if conn.kind == Connection.Kind.JIRA:
        data = _request(
            conn, "GET", f"{base}/rest/api/2/issue/{quote(key)}?fields=status", transport=transport
        )
        st = ((data.get("fields") or {}).get("status") or {}) if isinstance(data, dict) else {}
        name = str(st.get("name") or "")
        return name, (st.get("statusCategory") or {}).get("key") == "done"
    if conn.kind == Connection.Kind.SERVICENOW:
        table = cfg.get("table") or DEFAULT_TABLE
        url = (
            f"{base}/api/now/table/{quote(table)}/{quote(remote_id)}"
            "?sysparm_fields=number,state&sysparm_display_value=true"
        )
        data = _request(conn, "GET", url, transport=transport)
        result = data.get("result") if isinstance(data, dict) else None
        state = result.get("state") if isinstance(result, dict) else None
        name = str(state.get("display_value") if isinstance(state, dict) else state or "")
        done = {str(s).lower() for s in cfg.get("done_statuses") or DEFAULT_DONE}
        return name, name.lower() in done
    raise TicketError("This connection does not create tickets.")


def check(conn: Connection, *, transport: Any = None) -> str:
    """Can tickets be opened here? Reads the Jira project, or one row of the ServiceNow table."""
    cfg = conn.ticket_config or {}
    base = _base(conn)
    if conn.kind == Connection.Kind.JIRA:
        key = str(cfg.get("project_key") or "")
        data = _request(conn, "GET", f"{base}/rest/api/2/project/{quote(key)}", transport=transport)
        name = str(data.get("name") or key) if isinstance(data, dict) else key
        return f"Connected. Issues go to the Jira project {name} ({key})."
    if conn.kind == Connection.Kind.SERVICENOW:
        table = cfg.get("table") or DEFAULT_TABLE
        _request(conn, "GET", f"{base}/api/now/table/{quote(table)}?sysparm_limit=1", transport=transport)
        return f"Connected. Tickets go to the ServiceNow table {table}."
    raise TicketError("This connection does not create tickets.")
