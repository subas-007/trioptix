"""Auth endpoints (Spec §8.1-8.3, §9.2; LG-01, LG-02)."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any, cast

from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from knox.models import AuthToken
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import request_payload, request_user
from iam import rbac
from iam import two_factor as tf
from iam.builtins import add_to_administrators
from iam.models import SignInSettings, User
from notifications import events as ev

INVALID_CREDENTIALS = "Invalid credentials."
TOO_MANY_ATTEMPTS = "Too many failed attempts. Try again later."
_DUMMY_HASH = make_password("dummy-password-for-timing-equalisation")


def _client_ip(request: Request) -> str:
    # R3-0: the API is reachable only from Caddy (which writes the visitor's address and ignores
    # the browser's header) and from the web app (which passes that address on). Take the last
    # hop, the one our own proxy wrote: earlier hops can be forged by the client.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    hop = forwarded.split(",")[-1].strip() if forwarded else ""
    return hop or request.META.get("REMOTE_ADDR", "")


def _throttle_key(request: Request, email: str) -> str:
    digest = hashlib.sha256(f"{_client_ip(request)}|{email.lower()}".encode()).hexdigest()
    return f"login-fail:{digest}"


def _failure_limits(request: Request, email: str) -> dict[str, int]:
    """Each failure counter and its limit. P5 (pen test): the address-and-account counter alone let
    one client try a password on every account (spraying) and many clients share the guesses on one
    account. Unknown addresses count the same, so a refusal never says whether an account exists."""
    client = hashlib.sha256(_client_ip(request).encode()).hexdigest()
    account = hashlib.sha256(email.lower().encode()).hexdigest()
    return {
        _throttle_key(request, email): settings.LOGIN_MAX_FAILURES,
        f"login-fail-client:{client}": settings.LOGIN_MAX_FAILURES_PER_CLIENT,
        f"login-fail-account:{account}": settings.LOGIN_MAX_FAILURES_PER_ACCOUNT,
    }


def _locked_out(limits: dict[str, int]) -> bool:
    counts = cache.get_many(list(limits))
    return any(counts.get(key, 0) >= limit for key, limit in limits.items())


def _record_failure(limits: dict[str, int]) -> None:
    counts = cache.get_many(list(limits))
    cache.set_many(
        {key: counts.get(key, 0) + 1 for key in limits}, timeout=settings.LOGIN_FAILURE_WINDOW_SECONDS
    )


def _token_payload(user: User, expiry: timedelta | None = None) -> dict[str, Any]:
    instance, token = AuthToken.objects.create(user=user, **({"expiry": expiry} if expiry else {}))
    return {"token": token, "expiry": instance.expiry}


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


TokenResponse = inline_serializer(
    "TokenResponse", {"token": serializers.CharField(), "expiry": serializers.DateTimeField()}
)
# R3-1: either a token, or the next step: `two_factor` is "verify" (prove a second factor) or
# "enroll" (required and none set up), with a single-use `challenge` for that step.
LoginResponse = inline_serializer(
    "LoginResponse",
    {
        "token": serializers.CharField(required=False),
        "expiry": serializers.DateTimeField(required=False),
        "two_factor": serializers.ChoiceField(choices=["verify", "enroll"], required=False),
        "challenge": serializers.CharField(required=False),
        "methods": serializers.ListField(child=serializers.CharField(), required=False),
    },
)
PASSWORD_SIGN_IN_OFF = "Password sign-in is turned off for your account. Use single sign-on."  # noqa: S105 - a message


class LoginView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(request=LoginSerializer, responses={200: LoginResponse}, summary="Log in (LG-01)")
    def post(self, request: Request) -> Response:
        ser = LoginSerializer(data=request.data)
        if not ser.is_valid():
            raise ValidationError({"non_field_errors": [INVALID_CREDENTIALS]})
        email, password = ser.validated_data["email"].strip(), ser.validated_data["password"]
        limits = _failure_limits(request, email)
        if _locked_out(limits):
            raise Throttled(detail=TOO_MANY_ATTEMPTS)
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            check_password(password, _DUMMY_HASH)  # equalise timing (LG-01)
            ok = False
        else:
            ok = user.check_password(password) and user.is_active
        if not ok:
            _record_failure(limits)
            raise ValidationError({"non_field_errors": [INVALID_CREDENTIALS]})
        # Only this client's counter is cleared: the client and account totals run out with the
        # window, so signing in between guesses does not give an attacker new tries.
        cache.delete(_throttle_key(request, email))
        if user is None:  # unreachable: ok implies a user
            raise ValidationError({"non_field_errors": [INVALID_CREDENTIALS]})
        # R3-1: with SSO in place, an administrator may keep password sign-in for administrators.
        policy = SignInSettings.load()
        if policy.password_sign_in == SignInSettings.PasswordSignIn.ADMINISTRATORS and not rbac.is_admin(
            user
        ):
            raise PermissionDenied(PASSWORD_SIGN_IN_OFF)
        step = tf.step_after_password(user)
        if step is not None:
            body: dict[str, Any] = {"two_factor": step, "challenge": tf.new_challenge(user, step)}
            if step == tf.VERIFY:
                body["methods"] = tf.methods(user)
            return Response(body)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        return Response(_token_payload(user))


class LogoutView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={204: None}, summary="Log out and revoke the token")
    def post(self, request: Request) -> Response:
        request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CurrentUserView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        responses={
            200: inline_serializer(
                "CurrentUser",
                {
                    "id": serializers.UUIDField(),
                    "email": serializers.EmailField(),
                    "first_name": serializers.CharField(),
                    "last_name": serializers.CharField(),
                    "is_admin": serializers.BooleanField(),
                    "roles": serializers.ListField(child=serializers.CharField()),
                    "permissions": serializers.DictField(
                        child=serializers.ListField(child=serializers.UUIDField())
                    ),
                    "preferences": serializers.DictField(),
                    "first_login": serializers.BooleanField(),
                },
            )
        },
        summary="The authenticated user, their roles and permissions by folder (LG-23)",
    )
    def get(self, request: Request) -> Response:
        user = request_user(request)
        roles = sorted({a.role.name for a in rbac.effective_assignments(user).select_related("role")})
        return Response(
            {
                "id": str(user.pk),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_admin": rbac.is_admin(user),
                "roles": roles,
                "permissions": rbac.user_permission_map(user),
                "preferences": user.preferences,
                "first_login": user.first_login,
            }
        )

    @extend_schema(
        request=inline_serializer("PreferencesUpdate", {"preferences": serializers.DictField()}),
        responses={200: None},
        summary=(
            "Update own preferences {lang, theme, field_help, tour_completed, email_notifications,"
            " notification_choices}"
        ),
    )
    def patch(self, request: Request) -> Response:
        prefs = request_payload(request).get("preferences", {})
        user = request_user(request)
        # Release 2: Field Help on/off (request 3) and the product tour seen (request 5).
        allowed: dict[str, set[Any]] = {
            "theme": {"light", "dark", "system"},
            "field_help": {True, False},
            "tour_completed": {True, False},
            # R2-1: email copies of notifications (default on; in-app ones are always kept).
            "email_notifications": {True, False},
        }
        if not isinstance(prefs, dict):
            raise ValidationError({"preferences": ["Unsupported preference value."]})
        # R3-0: per event kind, in-app and email chosen separately; merged into what is saved.
        choices = prefs.pop("notification_choices", None)
        if (choices is not None and not ev.valid_choices(choices)) or any(
            k not in allowed or type(v) is not type(next(iter(allowed[k]))) or v not in allowed[k]
            for k, v in prefs.items()
        ):
            raise ValidationError({"preferences": ["Unsupported preference value."]})
        if choices is not None:
            saved = user.preferences.get("notification_choices")
            merged = dict(saved) if isinstance(saved, dict) else {}
            for kind, choice in choices.items():
                merged[kind] = {**merged.get(kind, {}), **choice}
            prefs["notification_choices"] = merged
        user.preferences = {**user.preferences, **prefs}
        user.save(update_fields=["preferences"])
        return self.get(request)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)


class ChangePasswordView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=ChangePasswordSerializer, responses={204: None}, summary="Change own password")
    def post(self, request: Request) -> Response:
        ser = ChangePasswordSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = request_user(request)
        # P5: someone holding a stolen session must not guess the password to take the account
        # for good; these guesses count against the account like sign-in failures.
        limits = _failure_limits(request, user.email)
        if _locked_out(limits):
            raise Throttled(detail=TOO_MANY_ATTEMPTS)
        if not user.check_password(ser.validated_data["old_password"]):
            _record_failure(limits)
            raise ValidationError({"old_password": ["Current password is incorrect."]})
        try:
            password_validation.validate_password(ser.validated_data["new_password"], user)
        except Exception as exc:  # django ValidationError → DRF field error
            raise ValidationError({"new_password": list(getattr(exc, "messages", [str(exc)]))}) from exc
        user.set_password(ser.validated_data["new_password"])
        user.first_login = False
        user.save(update_fields=["password", "first_login"])
        AuthToken.objects.filter(user=user).exclude(digest=cast(AuthToken, request.auth).digest).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FirstRunSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)
    first_name = serializers.CharField(required=False, allow_blank=True, default="")
    last_name = serializers.CharField(required=False, allow_blank=True, default="")


FIRST_RUN_CLOSED = "First-run setup is no longer available."


class FirstRunView(APIView):
    """LG-02: allowed only while no user exists; permanently 403 afterwards."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        responses={200: inline_serializer("FirstRunStatus", {"available": serializers.BooleanField()})},
        summary="Is first-run setup available?",
    )
    def get(self, request: Request) -> Response:
        return Response({"available": not User.objects.exists()})

    @extend_schema(
        request=FirstRunSerializer, responses={201: TokenResponse}, summary="Create the first admin"
    )
    def post(self, request: Request) -> Response:
        if User.objects.exists():
            raise PermissionDenied(FIRST_RUN_CLOSED)
        ser = FirstRunSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        try:
            password_validation.validate_password(data["password"], User(email=data["email"]))
        except Exception as exc:
            raise ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))}) from exc
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('LOCK TABLE "iam_user" IN EXCLUSIVE MODE')
            if User.objects.exists():
                raise PermissionDenied(FIRST_RUN_CLOSED)
            user = User.objects.create_superuser(
                email=data["email"],
                password=data["password"],
                first_name=data["first_name"],
                last_name=data["last_name"],
                first_login=False,
            )
            add_to_administrators(user)
        return Response(_token_payload(user), status=status.HTTP_201_CREATED)
