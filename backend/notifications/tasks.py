"""Worker tasks (Huey, Spec §10): email, webhook deliveries, and the daily jobs.

Every task catches its own failures and logs them: a failed email or webhook never reaches the
request that caused it. Tests run them inline (`HUEY.immediate`).
"""

from __future__ import annotations

import datetime
import hashlib
import hmac
import json
from collections import defaultdict
from typing import Any

import httpx
import structlog
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone
from django.utils.html import format_html
from huey import crontab
from huey.contrib.djhuey import HUEY, db_periodic_task, db_task

log = structlog.get_logger(__name__)
USER_AGENT = "Trioptix-Webhooks/1"


# --- Email -----------------------------------------------------------------------------------------


@db_task()
def send_email(to: str, title: str, body: str, link: str) -> bool:
    url = f"{settings.APP_URL.rstrip('/')}{link}" if link else ""
    text = "\n\n".join(p for p in (body, f"Open: {url}" if url else "") if p)
    html = format_html(
        '<p style="font-family:sans-serif">{}</p>{}',
        body,
        format_html(
            '<p style="font-family:sans-serif"><a href="{}">Open in {}</a></p>', url, settings.PRODUCT_NAME
        )
        if url
        else "",
    )
    msg = EmailMultiAlternatives(
        subject=f"[{settings.PRODUCT_NAME}] {title}",
        body=text or title,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
    )
    msg.attach_alternative(html, "text/html")
    try:
        msg.send()
    except Exception as exc:  # §10: logged, never raised
        log.warning("email_failed", to=to, error=str(exc)[:200])
        return False
    return True


# --- Webhooks --------------------------------------------------------------------------------------


def signature(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def post(hook: Any, event: str, delivery_id: str, payload: dict[str, Any], transport: Any = None) -> int:
    """Send one signed JSON POST. Returns the status; raises on a refused address or network error."""
    from integrations.client import _peer_allowed, check_url, guarded_transport

    check_url(hook.url)  # scheme and every resolved address (SSRF guard, as the integration hub)
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "X-Trioptix-Event": event,
        "X-Trioptix-Delivery": delivery_id,
        "X-Trioptix-Signature": signature(hook.secret, body),
    }
    with httpx.Client(
        verify=hook.verify_tls,
        timeout=httpx.Timeout(settings.INTEGRATIONS_TIMEOUT_SECONDS),
        follow_redirects=False,
        transport=transport or guarded_transport(hook.verify_tls),
    ) as client:
        response = client.post(hook.url, content=body, headers=headers)
        if not _peer_allowed(response):  # the address actually connected to, re-checked
            raise PermissionError("The connection reached an internal address.")
        return response.status_code


#: Tests swap in an httpx.MockTransport.
TRANSPORT: Any = None


@db_task()
def deliver_webhook(delivery_id: str) -> str:
    from notifications.models import WebhookDelivery

    delivery = WebhookDelivery.objects.select_related("webhook").filter(pk=delivery_id).first()
    if delivery is None or delivery.status != WebhookDelivery.Status.PENDING:
        return "skipped"
    delivery.attempts += 1
    try:
        status = post(delivery.webhook, delivery.event, str(delivery.pk), delivery.payload, TRANSPORT)
        delivery.response_status = status
        ok = 200 <= status < 300
        delivery.error = "" if ok else f"The endpoint answered HTTP {status}."
    except Exception as exc:
        ok = False
        delivery.response_status = None
        delivery.error = str(exc)[:500] or type(exc).__name__
    if ok:
        delivery.status = WebhookDelivery.Status.DELIVERED
        delivery.delivered_at = timezone.now()
    elif delivery.attempts >= settings.WEBHOOK_ATTEMPTS:
        delivery.status = WebhookDelivery.Status.FAILED
    delivery.save()
    if delivery.status == WebhookDelivery.Status.PENDING:
        wait = settings.WEBHOOK_RETRY_SECONDS * 2 ** (delivery.attempts - 1)
        if not HUEY.immediate:  # inline (tests): the caller retries by hand
            deliver_webhook.schedule(args=(delivery_id,), delay=wait)
        log.info("webhook_retry", delivery=delivery_id, attempt=delivery.attempts, wait=wait)
    return delivery.status


@db_task()
def publish_event(kind: str, payload: dict[str, Any]) -> bool:
    """R3-7: the event on the Kafka topic (notifications/kafka.py)."""
    from notifications import kafka

    return kafka.publish(kind, payload)


# --- Daily jobs ------------------------------------------------------------------------------------


@db_periodic_task(crontab(hour="2", minute="0"))
def expire_evidence() -> int:
    """02:00: store `expired` on evidence past its expiry date (OQ-19), and tell the owners; R2-3:
    approved security exceptions past their expiry date become `expired` too."""
    from governance.views import expire_exceptions

    expire_exceptions()
    return mark_expired_evidence()


def mark_expired_evidence(today: datetime.date | None = None) -> int:
    from core import clock
    from core.models import Evidence
    from notifications.events import emit

    today = today or clock.today()
    stale = list(
        Evidence.objects.filter(expiry_date__lt=today)
        .exclude(status=Evidence.Status.EXPIRED)
        .prefetch_related("owner")
    )
    for ev in stale:
        ev.status = Evidence.Status.EXPIRED
        ev.save(update_fields=["status", "updated_at"])
        emit(
            "evidence.expired",
            users=ev.owner.all(),
            title=f"Evidence expired: {ev.name}",
            body=f"{ev.name} expired on {ev.expiry_date.isoformat() if ev.expiry_date else ''}. "
            "Upload a new revision or set a new expiry date.",
            link=f"/evidences/{ev.pk}",
            payload={"evidence": {"id": str(ev.pk), "name": ev.name, "expiry_date": str(ev.expiry_date)}},
        )
    return len(stale)


@db_periodic_task(crontab(hour="6", minute="0"))
def overdue_digest() -> int:
    """06:00: each owner gets one message listing their overdue applied controls (§10)."""
    return send_overdue_digest()


def send_overdue_digest(today: datetime.date | None = None) -> int:
    from core.controls import overdue_q
    from core.models import AppliedControl
    from notifications.events import emit

    controls = list(
        AppliedControl.objects.filter(overdue_q(today))
        .prefetch_related("owner", "owner_teams__members")
        .order_by("eta")
    )
    per_owner: dict[Any, list[Any]] = defaultdict(list)
    owners: dict[Any, Any] = {}
    for ctl in controls:
        # R2-2: an owning team's members are owners too; each control is listed once per person.
        people = {u.pk: u for u in ctl.owner.all()}
        people.update({u.pk: u for team in ctl.owner_teams.all() for u in team.members.all()})
        for pk, user in people.items():
            per_owner[pk].append(ctl)
            owners[pk] = user
    for pk, mine in per_owner.items():
        lines = "\n".join(f"- {c.ref_id or ''} {c.name} (ETA {c.eta})".replace("  ", " ") for c in mine)
        emit(
            "controls.overdue.digest",
            users=[owners[pk]],
            title=f"{len(mine)} applied control{'s' if len(mine) != 1 else ''} overdue",
            body=f"These controls you own are past their ETA:\n{lines}",
            link="/applied-controls?overdue=true",
        )
    if controls:
        emit(
            "controls.overdue",
            title=f"{len(controls)} applied controls overdue",
            payload={
                "controls": [
                    {"id": str(c.pk), "ref_id": c.ref_id, "name": c.name, "eta": str(c.eta)} for c in controls
                ]
            },
        )
    return len(controls)
