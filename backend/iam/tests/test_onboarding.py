"""R2-2 (docs/13 exit gate): password reset by email, invitations, and teams."""

from __future__ import annotations

import datetime
import re
from typing import Any

import pytest
from django.core import mail
from django.utils import timezone
from knox.models import AuthToken
from rest_framework.test import APIClient

from conftest import PASSWORD, grant
from core.compliance import create_audit
from core.models import AppliedControl, Perimeter, RequirementAssessment
from iam.models import Invitation, Team, User, UserGroup
from library import services
from library.models import Framework, StoredLibrary
from notifications import tasks
from notifications.models import Notification

pytestmark = pytest.mark.django_db

LOCMEM = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
NEW_PASSWORD = "Another-Long-Pass-2027!"
RESET = "/api/iam/password-reset/"
CONFIRM = "/api/iam/password-reset/confirm/"
INV = "/api/iam/invitations/"
DEMO_URN = "urn:demo:risk:library:demo-security-baseline"


@pytest.fixture
def mail_on(settings: Any) -> None:
    settings.MAIL_ENABLED, settings.MAILERS = True, LOCMEM


def _link(body: str, prefix: str) -> str:
    found = re.search(rf"https?://[^\s]+({prefix}[^\s]+)", body)
    assert found, body
    return found.group(1)


# --- password reset ----------------------------------------------------------------------------------


def test_reset_available_only_with_mail(settings: Any) -> None:
    settings.MAIL_ENABLED = False
    assert APIClient().get(RESET).json() == {"available": False}
    settings.MAIL_ENABLED = True
    assert APIClient().get(RESET).json() == {"available": True}


def test_reset_same_answer_for_known_and_unknown(
    make_user: Any, mail_on: None, django_capture_on_commit_callbacks: Any
) -> None:
    user = make_user()
    with django_capture_on_commit_callbacks(execute=True):
        known = APIClient().post(RESET, {"email": user.email.upper()}, format="json")
        unknown = APIClient().post(RESET, {"email": "nobody@example.test"}, format="json")
    assert known.status_code == unknown.status_code == 202
    assert known.content == unknown.content
    assert [m.to for m in mail.outbox] == [[user.email]]


def test_reset_link_sets_password_once_and_signs_out(
    make_user: Any, mail_on: None, client_for: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user = make_user()
    client_for(user)  # an open session
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post(RESET, {"email": user.email}, format="json")
    _, _, uid, token = _link(mail.outbox[0].body, "/reset-password/").split("/")[:4]

    weak = APIClient().post(CONFIRM, {"uid": uid, "token": token, "new_password": "short"}, format="json")
    assert weak.status_code == 400 and "new_password" in weak.json()

    ok = APIClient().post(CONFIRM, {"uid": uid, "token": token, "new_password": NEW_PASSWORD}, format="json")
    assert ok.status_code == 204, ok.content
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert not AuthToken.objects.filter(user=user).exists()

    # Used: the password changed, so the same link no longer works.
    again = APIClient().post(
        CONFIRM, {"uid": uid, "token": token, "new_password": PASSWORD + "x"}, format="json"
    )
    assert again.status_code == 400 and "token" in again.json()


def test_reset_link_expires(
    make_user: Any, mail_on: None, settings: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user = make_user()
    with django_capture_on_commit_callbacks(execute=True):
        APIClient().post(RESET, {"email": user.email}, format="json")
    _, _, uid, token = _link(mail.outbox[0].body, "/reset-password/").split("/")[:4]
    settings.PASSWORD_RESET_TIMEOUT = -1  # every link is now past its time
    res = APIClient().post(CONFIRM, {"uid": uid, "token": token, "new_password": NEW_PASSWORD}, format="json")
    assert res.status_code == 400


def test_reset_rejects_garbage_and_inactive(make_user: Any) -> None:
    for uid, token in [("x", "y"), ("", "1-2"), ("Zm9v", "abc-def")]:
        res = APIClient().post(
            CONFIRM, {"uid": uid or "x", "token": token, "new_password": NEW_PASSWORD}, format="json"
        )
        assert res.status_code == 400
    user = make_user()
    from iam.onboarding import reset_path

    _, _, uid, token = reset_path(user).split("/")
    user.is_active = False
    user.save(update_fields=["is_active"])
    res = APIClient().post(CONFIRM, {"uid": uid, "token": token, "new_password": NEW_PASSWORD}, format="json")
    assert res.status_code == 400


def test_reset_requests_are_throttled(make_user: Any, mail_on: None, settings: Any) -> None:
    settings.PASSWORD_RESET_MAX_REQUESTS = 2
    for _ in range(2):
        assert APIClient().post(RESET, {"email": "a@example.test"}, format="json").status_code == 202
    assert APIClient().post(RESET, {"email": "a@example.test"}, format="json").status_code == 429


# --- invitations --------------------------------------------------------------------------------------


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


def _group(domain: Any, role: str = "Analyst") -> UserGroup:
    return UserGroup.objects.get(folder=domain, name=f"{domain.name} - {role}")


def test_invite_accept_signs_in_and_joins_group(
    admin_client: APIClient, corp: Any, mail_on: None, django_capture_on_commit_callbacks: Any
) -> None:
    group = _group(corp)
    with django_capture_on_commit_callbacks(execute=True):
        res = admin_client.post(
            INV, {"email": "New.Person@Example.test", "user_group": str(group.pk)}, format="json"
        )
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["emailed"] is True and body["invitation"]["state"] == "pending"
    token = body["accept_url"].rsplit("/invite/", 1)[1]
    assert mail.outbox[0].to == ["new.person@example.test"]
    assert f"/invite/{token}" in mail.outbox[0].body
    # Only the digest is stored; the list never shows the token.
    assert token not in str(admin_client.get(INV).json())
    assert not Invitation.objects.filter(token_digest=token).exists()

    preview = APIClient().post("/api/iam/invitation/preview/", {"token": token}, format="json")
    assert preview.json()["group"] == group.name and preview.json()["email"] == "new.person@example.test"

    accept = APIClient().post(
        "/api/iam/invitation/accept/",
        {"token": token, "password": NEW_PASSWORD, "first_name": "New", "last_name": "Person"},
        format="json",
    )
    assert accept.status_code == 201, accept.content
    user = User.objects.get(email="new.person@example.test")
    assert user.user_groups.filter(pk=group.pk).exists() and user.check_password(NEW_PASSWORD)
    me = APIClient()
    me.credentials(HTTP_AUTHORIZATION=f"Token {accept.json()['token']}")
    assert me.get("/api/iam/current-user/").json()["email"] == user.email

    # Used: the link is refused now.
    reuse = APIClient().post(
        "/api/iam/invitation/accept/", {"token": token, "password": NEW_PASSWORD}, format="json"
    )
    assert reuse.status_code == 400
    assert (
        APIClient().post("/api/iam/invitation/preview/", {"token": token}, format="json").status_code == 404
    )


def test_invite_without_mail_returns_link(admin_client: APIClient, corp: Any, settings: Any) -> None:
    settings.MAIL_ENABLED = False
    res = admin_client.post(
        INV, {"email": "x@example.test", "user_group": str(_group(corp).pk)}, format="json"
    )
    assert res.status_code == 201 and res.json()["emailed"] is False
    assert "/invite/" in res.json()["accept_url"]


def test_expired_invitation_is_refused_until_resent(
    admin_client: APIClient, corp: Any, settings: Any
) -> None:
    settings.MAIL_ENABLED = False
    res = admin_client.post(
        INV, {"email": "late@example.test", "user_group": str(_group(corp).pk)}, format="json"
    )
    token = res.json()["accept_url"].rsplit("/invite/", 1)[1]
    Invitation.objects.update(expires_at=timezone.now() - datetime.timedelta(minutes=1))
    late = APIClient().post(
        "/api/iam/invitation/accept/", {"token": token, "password": NEW_PASSWORD}, format="json"
    )
    assert late.status_code == 400
    inv = Invitation.objects.get()
    assert admin_client.get(f"{INV}{inv.pk}/").json()["state"] == "expired"

    resent = admin_client.post(f"{INV}{inv.pk}/resend/")
    assert resent.status_code == 200, resent.content
    fresh = resent.json()["accept_url"].rsplit("/invite/", 1)[1]
    old = APIClient().post("/api/iam/invitation/preview/", {"token": token}, format="json")
    assert old.status_code == 404
    ok = APIClient().post(
        "/api/iam/invitation/accept/", {"token": fresh, "password": NEW_PASSWORD}, format="json"
    )
    assert ok.status_code == 201


def test_invite_validation(admin_client: APIClient, corp: Any, make_user: Any, settings: Any) -> None:
    settings.MAIL_ENABLED = False
    group = str(_group(corp).pk)
    existing = make_user()
    has = admin_client.post(INV, {"email": existing.email.upper(), "user_group": group}, format="json")
    assert has.status_code == 400 and "already has an account" in str(has.json())
    assert (
        admin_client.post(INV, {"email": "dup@example.test", "user_group": group}, format="json").status_code
        == 201
    )
    dup = admin_client.post(INV, {"email": "dup@example.test", "user_group": group}, format="json")
    assert dup.status_code == 400 and "pending invitation" in str(dup.json())


def test_domain_manager_invites_into_own_domain_only(
    corp: Any, make_domain: Any, make_user: Any, client_for: Any, root: Any, settings: Any
) -> None:
    settings.MAIL_ENABLED = False
    other = make_domain("Other")
    manager, analyst = make_user(), make_user()
    grant(manager, corp, "Domain manager")
    grant(analyst, corp, "Analyst")
    mgr = client_for(manager)
    assert (
        mgr.post(
            INV, {"email": "a@example.test", "user_group": str(_group(corp).pk)}, format="json"
        ).status_code
        == 201
    )
    # Another domain's group is not visible: the link gate answers 400; the root's administrators 403.
    assert mgr.post(
        INV, {"email": "b@example.test", "user_group": str(_group(other).pk)}, format="json"
    ).status_code in (
        400,
        403,
    )
    admins = UserGroup.objects.get(folder=root, name="Administrators")
    assert mgr.post(
        INV, {"email": "c@example.test", "user_group": str(admins.pk)}, format="json"
    ).status_code in (
        400,
        403,
    )
    assert Invitation.objects.count() == 1
    # Analysts do not invite, and do not see invitations.
    ana = client_for(analyst)
    assert (
        ana.post(
            INV, {"email": "d@example.test", "user_group": str(_group(corp).pk)}, format="json"
        ).status_code
        == 403
    )
    assert ana.get(INV).json()["count"] == 0
    # Revoking is deleting.
    inv = Invitation.objects.get()
    assert mgr.delete(f"{INV}{inv.pk}/").status_code == 204


# --- teams --------------------------------------------------------------------------------------------


@pytest.fixture
def world(corp: Any, make_user: Any) -> dict[str, Any]:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    audit = create_audit({"name": "Team audit", "perimeter": perimeter, "framework": Framework.objects.get()})
    manager, member, outsider = make_user(), make_user(), make_user()
    grant(manager, corp, "Domain manager")
    grant(member, corp, "Auditee")
    grant(outsider, corp, "Auditee")
    team = Team.objects.create(name="Network team", folder=corp)
    team.members.set([member])
    items = list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)[:2]
    )
    return {
        "audit": audit,
        "manager": manager,
        "member": member,
        "outsider": outsider,
        "team": team,
        "items": items,
    }


def test_team_assignment_reaches_members_only(
    world: dict[str, Any], client_for: Any, django_capture_on_commit_callbacks: Any
) -> None:
    mgr = client_for(world["manager"])
    created = mgr.post(
        "/api/requirement-assignments/",
        {
            "compliance_assessment": str(world["audit"].pk),
            "teams": [str(world["team"].pk)],
            "requirement_assessments": [str(r.pk) for r in world["items"]],
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    pk = created.json()["id"]
    with django_capture_on_commit_callbacks(execute=True):
        assert mgr.post(f"/api/requirement-assignments/{pk}/start/").status_code == 200

    member, outsider = client_for(world["member"]), client_for(world["outsider"])
    assert [a["id"] for a in member.get("/api/requirement-assignments/mine/").json()] == [pk]
    assert member.get(f"/api/requirement-assessments/{world['items'][0].pk}/").status_code == 200
    assert outsider.get("/api/requirement-assignments/mine/").json() == []
    assert outsider.get(f"/api/requirement-assessments/{world['items'][0].pk}/").status_code == 404
    assert outsider.get(f"/api/compliance-assessments/{world['audit'].pk}/").status_code == 404
    assert Notification.objects.filter(user=world["member"], kind="assignment.started").count() == 1
    assert not Notification.objects.filter(user=world["outsider"]).exists()

    # A member edits and submits, as an assignee would.
    patch = member.patch(
        f"/api/requirement-assessments/{world['items'][0].pk}/", {"result": "compliant"}, format="json"
    )
    assert patch.status_code == 200, patch.content
    RequirementAssessment.objects.filter(pk__in=[r.pk for r in world["items"]]).update(result="compliant")
    assert member.post(f"/api/requirement-assignments/{pk}/submit/").status_code == 200
    assert outsider.post(f"/api/requirement-assignments/{pk}/submit/").status_code == 404

    # Leaving the team ends the access.
    world["team"].members.remove(world["member"])
    assert member.get(f"/api/requirement-assessments/{world['items'][0].pk}/").status_code == 404


def test_assignment_needs_a_person_or_a_team(world: dict[str, Any], client_for: Any) -> None:
    res = client_for(world["manager"]).post(
        "/api/requirement-assignments/",
        {
            "compliance_assessment": str(world["audit"].pk),
            "requirement_assessments": [str(world["items"][0].pk)],
        },
        format="json",
    )
    assert res.status_code == 400 and "assignees" in res.json()


def test_team_owner_gets_the_overdue_digest(
    world: dict[str, Any], corp: Any, django_capture_on_commit_callbacks: Any
) -> None:
    ctl = AppliedControl.objects.create(
        name="Patch servers", folder=corp, eta=datetime.date(2020, 1, 1), status="in_progress"
    )
    ctl.owner_teams.set([world["team"]])
    ctl.owner.set([world["member"]])  # also an owner directly: still one line, one digest
    with django_capture_on_commit_callbacks(execute=True):
        tasks.send_overdue_digest(datetime.date(2026, 1, 1))
    notes = Notification.objects.filter(user=world["member"], kind="controls.overdue.digest")
    assert notes.count() == 1 and notes.get().body.count("Patch servers") == 1


def test_teams_crud_follows_the_matrix(corp: Any, make_domain: Any, make_user: Any, client_for: Any) -> None:
    other = make_domain("Other")
    manager, analyst = make_user(), make_user()
    grant(manager, corp, "Domain manager")
    grant(analyst, corp, "Analyst")
    mgr, ana = client_for(manager), client_for(analyst)
    made = mgr.post(
        "/api/teams/", {"name": "Ops", "folder": str(corp.pk), "members": [str(analyst.pk)]}, format="json"
    )
    assert made.status_code == 201, made.content
    dup = mgr.post("/api/teams/", {"name": "ops", "folder": str(corp.pk)}, format="json")
    assert dup.status_code == 400
    assert mgr.post("/api/teams/", {"name": "Ops", "folder": str(other.pk)}, format="json").status_code == 403
    assert ana.get("/api/teams/").json()["count"] == 1
    assert ana.post("/api/teams/", {"name": "Mine", "folder": str(corp.pk)}, format="json").status_code == 403
    tid = made.json()["id"]
    assert ana.patch(f"/api/teams/{tid}/", {"name": "X"}, format="json").status_code == 403
    assert mgr.delete(f"/api/teams/{tid}/").status_code == 204
