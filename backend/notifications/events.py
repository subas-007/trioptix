"""One entry point for every event: in-app notifications, emails and webhook deliveries (R2-1).

`emit` runs after the surrounding transaction commits, so a rolled-back change sends nothing, and
it never raises: a failure here is logged and must not fail the request that caused it (§10).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import structlog
from django.conf import settings
from django.db import transaction

log = structlog.get_logger(__name__)

#: The events webhooks can subscribe to, with the label shown to administrators.
EVENTS: dict[str, str] = {
    "assignment.started": "Assignment started",
    "assignment.submitted": "Assignment submitted",
    "assignment.changes_requested": "Changes requested on an assignment",
    "assignment.closed": "Assignment closed",
    "evidence.expired": "Evidence expired",
    "controls.overdue": "Applied controls overdue (daily)",
    "risk_acceptance.submitted": "Risk acceptance submitted",
    "audit.review_requested": "Audit ready for review",
    "audit.review_decided": "Audit review decided",
    "risk_acceptance.accepted": "Risk acceptance accepted",
    "risk_acceptance.rejected": "Risk acceptance rejected",
    "evidence.request_uploaded": "Evidence received through a request link",
}
#: Sent only by the "Send test" button, to one webhook.
PING = "webhook.ping"


def mail_configured() -> bool:
    return bool(settings.MAIL_ENABLED)


def wants_email(user: Any) -> bool:
    prefs = user.preferences if isinstance(user.preferences, dict) else {}
    return bool(user.email) and prefs.get("email_notifications", True) is not False


def emit(
    kind: str,
    *,
    users: Iterable[Any] = (),
    title: str,
    body: str = "",
    link: str = "",
    payload: dict[str, Any] | None = None,
) -> None:
    """Notify `users` (in-app, and by email when they want it) and the webhooks subscribed to `kind`."""
    recipients = {u.pk: u for u in users if u is not None and u.is_active}

    def send() -> None:
        try:
            _send(kind, list(recipients.values()), title, body, link, payload)
        except Exception:  # never fail the caller (§10)
            log.exception("notification_failed", kind=kind)

    transaction.on_commit(send)


def _send(
    kind: str, users: list[Any], title: str, body: str, link: str, payload: dict[str, Any] | None
) -> None:
    from notifications import tasks
    from notifications.models import Notification, Webhook, WebhookDelivery

    Notification.objects.bulk_create(
        Notification(user=u, kind=kind, title=title, body=body, link=link) for u in users
    )
    if mail_configured():
        for user in users:
            if wants_email(user):
                tasks.send_email(user.email, title, body, link)
    data = {"event": kind, "title": title, "link": _absolute(link) if link else "", **(payload or {})}
    for hook in Webhook.objects.filter(enabled=True):
        if kind in (hook.events or []):
            delivery = WebhookDelivery.objects.create(webhook=hook, event=kind, payload=data)
            tasks.deliver_webhook(str(delivery.pk))


def _absolute(link: str) -> str:
    return f"{settings.APP_URL.rstrip('/')}{link}"
