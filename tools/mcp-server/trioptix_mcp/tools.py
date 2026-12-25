"""The tools, as plain functions over the REST API. They import nothing from MCP, so Trioptix's
own test suite runs them against the real API. Each call is the token's user calling the API:
the server holds no data and sees nothing the token can't."""

from __future__ import annotations

from typing import Any

import httpx

#: The kinds of record the tools reach: the API's list endpoints.
KINDS: tuple[str, ...] = (
    "applied-controls",
    "risk-scenarios",
    "findings",
    "incidents",
    "vulnerabilities",
    "assets",
    "evidences",
    "compliance-assessments",
    "requirement-assessments",
    "vendors",
    "folders",
)
MAX_ROWS = 50
STATUSES = ("to_do", "in_progress", "on_hold", "active", "degraded", "deprecated")


class ApiError(Exception):
    """The API refused the call; the message says why."""


class Api:
    """The REST API with a personal access token."""

    def __init__(self, base_url: str, token: str, *, verify: bool = True, transport: Any = None) -> None:
        self.client = httpx.Client(
            base_url=base_url.rstrip("/") + "/api",
            headers={"Authorization": f"Token {token}", "Accept": "application/json"},
            timeout=30.0,
            verify=verify,
            transport=transport,
        )
        self.app_url = base_url.rstrip("/")

    def call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise ApiError(_reason(response))
        return response.json() if response.content else None


def _reason(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        body = None
    if response.status_code in (401, 403):
        return f"HTTP {response.status_code}: the token may not do this (or it has expired)."
    if response.status_code == 404:
        return "HTTP 404: no such record that the token's user may see."
    if isinstance(body, dict):
        parts = [f"{k}: {'; '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in body.items()]
        return f"HTTP {response.status_code}: " + " | ".join(parts)
    return f"HTTP {response.status_code}"


def _kind(kind: str) -> str:
    if kind not in KINDS:
        raise ApiError(f"Unknown kind {kind!r}. Use one of: {', '.join(KINDS)}.")
    return kind


def _row(api: Api, kind: str, obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": obj.get("id"),
        "ref_id": obj.get("ref_id", ""),
        "name": obj.get("name") or obj.get("str") or "",
        "link": f"{api.app_url}/{kind}/{obj.get('id')}",
    }


def search(api: Api, kind: str, query: str = "", limit: int = 20) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": max(1, min(int(limit), MAX_ROWS))}
    if query.strip():
        params["search"] = query.strip()
    page = api.call("GET", f"/{_kind(kind)}/", params=params)
    return {"total": page.get("count", 0), "records": [_row(api, kind, o) for o in page.get("results", [])]}


def get(api: Api, kind: str, id: str) -> dict[str, Any]:
    return api.call("GET", f"/{_kind(kind)}/{id}/")  # type: ignore[no-any-return]


def dashboard(api: Api) -> dict[str, Any]:
    return api.call("GET", "/analytics/overview/")  # type: ignore[no-any-return]


def xray(api: Api) -> list[dict[str, Any]]:
    """Each check: its key, how many records it finds, and those records."""
    return api.call("GET", "/xray/")  # type: ignore[no-any-return]


def create_applied_control(
    api: Api, name: str, domain_id: str, description: str = "", status: str = "to_do", eta: str = ""
) -> dict[str, Any]:
    if status not in STATUSES:
        raise ApiError(f"Unknown status {status!r}. Use one of: {', '.join(STATUSES)}.")
    body: dict[str, Any] = {"name": name, "folder": domain_id, "description": description, "status": status}
    if eta:
        body["eta"] = eta
    return _row(api, "applied-controls", api.call("POST", "/applied-controls/", json=body))


def update_applied_control(
    api: Api,
    id: str,
    name: str = "",
    description: str = "",
    status: str = "",
    eta: str = "",
) -> dict[str, Any]:
    body = {
        k: v for k, v in {"name": name, "description": description, "status": status, "eta": eta}.items() if v
    }
    if not body:
        raise ApiError("Nothing to change: give a name, description, status or eta.")
    if "status" in body and body["status"] not in STATUSES:
        raise ApiError(f"Unknown status {status!r}. Use one of: {', '.join(STATUSES)}.")
    return _row(api, "applied-controls", api.call("PATCH", f"/applied-controls/{id}/", json=body))


def link_evidence(api: Api, control_id: str, evidence_id: str) -> dict[str, Any]:
    control = api.call("GET", f"/applied-controls/{control_id}/")
    api.call("GET", f"/evidences/{evidence_id}/")  # the token's user must see the evidence too
    current = [e["id"] if isinstance(e, dict) else e for e in control.get("evidences", [])]
    if evidence_id in current:
        return {**_row(api, "applied-controls", control), "evidences": current, "changed": False}
    updated = api.call(
        "PATCH", f"/applied-controls/{control_id}/", json={"evidences": [*current, evidence_id]}
    )
    evidences = [e["id"] if isinstance(e, dict) else e for e in updated.get("evidences", [])]
    return {**_row(api, "applied-controls", updated), "evidences": evidences, "changed": True}
