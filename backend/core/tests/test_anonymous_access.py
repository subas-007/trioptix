"""P5 (pen test): no API route answers a visitor who is not signed in, except the public ones.

The third-party overview once named only its feature-flag check, which replaced the default
sign-in check: it answered anonymous calls. This sweep calls every route the API documents, with
every method, as a visitor, and fails on any answer that is not a refusal.
"""

from __future__ import annotations

import re
import uuid

import pytest
from drf_spectacular.generators import EndpointEnumerator
from rest_framework.permissions import AllowAny
from rest_framework.test import APIClient

from core.api import FeatureFlagRequired

# Views that are public on purpose, each guarded in another way: a single-use or hashed token
# in the body, the sign-in steps themselves, or health checks that return no data.
PUBLIC = {
    "HealthView",
    "ReadyView",
    "LoginView",
    "FirstRunView",
    "PasswordResetView",
    "PasswordResetConfirmView",
    "InvitationPreviewView",
    "InvitationAcceptView",
    "ProvidersView",
    "OidcStartView",
    "OidcFinishView",
    "SamlStartView",
    "SamlAcsView",
    "ExchangeView",
    "SamlMetadataView",
    "LoginVerifyView",
    "LoginSecurityKeyOptionsView",
    "LoginEnrollView",
    "LoginEnrollConfirmView",
    "EvidenceRequestPreviewView",
    "EvidenceRequestUploadView",
    "AuditShareOpenView",
    "AuditShareFileView",
    "QuestionnaireLinkView",
    "QuestionnaireSaveView",
    "QuestionnaireUploadView",
    "QuestionnaireRemoveFileView",
}
REFUSED = {401, 403, 404, 405}


def _endpoints() -> list[tuple[str, str, type]]:
    return [
        (path, method, callback.cls) for path, _, method, callback in EndpointEnumerator().get_api_endpoints()
    ]


def _declares_public(cls: type) -> bool:
    return any(
        p is AllowAny or (isinstance(p, type) and issubclass(p, AllowAny)) for p in cls.permission_classes
    )


def test_only_the_listed_views_are_public():
    declared = {cls.__name__ for _, _, cls in _endpoints() if _declares_public(cls)}
    assert declared == PUBLIC, "A view became public or stopped being public: update PUBLIC on purpose."


@pytest.mark.django_db
def test_every_other_route_refuses_a_visitor(monkeypatch):
    # Switched-off modules answer 403 before anything else; switch them all on, so only sign-in is tested.
    monkeypatch.setattr(FeatureFlagRequired, "has_permission", lambda self, request, view: True)
    client = APIClient()
    answered = []
    for path, method, cls in _endpoints():
        if cls.__name__ in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
        resp = client.generic(method, url, data="{}", content_type="application/json")
        if resp.status_code not in REFUSED:
            answered.append(f"{method} {path} ({cls.__name__}) = {resp.status_code}")
    assert not answered, "Routes answering a visitor who is not signed in:\n" + "\n".join(answered)


@pytest.mark.django_db
def test_the_api_schema_needs_a_sign_in(make_user):
    assert APIClient().get("/api/schema/").status_code == 401
    client = APIClient()
    client.force_authenticate(make_user())
    assert client.get("/api/schema/").status_code == 200
