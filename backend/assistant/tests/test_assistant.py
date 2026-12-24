"""R3-7 (docs/14-R3-Plan.md exit gate): the assistant can't read outside the asker's scope and
can't change anything. A scripted model stands in for the provider and records what it was sent."""

from __future__ import annotations

import json
from types import SimpleNamespace as NS
from typing import Any

import pytest

from assistant import chat
from assistant.models import AssistantSettings
from conftest import grant
from core.models import AppliedControl

pytestmark = pytest.mark.django_db

CHAT = "/api/assistant/chat/"
ASK = {"messages": [{"role": "user", "content": "Which backup controls do we have?"}]}


def _call(tool: str, /, **args: Any) -> NS:
    return NS(type="tool_use", id=f"tu_{tool}_{len(args)}", name=tool, input=args)


def _text(text: str) -> NS:
    return NS(type="text", text=text)


class ScriptedModel:
    """Answers with the scripted responses in turn; keeps each request it was sent."""

    def __init__(self, *responses: NS) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kwargs: Any) -> NS:
        # A copy: the loop appends to the same list afterwards.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)

    def results(self, i: int) -> list[dict[str, Any]]:
        """The tool results sent in request `i`."""
        return list(self.requests[i]["messages"][-1]["content"])


def _turn(*content: NS, stop: str = "tool_use") -> NS:
    return NS(content=list(content), stop_reason=stop)


@pytest.fixture
def on(monkeypatch: Any) -> Any:
    config = AssistantSettings.load()
    config.enabled = True
    config.api_key = "sk-test-key-0000"
    config.save()

    def script(*responses: NS) -> ScriptedModel:
        model = ScriptedModel(*responses)
        monkeypatch.setattr(chat, "CLIENT_FACTORY", lambda key: model)
        return model

    return script


@pytest.fixture
def world(make_domain: Any, make_user: Any, client_for: Any) -> dict[str, Any]:
    corp, other = make_domain("Corp"), make_domain("Other")
    mine = AppliedControl.objects.create(name="Backup policy", ref_id="AC-1", folder=corp)
    theirs = AppliedControl.objects.create(name="Backup secrets vault", ref_id="AC-2", folder=other)
    reader = make_user()
    grant(reader, corp, "Reader")
    return {"reader": reader, "client": client_for(reader), "mine": mine, "theirs": theirs}


def test_the_assistant_is_off_until_an_administrator_sets_a_key(
    admin_client: Any, world: dict[str, Any]
) -> None:
    status = world["client"].get("/api/assistant/").json()
    assert status["available"] is False and "Anthropic" in status["notice"]
    assert status["can_configure"] is False
    assert world["client"].post(CHAT, ASK, format="json").status_code == 503
    assert (
        world["client"].patch("/api/assistant/settings/", {"enabled": True}, format="json").status_code == 403
    )

    saved = admin_client.patch(
        "/api/assistant/settings/", {"enabled": True, "api_key": "sk-ant-abcdefgh1234"}, format="json"
    ).json()
    assert saved["api_key_set"].endswith("1234") and "sk-ant" not in json.dumps(saved)
    assert AssistantSettings.load().sealed_key and "sk-ant" not in AssistantSettings.load().sealed_key
    assert world["client"].get("/api/assistant/").json()["available"] is True


def test_the_assistant_reads_only_what_the_asker_may_see(on: Any, world: dict[str, Any]) -> None:
    mine, theirs = world["mine"], world["theirs"]
    model = on(
        _turn(_call("search_records", kind="applied-controls", query="Backup")),
        _turn(
            _call("get_record", kind="applied-controls", id=str(theirs.pk)),
            _call("get_record", kind="applied-controls", id=str(mine.pk)),
        ),
        _turn(_text("You have AC-1 Backup policy."), stop="end_turn"),
    )
    res = world["client"].post(CHAT, ASK, format="json")
    assert res.status_code == 200, res.content
    body = res.json()

    found = json.loads(model.results(1)[0]["content"])
    assert found["total"] == 1 and [r["ref_id"] for r in found["records"]] == ["AC-1"]
    outside, inside = model.results(2)
    assert outside["is_error"] is True and "AC-2" not in outside["content"]
    assert json.loads(inside["content"])["fields"]["name"] == "Backup policy"
    # Nothing the reader may not see reached the model in any request.
    assert all("secrets vault" not in json.dumps(r["messages"], default=str) for r in model.requests)

    assert body["reply"] == "You have AC-1 Backup policy."
    assert body["sources"] == [
        {"id": str(mine.pk), "ref_id": "AC-1", "name": str(mine), "link": f"/applied-controls/{mine.pk}"}
    ]
    assert body["tools_used"] == ["search_records", "get_record", "get_record"]


def test_the_assistant_cannot_change_anything(on: Any, world: dict[str, Any]) -> None:
    mine = world["mine"]
    model = on(
        _turn(_call("update_record", kind="applied-controls", id=str(mine.pk), name="Hacked")),
        _turn(_call("get_record", kind="applied-controls", id=str(mine.pk), name="Hacked")),
        _turn(_text("I can't change records; edit it on its page."), stop="end_turn"),
    )
    res = world["client"].post(
        CHAT, {"messages": [{"role": "user", "content": "Rename AC-1 to Hacked"}]}, format="json"
    )
    assert res.status_code == 200
    refused = model.results(1)[0]
    assert refused["is_error"] is True and "read-only" in refused["content"]
    mine.refresh_from_db()
    assert mine.name == "Backup policy"
    # The only tools offered read.
    assert {t["name"] for t in model.requests[0]["tools"]} == {"search_records", "get_record"}


def test_the_request_to_the_model(on: Any, world: dict[str, Any]) -> None:
    model = on(_turn(_text("Hello."), stop="end_turn"))
    history = {
        "messages": [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello, ask me about your records."},
            {"role": "user", "content": "Thanks"},
        ]
    }
    assert world["client"].post(CHAT, history, format="json").status_code == 200
    sent = model.requests[0]
    assert sent["model"] == "claude-opus-5-5" and sent["output_config"] == {"effort": "medium"}
    assert sent["fallbacks"] == "default" and sent["betas"] == [chat.FALLBACK_BETA]
    assert [m["role"] for m in sent["messages"]] == ["user", "assistant", "user"]
    assert all(t["strict"] is True for t in sent["tools"])


def test_a_refusal_and_bad_conversations(on: Any, world: dict[str, Any]) -> None:
    on(_turn(stop="refusal"))
    assert world["client"].post(CHAT, ASK, format="json").json()["reply"].startswith("The model declined")
    bad = [
        {"messages": []},
        {"messages": [{"role": "assistant", "content": "Hi"}]},
        {"messages": [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}]},
        {"messages": [{"role": "user", "content": "x" * 5000}]},
    ]
    for body in bad:
        assert world["client"].post(CHAT, body, format="json").status_code == 400, body


def test_a_switched_off_module_is_not_read(on: Any, world: dict[str, Any], admin_client: Any) -> None:
    admin_client.patch("/api/settings/feature-flags/", {"value": {"vulnerabilities": False}}, format="json")
    model = on(
        _turn(_call("search_records", kind="vulnerabilities", query="")),
        _turn(_text("That module is off."), stop="end_turn"),
    )
    world["client"].post(CHAT, ASK, format="json")
    assert model.results(1)[0]["is_error"] is True and "switched off" in model.results(1)[0]["content"]
