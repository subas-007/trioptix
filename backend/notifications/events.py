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
    "risk_assessment.review_requested": "Risk assessment ready for review",
    "risk_assessment.review_decided": "Risk assessment review decided",
    "risk_acceptance.accepted": "Risk acceptance accepted",
    "risk_acceptance.rejected": "Risk acceptance rejected",
    "evidence.request_uploaded": "Evidence received through a request link",
    "questionnaire.submitted": "Questionnaire answered through a link",
    "audit_share.opened": "Shared audit opened by an external auditor",
}
#: Sent only by the "Send test" button, to one webhook.
PING = "webhook.ping"


def mail_configured() -> bool:
    return bool(settings.MAIL_ENABLED)


#: R3-0: the two ways a notification reaches someone, each chosen per event kind.
CHANNELS = ("in_app", "email")


def _prefs(user: Any) -> dict[str, Any]:
    return user.preferences if isinstance(user.preferences, dict) else {}


def wants_email(user: Any) -> bool:
    """The master switch for email copies (R2-1)."""
    return bool(user.email) and _prefs(user).get("email_notifications", True) is not False


def chosen(user: Any, kind: str, channel: str) -> bool:
    """R3-0: the user's choice for `kind` by `channel`. Unset means yes, so defaults keep R2."""
    choices = _prefs(user).get("notification_choices")
    choice = choices.get(kind) if isinstance(choices, dict) else None
    return not (isinstance(choice, dict) and choice.get(channel) is False)


def wants(user: Any, kind: str, channel: str) -> bool:
    """Whether `kind` reaches `user` by `channel`: their choice, and for email the master switch."""
    if channel == "email" and not wants_email(user):
        return False
    return chosen(user, kind, channel)


def valid_choices(value: Any) -> bool:
    """`{kind: {"in_app": bool, "email": bool}}` with known kinds; either channel may be left out."""
    return isinstance(value, dict) and all(
        kind in EVENTS
        and isinstance(choice, dict)
        and all(ch in CHANNELS and type(on) is bool for ch, on in choice.items())
        for kind, choice in value.items()
    )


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
        Notification(user=u, kind=kind, title=title, body=body, link=link)
        for u in users
        if wants(u, kind, "in_app")
    )
    if mail_configured():
        for user in users:
            if wants(user, kind, "email"):
                tasks.send_email(user.email, title, body, link)
    data = {"event": kind, "title": title, "link": _absolute(link) if link else "", **(payload or {})}
    for hook in Webhook.objects.filter(enabled=True):
        if kind in (hook.events or []):
            delivery = WebhookDelivery.objects.create(webhook=hook, event=kind, payload=data)
            tasks.deliver_webhook(str(delivery.pk))
    from notifications import kafka

    if kafka.configured():
        tasks.publish_event(kind, data)


def _absolute(link: str) -> str:
    return f"{settings.APP_URL.rstrip('/')}{link}"
