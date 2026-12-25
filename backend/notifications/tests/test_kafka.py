"""R3-7 (docs/14-R3-Plan.md exit gate): with Kafka configured, an event arrives on the topic."""

from __future__ import annotations

import json
import socket
from typing import Any

import httpx
import pytest

from notifications import events as ev
from notifications import kafka, tasks

pytestmark = pytest.mark.django_db


class Sent:
    def __init__(self) -> None:
        self.value = True

    def get(self, timeout: float) -> bool:
        return self.value


class FakeProducer:
    """The messages a broker got."""

    def __init__(self, fail: bool = False) -> None:
        self.messages: list[tuple[str, bytes, bytes]] = []
        self.fail = fail

    def send(self, topic: str, key: bytes, value: bytes) -> Sent:
        if self.fail:
            raise ConnectionError("broker down")
        self.messages.append((topic, key, value))
        return Sent()


@pytest.fixture
def broker(monkeypatch: Any, settings: Any) -> FakeProducer:
    settings.KAFKA_BOOTSTRAP_SERVERS = "kafka:9092"
    fake = FakeProducer()
    monkeypatch.setattr(kafka, "producer", lambda: fake)
    return fake


def _emit(capture: Any) -> None:
    with capture(execute=True):
        ev.emit("evidence.expired", title="Evidence expired", link="/evidences/1", payload={"id": "1"})


def test_an_event_arrives_on_the_topic_with_the_webhook_body(
    broker: FakeProducer, django_capture_on_commit_callbacks: Any, admin_client: Any, monkeypatch: Any
) -> None:
    # A webhook on the same event, to compare the two bodies.
    real = socket.getaddrinfo
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *a, **k: (
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
            if host == "hooks.example.test"
            else real(host, *a, **k)
        ),
    )
    posted: list[bytes] = []
    monkeypatch.setattr(
        tasks, "TRANSPORT", httpx.MockTransport(lambda r: (posted.append(r.content), httpx.Response(204))[1])
    )
    hook = {"name": "SIEM", "url": "https://hooks.example.test/in", "events": ["evidence.expired"]}
    assert admin_client.post("/api/webhooks/", hook, format="json").status_code == 201

    _emit(django_capture_on_commit_callbacks)

    assert len(broker.messages) == 1
    topic, key, value = broker.messages[0]
    assert topic == "trioptix.events" and key == b"evidence.expired"
    assert json.loads(value)["event"] == "evidence.expired" and json.loads(value)["id"] == "1"
    assert posted == [value]


def test_nothing_is_published_without_kafka(
    monkeypatch: Any, settings: Any, django_capture_on_commit_callbacks: Any
) -> None:
    settings.KAFKA_BOOTSTRAP_SERVERS = ""
    fake = FakeProducer()
    monkeypatch.setattr(kafka, "producer", lambda: fake)
    _emit(django_capture_on_commit_callbacks)
    assert fake.messages == []


def test_a_broker_failure_is_logged_not_raised(
    monkeypatch: Any, settings: Any, django_capture_on_commit_callbacks: Any
) -> None:
    settings.KAFKA_BOOTSTRAP_SERVERS = "kafka:9092"
    monkeypatch.setattr(kafka, "producer", lambda: FakeProducer(fail=True))
    _emit(django_capture_on_commit_callbacks)  # no exception
    assert kafka.publish("evidence.expired", {"event": "evidence.expired"}) is False
