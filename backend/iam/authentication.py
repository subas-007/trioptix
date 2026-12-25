"""Token authentication: knox session tokens + personal access tokens (Spec §4.1, §6.1)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from auditlog.context import auditlog_value
from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from knox.auth import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


def _pat_of(auth_token: Any) -> Any:
    from iam.models import PersonalAccessToken

    try:
        return auth_token.pat
    except PersonalAccessToken.DoesNotExist:
        return None


class TrioptixTokenAuthentication(TokenAuthentication):
    """Session tokens auto-refresh up to AUTO_REFRESH_MAX_TTL; PATs never refresh."""

    def renew_token(self, auth_token: Any) -> None:
        if _pat_of(auth_token) is not None:
            return
        super().renew_token(auth_token)

    def authenticate_credentials(self, token: bytes) -> tuple[Any, Any]:
        user, auth_token = super().authenticate_credentials(token)
        pat = _pat_of(auth_token)
        if pat is not None:
            now = timezone.now()
            if pat.last_used_at is None or now - pat.last_used_at > timedelta(minutes=1):
                type(pat).objects.filter(pk=pat.pk).update(last_used_at=now)
        _set_audit_actor(user)
        return user, auth_token


class PersonalAccessTokenAuthentication(TrioptixTokenAuthentication):
    """R3-5 feeds: a personal access token only; a session token is refused."""

    def authenticate_credentials(self, token: bytes) -> tuple[Any, Any]:
        user, auth_token = super().authenticate_credentials(token)
        if _pat_of(auth_token) is None:
            raise AuthenticationFailed("Feeds take a personal access token (Settings → Access tokens).")
        return user, auth_token


def _set_audit_actor(user: Any) -> None:
    """AuditlogMiddleware runs before DRF authenticates the token; attach the actor now."""
    try:
        context = auditlog_value.get()
    except LookupError:
        return
    context["actor"] = user


class TokenAuthScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    target_class = "iam.authentication.TrioptixTokenAuthentication"
    name = "tokenAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "`Token <token>` (session token or personal access token).",
        }


class PersonalAccessTokenScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    target_class = "iam.authentication.PersonalAccessTokenAuthentication"
    name = "personalAccessToken"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "`Token <personal access token>`; session tokens are refused.",
        }
