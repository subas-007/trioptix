"""R3-1 exit gate 4: SCIM provisioning (docs/14-R3-Plan.md).

Create, find by filter, patch and deactivate a user; group membership follows; the SCIM token
works only under /scim/v2/, and other tokens do not work there.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from iam.models import ScimToken, SignInSettings, Team, User, UserGroup

pytestmark = pytest.mark.django_db

BASE = "/api/scim/v2"
SCIM = "application/scim+json"


@pytest.fixture
def token(admin_client: Any) -> str:
    res = admin_client.post("/api/iam/scim-tokens/", {"name": "Okta"}, format="json")
    assert res.status_code == 201 and res.data["token"].startswith("scim_")
    assert not ScimToken.objects.filter(digest=res.data["token"]).exists()  # only the hash is kept
    listed = admin_client.get("/api/iam/scim-tokens/").data
    assert [t["name"] for t in listed] == ["Okta"] and "token" not in listed[0]
    return res.data["token"]


@pytest.fixture
def idp(token: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def _post(client: APIClient, path: str, body: dict[str, Any]) -> Any:
    return client.generic(
        "POST", f"{BASE}{path}", data=__import__("json").dumps(body), content_type=SCIM, HTTP_ACCEPT=SCIM
    )


def _patch(client: APIClient, path: str, ops: list[dict[str, Any]]) -> Any:
    body = {"schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"], "Operations": ops}
    return client.generic("PATCH", f"{BASE}{path}", data=__import__("json").dumps(body), content_type=SCIM)


def test_user_lifecycle(idp: APIClient, admin_client: Any) -> None:
    group = UserGroup.objects.filter(builtin=True).first()
    admin_client.patch("/api/iam/sign-in-settings/", {"sso_default_group": str(group.pk)}, format="json")
    created = _post(
        idp,
        "/Users",
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
            "userName": "Dana@Example.test",
            "externalId": "00u1",
            "name": {"givenName": "Dana", "familyName": "Lee"},
            "active": True,
        },
    )
    assert created.status_code == 201, created.content
    assert created["Content-Type"].startswith(SCIM)
    body = created.json()
    assert body["userName"] == "dana@example.test" and body["externalId"] == "00u1"
    user = User.objects.get(email="dana@example.test")
    assert user.source == "scim" and not user.has_usable_password() and group in user.user_groups.all()

    # Again: a conflict.
    assert _post(idp, "/Users", {"userName": "dana@example.test"}).status_code == 409

    found = idp.get(f"{BASE}/Users", {"filter": 'userName eq "DANA@example.test"'}).json()
    assert found["totalResults"] == 1 and found["Resources"][0]["id"] == str(user.pk)
    assert idp.get(f"{BASE}/Users", {"filter": 'externalId eq "00u1"'}).json()["totalResults"] == 1
    assert idp.get(f"{BASE}/Users", {"filter": 'title co "x"'}).status_code == 400

    patched = _patch(
        idp,
        f"/Users/{user.pk}",
        [
            {"op": "replace", "path": "name.familyName", "value": "Lee-Smith"},
            {"op": "replace", "value": {"active": False}},
        ],
    )
    assert patched.status_code == 200, patched.content
    user.refresh_from_db()
    assert user.last_name == "Lee-Smith" and user.is_active is False

    _patch(idp, f"/Users/{user.pk}", [{"op": "replace", "path": "active", "value": True}])
    assert idp.delete(f"{BASE}/Users/{user.pk}").status_code == 204
    user.refresh_from_db()
    assert user.is_active is False and User.objects.filter(pk=user.pk).exists()  # deactivated, kept
    assert idp.get(f"{BASE}/Users/00000000-0000-0000-0000-000000000000").status_code == 404


def test_groups_are_teams(idp: APIClient, make_user: Any) -> None:
    ana, bob = make_user("ana@example.test"), make_user("bob@example.test")
    created = _post(idp, "/Groups", {"displayName": "Security", "members": [{"value": str(ana.pk)}]})
    assert created.status_code == 201, created.content
    team = Team.objects.get(name="Security")
    assert list(team.members.all()) == [ana]

    _patch(idp, f"/Groups/{team.pk}", [{"op": "add", "path": "members", "value": [{"value": str(bob.pk)}]}])
    assert set(team.members.all()) == {ana, bob}
    _patch(idp, f"/Groups/{team.pk}", [{"op": "remove", "path": f'members[value eq "{ana.pk}"]'}])
    assert list(team.members.all()) == [bob]
    _patch(idp, f"/Groups/{team.pk}", [{"op": "replace", "path": "displayName", "value": "SecOps"}])
    team.refresh_from_db()
    assert team.name == "SecOps"
    assert idp.get(f"{BASE}/Groups", {"filter": 'displayName eq "SecOps"'}).json()["totalResults"] == 1
    unknown = _patch(
        idp,
        f"/Groups/{team.pk}",
        [{"op": "add", "path": "members", "value": [{"value": "00000000-0000-0000-0000-000000000000"}]}],
    )
    assert unknown.status_code == 400
    assert idp.delete(f"{BASE}/Groups/{team.pk}").status_code == 204
    assert not Team.objects.filter(pk=team.pk).exists()


def test_the_scim_token_works_only_here(token: str, admin_user: Any, client_for: Any) -> None:
    bearer = APIClient()
    bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert bearer.get("/api/users/").status_code == 401
    assert bearer.get("/api/iam/current-user/").status_code == 401
    as_token = APIClient()
    as_token.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    assert as_token.get("/api/users/").status_code == 401
    # A session token does not work for SCIM, an administrator's included.
    assert client_for(admin_user).get(f"{BASE}/Users").status_code == 401
    assert APIClient().get(f"{BASE}/Users").status_code == 401
    wrong = APIClient()
    wrong.credentials(HTTP_AUTHORIZATION="Bearer scim_nope")
    assert wrong.get(f"{BASE}/Users").status_code == 401
    assert bearer.get(f"{BASE}/ServiceProviderConfig").status_code == 200
    assert bearer.get(f"{BASE}/Users/").status_code == 200  # trailing slash too


def test_tokens_are_for_administrators(
    make_user: Any, client_for: Any, admin_client: Any, token: str
) -> None:
    client = client_for(make_user())
    assert client.get("/api/iam/scim-tokens/").status_code == 403
    assert client.post("/api/iam/scim-tokens/", {"name": "x"}, format="json").status_code == 403
    row = ScimToken.objects.get()
    assert admin_client.delete(f"/api/iam/scim-tokens/{row.pk}/").status_code == 204
    revoked = APIClient()
    revoked.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert revoked.get(f"{BASE}/Users").status_code == 401


def test_teams_go_in_the_chosen_folder(idp: APIClient, make_domain: Any, admin_client: Any) -> None:
    corp = make_domain("Corp")
    row = SignInSettings.load()
    row.scim_team_folder = corp
    row.save()
    assert _post(idp, "/Groups", {"displayName": "Corp team"}).status_code == 201
    assert Team.objects.get(name="Corp team").folder == corp
