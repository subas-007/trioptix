"""AT-AUTH-* (LG-01, LG-02, FR-AUTH-01…12)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from knox.models import AuthToken
from rest_framework.test import APIClient

from conftest import PASSWORD, grant
from iam.models import PersonalAccessToken, User

pytestmark = pytest.mark.django_db

LOGIN = "/api/iam/login/"


def _login(email: str, password: str, ip: str = "10.0.0.1") -> object:
    return APIClient().post(LOGIN, {"email": email, "password": password}, format="json", REMOTE_ADDR=ip)


# --- LG-01 ----------------------------------------------------------------------


def test_login_success_returns_token_and_expiry(make_user):
    make_user("ana@example.test")
    resp = _login("ANA@example.test", PASSWORD)  # case-insensitive email
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"token", "expiry"} and len(body["token"]) >= 32


@pytest.mark.parametrize("case", ["unknown_user", "inactive", "wrong_password"])
def test_login_failures_are_identical(make_user, case):
    make_user("ana@example.test", is_active=(case != "inactive"))
    email = "nobody@example.test" if case == "unknown_user" else "ana@example.test"
    password = "wrong-password-123" if case == "wrong_password" else PASSWORD
    resp = _login(email, password)
    assert resp.status_code == 400
    assert resp.content == b'{"non_field_errors":["Invalid credentials."]}'


def test_sixth_failure_is_throttled_and_success_resets(make_user):
    make_user("ana@example.test")
    for _ in range(settings.LOGIN_MAX_FAILURES):
        assert _login("ana@example.test", "bad-password-000").status_code == 400
    assert _login("ana@example.test", PASSWORD).status_code == 429  # checked first, even with good password
    assert _login("ana@example.test", PASSWORD, ip="10.0.0.2").status_code == 200  # per IP+email


def test_throttle_counts_the_visitor_behind_the_web_app(make_user):
    """R3-0: calls through the web app share one connection; the forwarded hop tells visitors apart."""
    make_user("ana@example.test")

    def via_web_app(password: str, forwarded: str) -> int:
        return (
            APIClient()
            .post(
                LOGIN,
                {"email": "ana@example.test", "password": password},
                format="json",
                REMOTE_ADDR="172.18.0.5",
                HTTP_X_FORWARDED_FOR=forwarded,
            )
            .status_code
        )

    for _ in range(settings.LOGIN_MAX_FAILURES):
        assert via_web_app("bad-password-000", "203.0.113.7") == 400
    assert via_web_app(PASSWORD, "203.0.113.7") == 429
    # Another visitor behind the same web app is not blocked by the first one's failures...
    assert via_web_app(PASSWORD, "198.51.100.2") == 200
    # ...and a forged first hop does not get the blocked visitor out: the last hop counts.
    assert via_web_app(PASSWORD, "198.51.100.9, 203.0.113.7") == 429


def test_success_resets_failure_counter(make_user):
    make_user("ana@example.test")
    for _ in range(settings.LOGIN_MAX_FAILURES - 1):
        _login("ana@example.test", "bad-password-000")
    assert _login("ana@example.test", PASSWORD).status_code == 200
    for _ in range(settings.LOGIN_MAX_FAILURES):
        assert _login("ana@example.test", "bad-password-000").status_code == 400


def test_one_client_spraying_many_accounts_is_stopped(make_user, settings):
    """P5 (pen test): one password tried on many accounts from one address."""
    settings.LOGIN_MAX_FAILURES_PER_CLIENT = 6
    make_user("ana@example.test")
    for i in range(6):  # unknown and real addresses count alike
        assert _login(f"user{i}@example.test", "Winter-2026-pass").status_code == 400
    assert _login("ana@example.test", PASSWORD).status_code == 429
    assert _login("ana@example.test", PASSWORD, ip="10.0.0.2").status_code == 200  # other clients unaffected


def test_guesses_shared_out_over_many_clients_are_stopped(make_user, settings):
    """P5: many addresses taking turns at one account; a sign-in in between gives no new tries."""
    settings.LOGIN_MAX_FAILURES_PER_ACCOUNT = 8
    make_user("ana@example.test")
    for i in range(4):
        assert _login("ana@example.test", "bad-password-000", ip=f"10.1.0.{i}").status_code == 400
    assert _login("ana@example.test", PASSWORD, ip="10.9.9.9").status_code == 200
    for i in range(4, 8):
        assert _login("ana@example.test", "bad-password-000", ip=f"10.1.0.{i}").status_code == 400
    assert _login("ana@example.test", PASSWORD, ip="10.2.0.1").status_code == 429
    # The same refusal for an address with no account: the limit does not reveal who exists.
    for i in range(8):
        _login("ghost@example.test", "bad-password-000", ip=f"10.3.0.{i}")
    assert _login("ghost@example.test", "bad-password-000", ip="10.4.0.1").status_code == 429


def test_change_password_guesses_count_against_the_account(make_user, settings):
    """P5: a stolen session cannot guess the current password without limit."""
    settings.LOGIN_MAX_FAILURES_PER_ACCOUNT = 3
    user = make_user("ana@example.test")
    client = APIClient()
    client.force_authenticate(user)
    url = "/api/iam/change-password/"
    for _ in range(3):
        resp = client.post(
            url, {"old_password": "guess-0000-x", "new_password": "N3w-Pass-2026-x"}, format="json"
        )
        assert resp.status_code == 400
    resp = client.post(url, {"old_password": PASSWORD, "new_password": "N3w-Pass-2026-x"}, format="json")
    assert resp.status_code == 429


def test_argon2_is_the_hasher(make_user):
    assert make_user().password.startswith("argon2")


# --- LG-02 ------------------------------------------------------------------------------


def test_first_run_creates_admin_once(db):
    client = APIClient()
    assert client.get("/api/iam/first-run/").json() == {"available": True}
    resp = client.post(
        "/api/iam/first-run/", {"email": "Root@Example.test", "password": PASSWORD}, format="json"
    )
    assert resp.status_code == 201 and "token" in resp.json()
    admin = User.objects.get()
    assert admin.email == "root@example.test" and admin.is_superuser
    again = client.post(
        "/api/iam/first-run/", {"email": "x@example.test", "password": PASSWORD}, format="json"
    )
    assert again.status_code == 403
    assert client.get("/api/iam/first-run/").json() == {"available": False}


def test_first_run_rejects_weak_password(db):
    resp = APIClient().post(
        "/api/iam/first-run/", {"email": "a@example.test", "password": "short"}, format="json"
    )
    assert resp.status_code == 400 and "password" in resp.json()
    assert not User.objects.exists()


def test_first_run_admin_can_manage_users(db):
    token = (
        APIClient()
        .post("/api/iam/first-run/", {"email": "a@example.test", "password": PASSWORD}, format="json")
        .json()["token"]
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    me = client.get("/api/iam/current-user/").json()
    assert me["is_admin"] is True and "Administrator" in me["roles"]


# --- sessions ------------------------------------------------------------------------


def test_unauthenticated_is_401():
    resp = APIClient().get("/api/folders/")
    assert resp.status_code == 401
    assert resp.json() == {"detail": "Authentication credentials were not provided."}


def test_logout_revokes_token(make_user):
    make_user("ana@example.test")
    token = _login("ana@example.test", PASSWORD).json()["token"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    assert client.post("/api/iam/logout/").status_code == 204
    assert client.get("/api/iam/current-user/").status_code == 401


def test_bearer_scheme_is_rejected(make_user):
    make_user("ana@example.test")
    token = _login("ana@example.test", PASSWORD).json()["token"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get("/api/iam/current-user/").status_code == 401


def test_deactivation_revokes_all_tokens(make_user, admin_client):
    user = make_user("ana@example.test")
    token = _login("ana@example.test", PASSWORD).json()["token"]
    resp = admin_client.post(f"/api/users/{user.pk}/deactivate/")
    assert resp.status_code == 200 and resp.json()["is_active"] is False
    assert AuthToken.objects.filter(user=user).count() == 0
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    assert client.get("/api/iam/current-user/").status_code == 401


def test_cannot_deactivate_self(admin_user, admin_client):
    assert admin_client.post(f"/api/users/{admin_user.pk}/deactivate/").status_code == 403


def test_token_ttl_and_capped_auto_refresh(make_user):
    user = make_user("ana@example.test")
    token = _login("ana@example.test", PASSWORD).json()["token"]
    instance = AuthToken.objects.get(user=user)
    ttl = (instance.expiry - instance.created).total_seconds()
    assert abs(ttl - settings.AUTH_TOKEN_TTL) < 5
    # Near the end of the refresh window: renewal must stop at created + AUTO_REFRESH_TTL.
    now = timezone.now()
    created = now - timedelta(seconds=settings.AUTH_TOKEN_AUTO_REFRESH_TTL - 600)
    AuthToken.objects.filter(pk=instance.pk).update(created=created, expiry=now + timedelta(seconds=30))
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    assert client.get("/api/iam/current-user/").status_code == 200
    instance.refresh_from_db()
    cap = created + timedelta(seconds=settings.AUTH_TOKEN_AUTO_REFRESH_TTL)
    assert instance.expiry > now + timedelta(seconds=30)  # refreshed
    assert abs((instance.expiry - cap).total_seconds()) < 2  # but capped


def test_change_password(make_user, client_for):
    user = make_user()
    client = client_for(user)
    bad = client.post(
        "/api/iam/change-password/", {"old_password": "nope", "new_password": "x"}, format="json"
    )
    assert bad.status_code == 400 and "old_password" in bad.json()
    weak = client.post(
        "/api/iam/change-password/", {"old_password": PASSWORD, "new_password": "short"}, format="json"
    )
    assert weak.status_code == 400 and "new_password" in weak.json()
    ok = client.post(
        "/api/iam/change-password/",
        {"old_password": PASSWORD, "new_password": "A-much-better-passphrase-42"},
        format="json",
    )
    assert ok.status_code == 204
    user.refresh_from_db()
    assert user.check_password("A-much-better-passphrase-42")


# --- personal access tokens ------------------------------------------------------------


def test_pat_lifecycle(make_user, client_for):
    user = make_user()
    client = client_for(user)
    created = client.post("/api/iam/auth-tokens/", {"name": "ci", "expiry_days": 30}, format="json")
    assert created.status_code == 201
    secret = created.json()["token"]
    listed = client.get("/api/iam/auth-tokens/").json()["results"]
    assert [t["name"] for t in listed] == ["ci"] and "token" not in listed[0]

    pat_client = APIClient()
    pat_client.credentials(HTTP_AUTHORIZATION=f"Token {secret}")
    assert pat_client.get("/api/iam/current-user/").status_code == 200
    pat = PersonalAccessToken.objects.get()
    assert pat.last_used_at is not None
    expiry_before = pat.auth_token.expiry
    pat_client.get("/api/iam/current-user/")
    pat.auth_token.refresh_from_db()
    assert pat.auth_token.expiry == expiry_before  # PATs never auto-refresh

    assert client.delete(f"/api/iam/auth-tokens/{pat.pk}/").status_code == 204
    assert pat_client.get("/api/iam/current-user/").status_code == 401


def test_pat_expiry_capped_at_365_days(make_user, client_for):
    resp = client_for(make_user()).post(
        "/api/iam/auth-tokens/", {"name": "x", "expiry_days": 366}, format="json"
    )
    assert resp.status_code == 400


def test_pats_are_owner_only(make_user, client_for):
    alice, bob = make_user(), make_user()
    client_for(alice).post("/api/iam/auth-tokens/", {"name": "mine"}, format="json")
    pat = PersonalAccessToken.objects.get()
    bob_client = client_for(bob)
    assert bob_client.get("/api/iam/auth-tokens/").json()["count"] == 0
    assert bob_client.delete(f"/api/iam/auth-tokens/{pat.pk}/").status_code == 404


# --- current user ------------------------------------------------------------------------


def test_current_user_permission_map(make_user, make_domain, client_for):
    corp = make_domain("Corp")
    user = make_user()
    grant(user, corp, "Analyst")
    body = client_for(user).get("/api/iam/current-user/").json()
    assert body["roles"] == ["Analyst"] and body["is_admin"] is False
    assert str(corp.pk) in body["permissions"]["add_perimeter"]
    assert "add_folder" not in body["permissions"]
    assert set(body) >= {"id", "email", "first_name", "last_name", "preferences"}


def test_preferences_update(make_user, client_for):
    client = client_for(make_user())
    assert (
        client.patch("/api/iam/current-user/", {"preferences": {"theme": "dark"}}, format="json").json()[
            "preferences"
        ]["theme"]
        == "dark"
    )
    assert (
        client.patch("/api/iam/current-user/", {"preferences": {"theme": "neon"}}, format="json").status_code
        == 400
    )


def test_release2_preferences(make_user, client_for):
    """Field Help (request 3) and the product tour (request 5) are remembered per user."""
    client = client_for(make_user())
    body = client.patch(
        "/api/iam/current-user/",
        {"preferences": {"field_help": False, "tour_completed": True}},
        format="json",
    ).json()["preferences"]
    assert body["field_help"] is False and body["tour_completed"] is True and body["theme"] == "system"
    for bad in ({"field_help": "no"}, {"tour_completed": 1}, {"theme": True}):
        assert client.patch("/api/iam/current-user/", {"preferences": bad}, format="json").status_code == 400


def test_env_bootstrap_creates_admin_once(db, settings):
    from django.core.management import call_command

    settings.ADMIN_EMAIL, settings.ADMIN_PASSWORD = "boot@example.test", PASSWORD
    call_command("bootstrap_admin")
    admin = User.objects.get()
    assert admin.is_superuser and admin.check_password(PASSWORD)
    settings.ADMIN_EMAIL = "second@example.test"
    call_command("bootstrap_admin")  # users exist → skipped
    assert User.objects.count() == 1


def test_env_bootstrap_skips_without_env(db, settings):
    from django.core.management import call_command

    settings.ADMIN_EMAIL, settings.ADMIN_PASSWORD = "", ""
    call_command("bootstrap_admin")
    assert not User.objects.exists()


def test_english_only_no_language_preference(make_user, client_for):
    """French was dropped (owner, 2026-12-24): there is no interface language to choose."""
    user = make_user()
    client = client_for(user)
    assert "lang" not in client.get("/api/iam/current-user/").json()["preferences"]
    for lang in ("fr", "en"):
        bad = client.patch("/api/iam/current-user/", {"preferences": {"lang": lang}}, format="json")
        assert bad.status_code == 400


def test_the_migration_drops_a_saved_language(make_user):
    import importlib

    from django.apps import apps

    user = make_user()
    user.preferences = {"lang": "fr", "theme": "dark"}
    user.save(update_fields=["preferences"])
    importlib.import_module("iam.migrations.0006_drop_language_preference").drop_lang(apps, None)
    user.refresh_from_db()
    assert user.preferences == {"theme": "dark"}
