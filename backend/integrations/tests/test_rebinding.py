"""P3-3: the outbound guard holds at connect time, so DNS rebinding cannot reach an internal address."""

from __future__ import annotations

import socket
from typing import Any

import httpcore
import httpx
import pytest

from integrations import client as hub

PUBLIC = "93.184.216.34"


def answers(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> list[str]:
    """Each lookup of rebind.example answers the next address (the last one repeats)."""
    asked: list[str] = []
    real = socket.getaddrinfo

    def fake(host: str, port: Any, *args: Any, **kwargs: Any) -> Any:
        if host != "rebind.example":
            return real(host, port, *args, **kwargs)
        address = addresses[min(len(asked), len(addresses) - 1)]
        asked.append(address)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    return asked


@pytest.fixture
def connects(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Where a real connection would have gone; none is opened."""
    made: list[str] = []

    def fake_connect(self: Any, host: str, port: int, *args: Any, **kwargs: Any) -> Any:
        made.append(host)
        raise httpcore.ConnectError("test: no network")

    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", fake_connect)
    return made


def test_a_name_that_turns_internal_after_the_check_is_never_connected_to(
    monkeypatch: pytest.MonkeyPatch, connects: list[str]
) -> None:
    asked = answers(monkeypatch, PUBLIC, "127.0.0.1")
    assert hub.check_url("http://rebind.example/hook") == "rebind.example"  # the first answer passes
    with httpx.Client(transport=hub.guarded_transport()) as client, pytest.raises(httpx.ConnectError) as exc:
        client.post("http://rebind.example/hook", content=b"{}")
    assert "internal address" in str(exc.value)
    assert asked == [PUBLIC, "127.0.0.1"]
    assert connects == []  # refused before any socket opened


@pytest.mark.parametrize("internal", ["10.0.0.5", "100.64.0.1", "169.254.169.254", "::1", "::ffff:127.0.0.1"])
def test_an_internal_answer_is_refused_at_connect(
    monkeypatch: pytest.MonkeyPatch, connects: list[str], internal: str
) -> None:
    answers(monkeypatch, internal)
    with httpx.Client(transport=hub.guarded_transport()) as client, pytest.raises(httpx.ConnectError):
        client.get("http://rebind.example/")
    assert connects == []


def test_a_public_answer_connects_to_the_checked_address(
    monkeypatch: pytest.MonkeyPatch, connects: list[str]
) -> None:
    answers(monkeypatch, PUBLIC)
    with httpx.Client(transport=hub.guarded_transport()) as client, pytest.raises(httpx.ConnectError):
        client.get("http://rebind.example/")
    assert connects == [PUBLIC]  # the address, not the name: no second lookup


def test_private_networks_when_the_administrator_allows_them(
    monkeypatch: pytest.MonkeyPatch, connects: list[str], settings: Any
) -> None:
    settings.INTEGRATIONS_ALLOW_PRIVATE_NETWORKS = True
    answers(monkeypatch, "10.0.0.5")
    with httpx.Client(transport=hub.guarded_transport()) as client, pytest.raises(httpx.ConnectError):
        client.get("http://rebind.example/")
    assert connects == ["10.0.0.5"]
    answers(monkeypatch, "169.254.169.254")  # cloud metadata: never
    connects.clear()
    with httpx.Client(transport=hub.guarded_transport()) as client, pytest.raises(httpx.ConnectError):
        client.get("http://rebind.example/")
    assert connects == []


@pytest.mark.parametrize("module", ["notifications.tasks", "iam.sso", "integrations.client"])
def test_every_outbound_path_uses_the_guard(module: str) -> None:
    import importlib
    import inspect

    source = inspect.getsource(importlib.import_module(module))
    assert "guarded_transport" in source, f"{module} sends without the connect-time guard"
