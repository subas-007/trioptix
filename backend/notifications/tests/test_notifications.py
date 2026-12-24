"""R2-1 (docs/13 exit gate): notifications, email, webhooks and the daily jobs."""

from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import socket
from typing import Any

import httpx
import pytest
from django.core import mail
from rest_framework.test import APIClient

from conftest import grant
from core import clock
from core.compliance import create_audit
from core.models import AppliedControl, Evidence, Perimeter, RequirementAssessment, RequirementAssignment
from library import services
from library.models import Framework, StoredLibrary
from notifications import events as ev
from notifications import tasks
from notifications.models import Notification, Webhook, WebhookDelivery

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
S = RequirementAssignment.Status
ASG = "/api/requirement-assignments/"
LOCMEM = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}


class FailingBackend:
    """An SMTP server that cannot be reached."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    def send_messages(self, messages: Any) -> int:
        raise ConnectionRefusedError("SMTP unreachable")


# --- the world: an audit in Corp, a manager, an auditee, a bystander -----------------------------


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def people(corp: Any, make_user: Any) -> dict[str, Any]:
    manager, auditee, bystander = make_user(), make_user(), make_user()
    grant(manager, corp, "Domain manager")
    grant(auditee, corp, "Auditee")
    grant(bystander, corp, "Analyst")
    return {"manager": manager, "auditee": auditee, "bystander": bystander}


@pytest.fixture
def assignment(corp: Any, people: dict[str, Any]) -> Any:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    audit = create_audit({"name": "Q1 audit", "perimeter": perimeter, "framework": Framework.objects.get()})
    items = list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)[:2]
    )
    a = RequirementAssignment.objects.create(compliance_assessment=audit, folder=audit.folder)
    a.assignees.set([people["auditee"]])
    a.requirement_assessments.set(items)
    return a


def _act(client: Any, assignment: Any, action: str, capture: Any, **body: Any) -> Any:
    with capture(execute=True):
        res = client.post(f"{ASG}{assignment.pk}/{action}/", body, format="json")
    assert res.status_code == 200, res.content
    return res


def _kinds(user: Any) -> list[str]:
    return list(Notification.objects.filter(user=user).order_by("created_at").values_list("kind", flat=True))


# --- 1. the assignment workflow notifies the next person, and only them ---------------------------


def test_assignment_flow_notifies_each_recipient_only(
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    settings: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    settings.MAIL_ENABLED, settings.MAILERS = True, LOCMEM
    manager, auditee = client_for(people["manager"]), client_for(people["auditee"])
    cap = django_capture_on_commit_callbacks

    _act(manager, assignment, "start", cap)
    RequirementAssessment.objects.filter(assignments=assignment).update(result="compliant")
    _act(auditee, assignment, "submit", cap)
    _act(manager, assignment, "request-changes", cap, notes="Add MFA evidence")
    _act(auditee, assignment, "submit", cap)
    _act(manager, assignment, "close", cap)

    assert _kinds(people["auditee"]) == [
        "assignment.started",
        "assignment.changes_requested",
        "assignment.closed",
    ]
    # The reviewer is whoever started it: told of both submissions.
    assert _kinds(people["manager"]) == ["assignment.submitted", "assignment.submitted"]
    assert _kinds(people["bystander"]) == []

    changes = Notification.objects.get(user=people["auditee"], kind="assignment.changes_requested")
    assert "Add MFA evidence" in changes.body
    assert changes.link == "/my-assignments"
    submitted = Notification.objects.filter(user=people["manager"]).first()
    assert submitted is not None
    assert submitted.link == f"/compliance-assessments/{assignment.compliance_assessment_id}/assignments"

    # One email per notification, each to its recipient, with a link into the app.
    assert sorted(m.to[0] for m in mail.outbox) == sorted(
        [people["auditee"].email] * 3 + [people["manager"].email] * 2
    )
    first = mail.outbox[0]
    assert first.subject == "[Trioptix] New assignment: Q1 audit"
    assert "https://" in first.body and "/my-assignments" in first.body


def test_no_mail_server_still_notifies_in_app(
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    settings: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    settings.MAIL_ENABLED, settings.MAILERS = False, LOCMEM
    _act(client_for(people["manager"]), assignment, "start", django_capture_on_commit_callbacks)
    assert _kinds(people["auditee"]) == ["assignment.started"]
    assert mail.outbox == []


def test_smtp_failure_never_fails_the_transition(
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    settings: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    settings.MAIL_ENABLED = True
    settings.MAILERS = {"default": {"BACKEND": f"{__name__}.FailingBackend"}}
    res = _act(client_for(people["manager"]), assignment, "start", django_capture_on_commit_callbacks)
    assert res.data["status"] == S.IN_PROGRESS
    assert _kinds(people["auditee"]) == ["assignment.started"]


def test_email_opt_out_keeps_in_app(
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    settings: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    settings.MAIL_ENABLED, settings.MAILERS = True, LOCMEM
    auditee = client_for(people["auditee"])
    res = auditee.patch(
        "/api/iam/current-user/", {"preferences": {"email_notifications": False}}, format="json"
    )
    assert res.status_code == 200
    assert auditee.get("/api/notifications/status/").data["email_enabled"] is False
    _act(client_for(people["manager"]), assignment, "start", django_capture_on_commit_callbacks)
    assert _kinds(people["auditee"]) == ["assignment.started"]
    assert mail.outbox == []


def test_preference_must_be_boolean(people: dict[str, Any], client_for: Any) -> None:
    res = client_for(people["auditee"]).patch(
        "/api/iam/current-user/", {"preferences": {"email_notifications": "no"}}, format="json"
    )
    assert res.status_code == 400


def test_choice_per_event_and_channel(
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    settings: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    """R3-0: no email for "started", no in-app for "changes requested"; everything else as before."""
    settings.MAIL_ENABLED, settings.MAILERS = True, LOCMEM
    manager, auditee = client_for(people["manager"]), client_for(people["auditee"])
    cap = django_capture_on_commit_callbacks
    choices = {
        "assignment.started": {"email": False},
        "assignment.changes_requested": {"in_app": False},
    }
    res = auditee.patch(
        "/api/iam/current-user/", {"preferences": {"notification_choices": choices}}, format="json"
    )
    assert res.status_code == 200
    # A later change to one channel keeps the other choices.
    res = auditee.patch(
        "/api/iam/current-user/",
        {"preferences": {"notification_choices": {"assignment.started": {"in_app": True}}}},
        format="json",
    )
    saved = res.data["preferences"]["notification_choices"]
    assert saved["assignment.started"] == {"email": False, "in_app": True}
    assert saved["assignment.changes_requested"] == {"in_app": False}

    _act(manager, assignment, "start", cap)
    RequirementAssessment.objects.filter(assignments=assignment).update(result="compliant")
    _act(auditee, assignment, "submit", cap)
    _act(manager, assignment, "request-changes", cap, notes="More")

    assert _kinds(people["auditee"]) == ["assignment.started"]  # no in-app for changes requested
    to_auditee = [m.subject for m in mail.outbox if m.to == [people["auditee"].email]]
    assert len(to_auditee) == 1 and "New assignment" not in to_auditee[0]  # only changes requested
    # The manager chose nothing: told in app and by email, as in R2.
    assert _kinds(people["manager"]) == ["assignment.submitted"]
    assert [m.to for m in mail.outbox].count([people["manager"].email]) == 1

    status = {c["kind"]: c for c in auditee.get("/api/notifications/status/").data["choices"]}
    assert set(status) == set(ev.EVENTS)
    assert status["assignment.started"]["email"] is False and status["assignment.started"]["in_app"] is True
    assert status["assignment.changes_requested"]["in_app"] is False
    assert status["assignment.closed"] == {
        "kind": "assignment.closed",
        "label": ev.EVENTS["assignment.closed"],
        "in_app": True,
        "email": True,
    }


@pytest.mark.parametrize(
    "choices",
    [
        {"no.such.event": {"email": False}},
        {"assignment.started": {"sms": False}},
        {"assignment.started": {"email": "no"}},
        {"assignment.started": False},
        ["assignment.started"],
    ],
)
def test_choices_are_validated(people: dict[str, Any], client_for: Any, choices: Any) -> None:
    res = client_for(people["auditee"]).patch(
        "/api/iam/current-user/", {"preferences": {"notification_choices": choices}}, format="json"
    )
    assert res.status_code == 400


# --- 2. the notifications API is owner-only -------------------------------------------------------


def test_notifications_are_owner_only(people: dict[str, Any], client_for: Any) -> None:
    mine = Notification.objects.create(user=people["auditee"], kind="x", title="Mine")
    Notification.objects.create(user=people["auditee"], kind="x", title="Also mine")
    Notification.objects.create(user=people["bystander"], kind="x", title="Theirs")
    auditee, bystander = client_for(people["auditee"]), client_for(people["bystander"])

    titles = [n["title"] for n in auditee.get("/api/notifications/").data["results"]]
    assert sorted(titles) == ["Also mine", "Mine"]
    assert bystander.get(f"/api/notifications/{mine.pk}/").status_code == 404
    assert bystander.post(f"/api/notifications/{mine.pk}/read/").status_code == 404
    # Not even an administrator sees someone else's.
    assert client_for(people["manager"]).get(f"/api/notifications/{mine.pk}/").status_code == 404


def test_read_one_and_all(people: dict[str, Any], client_for: Any) -> None:
    a = Notification.objects.create(user=people["auditee"], kind="x", title="A")
    Notification.objects.create(user=people["auditee"], kind="x", title="B")
    other = Notification.objects.create(user=people["bystander"], kind="x", title="C")
    c = client_for(people["auditee"])

    assert c.get("/api/notifications/status/").data["unread"] == 2
    assert c.post(f"/api/notifications/{a.pk}/read/").data["read_at"] is not None
    assert [n["title"] for n in c.get("/api/notifications/?unread=true").data["results"]] == ["B"]
    assert c.post("/api/notifications/read-all/").data == {"updated": 1}
    assert c.get("/api/notifications/status/").data["unread"] == 0
    other.refresh_from_db()
    assert other.read_at is None  # read-all touches only yours


def test_notifications_need_login(db: Any) -> None:
    assert APIClient().get("/api/notifications/").status_code == 401


# --- 3. webhooks ----------------------------------------------------------------------------------


@pytest.fixture
def public_dns(monkeypatch: Any) -> None:
    """hooks.example.test resolves to a public address; anything else is left to the real resolver."""
    real = socket.getaddrinfo

    def fake(host: str, *args: Any, **kwargs: Any) -> Any:
        if host == "hooks.example.test":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake)


class Endpoint(list[httpx.Request]):
    """The requests a fake endpoint got; it answers with `status`."""

    status = 204

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.append(request)
        return httpx.Response(self.status)


@pytest.fixture
def received(monkeypatch: Any) -> Endpoint:
    endpoint = Endpoint()
    monkeypatch.setattr(tasks, "TRANSPORT", httpx.MockTransport(endpoint.handle))
    return endpoint


def _hook(admin_client: Any, **extra: Any) -> dict[str, Any]:
    body = {"name": "SIEM", "url": "https://hooks.example.test/in", "events": ["assignment.started"], **extra}
    res = admin_client.post("/api/webhooks/", body, format="json")
    assert res.status_code == 201, res.content
    return res.data  # type: ignore[no-any-return]


def test_webhook_secret_is_shown_once(admin_client: Any) -> None:
    created = _hook(admin_client)
    assert len(created["secret"]) >= 32
    shown = admin_client.get(f"/api/webhooks/{created['id']}/").data
    assert "secret" not in shown
    assert (
        shown["secret_set"].endswith(created["secret"][-4:]) and created["secret"] not in shown["secret_set"]
    )


def test_webhooks_are_for_administrators_only(
    people: dict[str, Any], client_for: Any, admin_client: Any
) -> None:
    hook = _hook(admin_client)
    manager = client_for(people["manager"])
    assert manager.get(f"/api/webhooks/{hook['id']}/").status_code == 404
    assert (
        manager.post(
            "/api/webhooks/",
            {"name": "x", "url": "https://a.test", "events": ["assignment.started"]},
            format="json",
        ).status_code
        == 403
    )


def test_webhook_validation(admin_client: Any) -> None:
    bad_event = admin_client.post(
        "/api/webhooks/", {"name": "x", "url": "https://a.test", "events": ["nope"]}, format="json"
    )
    assert bad_event.status_code == 400 and "events" in bad_event.data
    no_events = admin_client.post(
        "/api/webhooks/", {"name": "x", "url": "https://a.test", "events": []}, format="json"
    )
    assert no_events.status_code == 400
    bad_url = admin_client.post(
        "/api/webhooks/",
        {"name": "x", "url": "ftp://a.test", "events": ["assignment.started"]},
        format="json",
    )
    assert bad_url.status_code == 400 and "url" in bad_url.data
    assert {e["value"] for e in admin_client.get("/api/webhooks/events/").data} >= {
        "assignment.started",
        "evidence.expired",
        "controls.overdue",
    }


def test_ping_is_signed(admin_client: Any, public_dns: None, received: Endpoint) -> None:
    hook = _hook(admin_client)
    res = admin_client.post(f"/api/webhooks/{hook['id']}/ping/")
    assert res.status_code == 200 and res.data["status"] == "delivered", res.data
    req = received[0]
    expected = "sha256=" + hmac.new(hook["secret"].encode(), req.content, hashlib.sha256).hexdigest()
    assert req.headers["X-Trioptix-Signature"] == expected
    assert req.headers["X-Trioptix-Event"] == "webhook.ping"
    assert json.loads(req.content)["webhook"] == "SIEM"


def test_private_address_is_refused(admin_client: Any, received: Endpoint) -> None:
    hook = _hook(admin_client, url="http://127.0.0.1:8000/hook")
    res = admin_client.post(f"/api/webhooks/{hook['id']}/ping/")
    assert res.data["status"] == "failed"
    assert "internal address" in res.data["error"]
    assert received == []  # nothing left the server


def test_event_is_delivered_to_subscribers_only(
    admin_client: Any,
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    public_dns: None,
    received: Endpoint,
    django_capture_on_commit_callbacks: Any,
) -> None:
    _hook(admin_client)
    _hook(admin_client, name="Other", events=["evidence.expired"])
    _act(client_for(people["manager"]), assignment, "start", django_capture_on_commit_callbacks)
    assert len(received) == 1
    body = json.loads(received[0].content)
    assert body["event"] == "assignment.started"
    assert body["assignment"]["id"] == str(assignment.pk)
    assert body["link"].endswith("/my-assignments")
    assert WebhookDelivery.objects.get().status == "delivered"


def test_failing_endpoint_is_retried_then_failed(
    admin_client: Any, public_dns: None, received: Endpoint, settings: Any
) -> None:
    settings.WEBHOOK_ATTEMPTS = 3
    received.status = 500
    hook = Webhook.objects.get(pk=_hook(admin_client)["id"])
    delivery = WebhookDelivery.objects.create(webhook=hook, event="assignment.started", payload={"a": 1})

    tasks.deliver_webhook(str(delivery.pk))
    delivery.refresh_from_db()
    assert (delivery.status, delivery.attempts, delivery.response_status) == ("pending", 1, 500)
    assert "HTTP 500" in delivery.error

    tasks.deliver_webhook(str(delivery.pk))
    tasks.deliver_webhook(str(delivery.pk))
    delivery.refresh_from_db()
    assert (delivery.status, delivery.attempts) == ("failed", 3)
    tasks.deliver_webhook(str(delivery.pk))  # nothing more once failed
    assert len(received) == 3


# --- 4. the daily jobs ----------------------------------------------------------------------------


def test_expired_evidence_is_marked_and_owners_told(
    corp: Any, people: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    today = clock.today()
    old = Evidence.objects.create(
        name="Old policy", folder=corp, expiry_date=today - datetime.timedelta(days=1)
    )
    old.owner.set([people["auditee"]])
    fresh = Evidence.objects.create(name="New policy", folder=corp, expiry_date=today)
    with django_capture_on_commit_callbacks(execute=True):
        assert tasks.mark_expired_evidence() == 1
    old.refresh_from_db()
    fresh.refresh_from_db()
    assert old.status == Evidence.Status.EXPIRED
    assert fresh.status != Evidence.Status.EXPIRED
    note = Notification.objects.get(user=people["auditee"])
    assert (note.kind, note.link) == ("evidence.expired", f"/evidences/{old.pk}")
    with django_capture_on_commit_callbacks(execute=True):
        assert tasks.mark_expired_evidence() == 0  # already stored as expired


def test_overdue_digest_lists_each_owners_controls(
    corp: Any, people: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    today = clock.today()
    late = today - datetime.timedelta(days=3)
    mine = AppliedControl.objects.create(name="MFA rollout", folder=corp, eta=late)
    mine.owner.set([people["auditee"]])
    theirs = AppliedControl.objects.create(name="Backups", folder=corp, eta=late)
    theirs.owner.set([people["bystander"]])
    on_time = AppliedControl.objects.create(name="Logging", folder=corp, eta=today)
    on_time.owner.set([people["auditee"]])
    done = AppliedControl.objects.create(
        name="Policy", folder=corp, eta=late, status=next(iter(AppliedControl.DONE_STATUSES))
    )
    done.owner.set([people["auditee"]])

    with django_capture_on_commit_callbacks(execute=True):
        assert tasks.send_overdue_digest() == 2
    note = Notification.objects.get(user=people["auditee"])
    assert note.title == "1 applied control overdue"
    assert "MFA rollout" in note.body and "Backups" not in note.body and "Logging" not in note.body
    assert note.link == "/applied-controls?overdue=true"
    assert "Backups" in Notification.objects.get(user=people["bystander"]).body


def test_a_broken_notifier_never_fails_the_transition(
    assignment: Any,
    people: dict[str, Any],
    client_for: Any,
    monkeypatch: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    from notifications import events

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("notifier down")

    monkeypatch.setattr(events, "emit", boom)
    res = _act(client_for(people["manager"]), assignment, "start", django_capture_on_commit_callbacks)
    assert res.data["status"] == S.IN_PROGRESS
