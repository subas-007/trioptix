"""R3-7 (docs/14-R3-Plan.md exit gate): the MCP server's tools return only what the token can see.

The tools of tools/mcp-server run here against the real API: their HTTP calls go through Django's
test client with a personal access token, exactly as they would reach a running Trioptix.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from conftest import grant
from core.models import AppliedControl, Evidence

SERVER = Path(__file__).resolve().parents[3] / "tools" / "mcp-server"
if not SERVER.is_dir():  # pragma: no cover - the repository always has it
    pytest.skip("tools/mcp-server is not next to the backend", allow_module_level=True)
sys.path.insert(0, str(SERVER))
tools: Any = importlib.import_module("trioptix_mcp.tools")

pytestmark = pytest.mark.django_db


def _bridge(client: Any) -> httpx.MockTransport:
    """An httpx transport that hands each request to Django's test client."""

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode()
        response = client.generic(
            request.method,
            path,
            data=request.content,
            content_type=request.headers.get("content-type", "application/json"),
            HTTP_AUTHORIZATION=request.headers["authorization"],
        )
        return httpx.Response(
            response.status_code,
            content=response.content,
            headers={"content-type": response.get("Content-Type", "application/json")},
        )

    return httpx.MockTransport(handle)


@pytest.fixture
def world(make_domain: Any, make_user: Any, client_for: Any) -> dict[str, Any]:
    corp, other = make_domain("Corp"), make_domain("Other")
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    session = client_for(analyst)
    made = session.post("/api/iam/auth-tokens/", {"name": "Claude Desktop", "expiry_days": 1}, format="json")
    assert made.status_code == 201, made.content
    anonymous = type(session)()  # no session: only the token in each request authenticates
    api = tools.Api("https://grc.test", made.json()["token"], transport=_bridge(anonymous))
    return {
        "api": api,
        "corp": corp,
        "mine": AppliedControl.objects.create(name="Backup policy", ref_id="AC-1", folder=corp),
        "theirs": AppliedControl.objects.create(name="Backup vault", ref_id="AC-2", folder=other),
        "evidence": Evidence.objects.create(name="Backup report", folder=corp),
        "their_evidence": Evidence.objects.create(name="Vault report", folder=other),
        "other": other,
    }


def test_search_and_get_see_only_the_tokens_scope(world: dict[str, Any]) -> None:
    api, mine, theirs = world["api"], world["mine"], world["theirs"]
    found = tools.search(api, "applied-controls", "Backup")
    assert found["total"] == 1 and [r["ref_id"] for r in found["records"]] == ["AC-1"]
    assert found["records"][0]["link"] == f"https://grc.test/applied-controls/{mine.pk}"
    assert tools.get(api, "applied-controls", str(mine.pk))["name"] == "Backup policy"
    with pytest.raises(tools.ApiError, match="404"):
        tools.get(api, "applied-controls", str(theirs.pk))
    domains = tools.search(api, "folders", "")
    assert "Other" not in [r["name"] for r in domains["records"]]
    with pytest.raises(tools.ApiError, match="Unknown kind"):
        tools.search(api, "users", "")


def test_dashboard_and_xray_answer_for_the_token(world: dict[str, Any]) -> None:
    assert isinstance(tools.dashboard(world["api"]), dict)
    checks = {c["key"]: c for c in tools.xray(world["api"])}
    named = [i.get("ref_id") for c in checks.values() for i in c["items"]]
    assert "AC-1" in named and "AC-2" not in named


def test_writes_go_through_the_same_rules(world: dict[str, Any]) -> None:
    api, corp, other = world["api"], world["corp"], world["other"]
    made = tools.create_applied_control(api, "Restore test", str(corp.pk), status="in_progress")
    assert AppliedControl.objects.get(pk=made["id"]).folder_id == corp.pk
    with pytest.raises(tools.ApiError, match="HTTP 4"):
        tools.create_applied_control(api, "Elsewhere", str(other.pk))
    assert not AppliedControl.objects.filter(name="Elsewhere").exists()

    tools.update_applied_control(api, made["id"], status="active")
    assert AppliedControl.objects.get(pk=made["id"]).status == "active"
    with pytest.raises(tools.ApiError, match="404"):
        tools.update_applied_control(api, str(world["theirs"].pk), name="Changed")
    assert AppliedControl.objects.get(pk=world["theirs"].pk).name == "Backup vault"


def test_linking_evidence(world: dict[str, Any]) -> None:
    api, mine = world["api"], world["mine"]
    linked = tools.link_evidence(api, str(mine.pk), str(world["evidence"].pk))
    assert linked["changed"] is True and str(world["evidence"].pk) in linked["evidences"]
    assert tools.link_evidence(api, str(mine.pk), str(world["evidence"].pk))["changed"] is False
    with pytest.raises(tools.ApiError, match="404"):
        tools.link_evidence(api, str(mine.pk), str(world["their_evidence"].pk))
    assert list(mine.evidences.values_list("name", flat=True)) == ["Backup report"]


def test_a_revoked_token_is_refused(world: dict[str, Any]) -> None:
    from iam.models import PersonalAccessToken

    for pat in PersonalAccessToken.objects.all():
        pat.auth_token.delete()  # what revoking it in Settings does
    with pytest.raises(tools.ApiError, match=r"401|403"):
        tools.search(world["api"], "applied-controls", "")
