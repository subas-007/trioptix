"""R3-7: one turn of the assistant: the Messages API with the read-only tools, as the person asking.

The loop runs here, in the request, because the tools must run in Trioptix under the person's own
access rules. Nothing is kept: the browser sends the conversation's text with each question.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import anthropic
import structlog

from assistant import tools
from assistant.models import AssistantSettings

log = structlog.get_logger(__name__)

SYSTEM = """You are the assistant in Trioptix, a governance, risk and compliance application. You \
answer questions from the person signed in about the records they may see: applied controls, \
risks, findings, incidents, vulnerabilities, assets, evidence, audits, requirement results and \
vendors.

Look things up with the tools and answer only from what they return. When a search finds \
nothing, say so plainly: the record may not exist, or this person may not have access to it. \
Don't guess at records or numbers.

You can read but not change anything. When asked to create, edit or delete something, say which \
page in Trioptix does it.

When you mention a record, give its reference and name, for example "AC-12 Backup policy", so \
the person can find it. Keep answers short: a few sentences, or a short list. Write plain text \
without markdown headings or tables."""

#: Most tool rounds in one answer, so a question can't run on without end.
MAX_ROUNDS = 8
MAX_TOKENS = 16000
#: Seconds one answer may take across its rounds; the web server allows 300 (startup.sh).
DEADLINE = 240.0
#: Models that take the server-side fallback on a refusal (Claude Haiku 5.5 has none).
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _client(api_key: str) -> Any:
    return anthropic.Anthropic(api_key=api_key, timeout=90.0, max_retries=1)


#: Tests replace this with a scripted model.
CLIENT_FACTORY: Callable[[str], Any] = _client


class AssistantUnavailable(Exception):
    pass


class ProviderError(Exception):
    """The model provider failed; the message is safe to show."""


@dataclass
class Answer:
    reply: str
    stop_reason: str
    sources: list[dict[str, str]] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)


def _text(content: Any) -> str:
    return "\n\n".join(b.text for b in content if getattr(b, "type", None) == "text" and b.text).strip()


def request_options(config: AssistantSettings) -> dict[str, Any]:
    options: dict[str, Any] = {
        "model": config.model,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM,
        "tools": tools.TOOLS,
        "output_config": {"effort": config.effort},
    }
    if config.model in FALLBACK_MODELS:
        options |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
    return options


def answer(user: Any, history: list[dict[str, str]], config: AssistantSettings | None = None) -> Answer:
    """`history`: the conversation's text, oldest first, ending with the person's question."""
    config = config or AssistantSettings.load()
    if not config.available:
        raise AssistantUnavailable()
    client = CLIENT_FACTORY(config.api_key)
    options = request_options(config)
    messages: list[dict[str, Any]] = [{"role": m["role"], "content": m["content"]} for m in history]
    seen: dict[str, dict[str, str]] = {}
    used: list[str] = []

    started = time.monotonic()
    for _ in range(MAX_ROUNDS):
        if time.monotonic() - started > DEADLINE:
            return Answer(
                "That question took too long to answer. Try a narrower one.",
                "deadline",
                list(seen.values()),
                used,
            )
        try:
            response = client.beta.messages.create(messages=messages, **options)
        except anthropic.AuthenticationError as exc:
            raise ProviderError("The model provider refused the API key.") from exc
        except anthropic.PermissionDeniedError as exc:
            raise ProviderError("The API key may not use this model.") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError("The model provider is busy. Try again in a minute.") from exc
        except anthropic.APIStatusError as exc:
            log.warning("assistant_provider_error", status=exc.status_code, request_id=exc.request_id)
            raise ProviderError("The model provider could not answer. Try again later.") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError("Trioptix could not reach the model provider.") from exc

        if response.stop_reason == "refusal":
            return Answer("The model declined to answer this question.", "refusal", list(seen.values()), used)
        calls = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue
        if response.stop_reason != "tool_use" or not calls:
            reply = _text(response.content) or "No answer came back."
            return Answer(reply, str(response.stop_reason), _cited(reply, seen), used)

        messages.append({"role": "assistant", "content": response.content})
        results = []
        for call in calls:
            used.append(call.name)
            try:
                result = tools.run(user, call.name, dict(call.input or {}))
                for row in [*result.get("records", []), result] if "records" in result else [result]:
                    if row.get("id") and row.get("link"):
                        seen[row["id"]] = {k: str(row.get(k, "")) for k in ("id", "ref_id", "name", "link")}
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": json.dumps(result, default=str),
                    }
                )
            except tools.ToolError as exc:
                results.append(
                    {"type": "tool_result", "tool_use_id": call.id, "content": str(exc), "is_error": True}
                )
        messages.append({"role": "user", "content": results})

    return Answer(
        "That question needed more look-ups than one answer allows. Try a narrower one.",
        "max_rounds",
        list(seen.values()),
        used,
    )


def _cited(reply: str, seen: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    """The records the answer names (by reference or name), each with its link."""
    return [
        r
        for r in seen.values()
        if (r["ref_id"] and r["ref_id"] in reply) or (len(r["name"]) > 3 and r["name"] in reply)
    ]
