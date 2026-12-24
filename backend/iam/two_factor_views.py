"""Two-factor sign-in endpoints (R3-1).

Sign-in steps (no account token yet; a challenge from the password step instead):
  POST /iam/login/verify/                 {challenge, code | recovery_code | credential} → token
  POST /iam/login/security-key/options/   {challenge} → WebAuthn request options
  POST /iam/login/enroll/                 {challenge} → a new authenticator (secret, QR)
  POST /iam/login/enroll/confirm/         {challenge, code} → token and recovery codes

Your own account (signed in):
  GET    /iam/two-factor/                          what is set up
  POST   /iam/two-factor/totp/                     start an authenticator app
  POST   /iam/two-factor/totp/confirm/             {code} → recovery codes (first time)
  DELETE /iam/two-factor/totp/                     {password}
  POST   /iam/two-factor/recovery-codes/           {password} → ten new codes
  POST   /iam/two-factor/security-keys/options/    WebAuthn creation options
  POST   /iam/two-factor/security-keys/            {name, credential}
  DELETE /iam/two-factor/security-keys/<id>/       {password}

Administrators: POST /users/<id>/reset-two-factor/
"""

from __future__ import annotations

from typing import Any

import structlog
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import request_payload, request_user
from iam import rbac
from iam import two_factor as tf
from iam.models import RecoveryCode, SecurityKey, User

log = structlog.get_logger(__name__)

CHALLENGE_INVALID = "This sign-in has expired. Sign in again."
CODE_INVALID = "That code is not valid."
PASSWORD_INVALID = "Your password is incorrect."  # noqa: S105 - a message
LAST_FACTOR = "Two-factor sign-in is required: add another method before removing this one."

TokenWithCodes = inline_serializer(
    "TwoFactorTokenResponse",
    {
        "token": serializers.CharField(),
        "expiry": serializers.DateTimeField(),
        "recovery_codes": serializers.ListField(child=serializers.CharField(), required=False),
    },
)
Authenticator = inline_serializer(
    "NewAuthenticator",
    {
        "secret": serializers.CharField(),
        "otpauth_uri": serializers.CharField(),
        "qr_svg": serializers.CharField(),
    },
)
Codes = inline_serializer(
    "RecoveryCodes", {"recovery_codes": serializers.ListField(child=serializers.CharField())}
)
Options = inline_serializer("WebAuthnOptions", {"options": serializers.DictField()})


def _token(user: User) -> dict[str, Any]:
    from iam.auth_views import _token_payload

    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return _token_payload(user)


def _challenge(request: Request, purpose: str) -> tuple[str, User, dict[str, Any]]:
    challenge = request_payload(request).get("challenge", "")
    found = tf.read_challenge(challenge, purpose)
    if found is None:
        raise ValidationError({"challenge": [CHALLENGE_INVALID]})
    user, state = found
    return challenge, user, state


def _check_password(request: Request, user: User) -> None:
    password = request_payload(request).get("password", "")
    if not isinstance(password, str) or not user.check_password(password):
        raise ValidationError({"password": [PASSWORD_INVALID]})


# --- sign-in steps ------------------------------------------------------------------------------------


class LoginVerifyView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer(
            "LoginVerify",
            {
                "challenge": serializers.CharField(),
                "code": serializers.CharField(required=False),
                "recovery_code": serializers.CharField(required=False),
                "credential": serializers.DictField(required=False),
            },
        ),
        responses={200: TokenWithCodes},
        summary="Second sign-in step: an app code, a recovery code or a security key",
    )
    def post(self, request: Request) -> Response:
        challenge, user, state = _challenge(request, tf.VERIFY)
        body = request_payload(request)
        if body.get("credential") is not None:
            ok = tf.check_key(user, body.get("credential"), str(state.get("webauthn", "")))
        elif body.get("recovery_code"):
            ok = tf.use_recovery_code(user, str(body["recovery_code"]))
            if ok:
                log.info("recovery_code_used", user=str(user.pk))
        else:
            ok = tf.check_totp(user, str(body.get("code", "")))
        if not ok:
            tf.failed_attempt(challenge, state)
            raise ValidationError({"code": [CODE_INVALID]})
        tf.spend_challenge(challenge)
        return Response(_token(user))


class LoginSecurityKeyOptionsView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer("LoginKeyOptions", {"challenge": serializers.CharField()}),
        responses={200: Options},
        summary="Security key options for the second sign-in step",
    )
    def post(self, request: Request) -> Response:
        challenge, user, state = _challenge(request, tf.VERIFY)
        if not SecurityKey.objects.filter(user=user).exists():
            raise ValidationError({"challenge": ["No security key is registered for this account."]})
        options, webauthn_challenge = tf.authentication_options(user)
        state["webauthn"] = webauthn_challenge
        tf.save_challenge(challenge, state)
        return Response({"options": options})


class LoginEnrollView(APIView):
    """Two-factor sign-in is required and this user has none: set up an app before anything else."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer("LoginEnroll", {"challenge": serializers.CharField()}),
        responses={200: Authenticator},
        summary="Required enrolment: a new authenticator app",
    )
    def post(self, request: Request) -> Response:
        _, user, _ = _challenge(request, tf.ENROLL)
        with transaction.atomic():
            # Reloading keeps the secret already scanned; a confirmed app means VERIFY, not ENROLL.
            return Response(tf.start_totp(user, reuse=True))


class LoginEnrollConfirmView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer(
            "LoginEnrollConfirm", {"challenge": serializers.CharField(), "code": serializers.CharField()}
        ),
        responses={200: TokenWithCodes},
        summary="Required enrolment: confirm the app with a code, then sign in",
    )
    def post(self, request: Request) -> Response:
        challenge, user, state = _challenge(request, tf.ENROLL)
        if not tf.check_totp(user, str(request_payload(request).get("code", "")), confirmed=False):
            tf.failed_attempt(challenge, state)
            raise ValidationError({"code": [CODE_INVALID]})
        tf.spend_challenge(challenge)
        codes = tf.new_recovery_codes(user)
        return Response({**_token(user), "recovery_codes": codes})


# --- your own account -----------------------------------------------------------------------------------


class TwoFactorView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        responses={
            200: inline_serializer(
                "TwoFactorStatus",
                {
                    "totp": serializers.BooleanField(),
                    "recovery_codes_left": serializers.IntegerField(),
                    "required": serializers.BooleanField(),
                    "security_keys": inline_serializer(
                        "SecurityKeyItem",
                        {
                            "id": serializers.UUIDField(),
                            "name": serializers.CharField(),
                            "created_at": serializers.DateTimeField(),
                            "last_used_at": serializers.DateTimeField(allow_null=True),
                        },
                        many=True,
                    ),
                },
            )
        },
        summary="Your second factors",
    )
    def get(self, request: Request) -> Response:
        user = request_user(request)
        return Response(
            {
                "totp": tf.has_totp(user),
                "recovery_codes_left": RecoveryCode.objects.filter(user=user, used_at__isnull=True).count(),
                "required": tf.required(),
                "security_keys": [
                    {"id": k.pk, "name": k.name, "created_at": k.created_at, "last_used_at": k.last_used_at}
                    for k in SecurityKey.objects.filter(user=user)
                ],
            }
        )


def _guard_last_factor(user: User, removing: str) -> None:
    """With two-factor sign-in required, the last method cannot be removed."""
    if not tf.required():
        return
    left_totp = tf.has_totp(user) and removing != "totp"
    keys = SecurityKey.objects.filter(user=user).count() - (1 if removing == "key" else 0)
    if not left_totp and keys <= 0:
        raise ValidationError({"non_field_errors": [LAST_FACTOR]})


class TotpView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=None, responses={200: Authenticator}, summary="Start setting up an authenticator app"
    )
    def post(self, request: Request) -> Response:
        try:
            return Response(tf.start_totp(request_user(request)))
        except ValueError as exc:
            raise ValidationError({"non_field_errors": [str(exc)]}) from exc

    @extend_schema(
        request=inline_serializer("RemoveTotp", {"password": serializers.CharField()}),
        responses={204: None},
        summary="Remove your authenticator app",
    )
    def delete(self, request: Request) -> Response:
        from iam.models import TotpDevice

        user = request_user(request)
        _check_password(request, user)
        _guard_last_factor(user, "totp")
        TotpDevice.objects.filter(user=user).delete()
        if not tf.has_second_factor(user):
            RecoveryCode.objects.filter(user=user).delete()
        log.info("two_factor_removed", user=str(user.pk), method="totp")
        return Response(status=status.HTTP_204_NO_CONTENT)


class TotpConfirmView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=inline_serializer("ConfirmTotp", {"code": serializers.CharField()}),
        responses={200: Codes},
        summary="Confirm the app with a code; the first second factor also brings recovery codes",
    )
    def post(self, request: Request) -> Response:
        user = request_user(request)
        first = not tf.has_second_factor(user)
        if not tf.check_totp(user, str(request_payload(request).get("code", "")), confirmed=False):
            raise ValidationError({"code": [CODE_INVALID]})
        codes = tf.new_recovery_codes(user) if first else []
        log.info("two_factor_added", user=str(user.pk), method="totp")
        return Response({"recovery_codes": codes})


class RecoveryCodesView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=inline_serializer("NewRecoveryCodes", {"password": serializers.CharField()}),
        responses={200: Codes},
        summary="Ten new recovery codes; the old ones stop working",
    )
    def post(self, request: Request) -> Response:
        user = request_user(request)
        _check_password(request, user)
        if not tf.has_second_factor(user):
            raise ValidationError({"non_field_errors": ["Set up two-factor sign-in first."]})
        return Response({"recovery_codes": tf.new_recovery_codes(user)})


def _key_cache(user: User) -> str:
    return f"2fa-register:{user.pk}"


class SecurityKeyOptionsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={200: Options}, summary="Options to register a security key")
    def post(self, request: Request) -> Response:
        user = request_user(request)
        options, challenge = tf.registration_options(user)
        cache.set(_key_cache(user), challenge, timeout=tf.CHALLENGE_SECONDS)
        return Response({"options": options})


class SecurityKeysView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=inline_serializer(
            "RegisterSecurityKey", {"name": serializers.CharField(), "credential": serializers.DictField()}
        ),
        responses={201: Codes},
        summary="Register a security key; the first second factor also brings recovery codes",
    )
    def post(self, request: Request) -> Response:
        user = request_user(request)
        body = request_payload(request)
        name = str(body.get("name", "")).strip()[:100]
        if not name:
            raise ValidationError({"name": ["This field is required."]})
        challenge = cache.get(_key_cache(user))
        if not challenge:
            raise ValidationError({"credential": ["Start again: the registration has expired."]})
        cache.delete(_key_cache(user))
        first = not tf.has_second_factor(user)
        try:
            tf.register_key(user, name, body.get("credential"), challenge)
        except ValueError as exc:
            raise ValidationError({"credential": [str(exc)]}) from exc
        log.info("two_factor_added", user=str(user.pk), method="security_key")
        codes = tf.new_recovery_codes(user) if first else []
        return Response({"recovery_codes": codes}, status=status.HTTP_201_CREATED)


class SecurityKeyDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=inline_serializer("RemoveSecurityKey", {"password": serializers.CharField()}),
        responses={204: None},
        summary="Remove one of your security keys",
    )
    def delete(self, request: Request, pk: str) -> Response:
        user = request_user(request)
        key = SecurityKey.objects.filter(user=user, pk=pk).first()
        if key is None:
            raise NotFound()
        _check_password(request, user)
        _guard_last_factor(user, "key")
        key.delete()
        if not tf.has_second_factor(user):
            RecoveryCode.objects.filter(user=user).delete()
        log.info("two_factor_removed", user=str(user.pk), method="security_key")
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- administrators -----------------------------------------------------------------------------------


class ResetTwoFactorView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=None, responses={204: None}, summary="Remove a user's second factors (administrators)"
    )
    def post(self, request: Request, pk: str) -> Response:
        actor = request_user(request)
        if not rbac.is_admin(actor):
            raise PermissionDenied()
        user = User.objects.filter(pk=pk).first()
        if user is None:
            raise NotFound()
        tf.reset(user)
        log.info("two_factor_reset", user=str(user.pk), by=str(actor.pk))
        return Response(status=status.HTTP_204_NO_CONTENT)
