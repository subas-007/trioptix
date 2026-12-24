"""R3-7: every event that can go to a webhook is also published to a Kafka topic.

On when `KAFKA_BOOTSTRAP_SERVERS` is set. The worker publishes, never the request, with the same
JSON body a webhook receives; the message key is the event kind, so one kind stays in order on
one partition. A failure is logged and dropped, as a failed webhook never reaches its request.
"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

import structlog
from django.conf import settings

log = structlog.get_logger(__name__)


def configured() -> bool:
    return bool(settings.KAFKA_BOOTSTRAP_SERVERS)


def body(payload: dict[str, Any]) -> bytes:
    """The webhook's body, byte for byte."""
    return json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str).encode()


@cache
def producer() -> Any:
    """One producer per worker process. Tests replace this function."""
    from kafka import KafkaProducer  # imported here: only installations that use Kafka load it

    options: dict[str, Any] = {
        "bootstrap_servers": [s.strip() for s in settings.KAFKA_BOOTSTRAP_SERVERS.split(",") if s.strip()],
        "client_id": "trioptix",
        "acks": "all",
        "security_protocol": settings.KAFKA_SECURITY_PROTOCOL,
    }
    if settings.KAFKA_SASL_MECHANISM:
        options |= {
            "sasl_mechanism": settings.KAFKA_SASL_MECHANISM,
            "sasl_plain_username": settings.KAFKA_USERNAME,
            "sasl_plain_password": settings.KAFKA_PASSWORD,
        }
    return KafkaProducer(**options)


def publish(kind: str, payload: dict[str, Any]) -> bool:
    try:
        future = producer().send(settings.KAFKA_TOPIC, key=kind.encode(), value=body(payload))
        future.get(timeout=settings.KAFKA_TIMEOUT_SECONDS)
    except Exception:
        log.exception("kafka_publish_failed", kind=kind)
        return False
    return True
