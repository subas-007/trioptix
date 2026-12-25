"""Password reset by email and invitations (R2-2, docs/13-R2-Plan.md).

Both hand out a link once. A reset link is Django's signed token: it expires after
PASSWORD_RESET_TIMEOUT and stops working once the password changes, so it is single-use. An
invitation's token is random; only its SHA-256 is stored.

A reset request answers the same for known and unknown addresses, and is throttled per client and
address.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any, ClassVar

from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from drf_spectacular.utils import extend_schema, inline_serializer
from knox.models import AuthToken
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField, request_user
from iam import rbac
from iam import two_factor as tf
from iam.auth_views import TokenResponse, _client_ip, _token_payload
from iam.models import Folder, Invitation, User, UserGroup

LINK_INVALID = "This link is invalid or has expired."
INVITE_HAS_ACCOUNT = "This email already has an account. Add the person to the group instead."
INVITE_PENDING = "This email already has a pending invitation to this group."


def _mail_enabled() -> bool:
    return bool(settings.MAIL_ENABLED)


def _send(to: str, title: str, body: str, link: str) -> None:
    """Queue the email after the transaction commits (a rolled-back change sends nothing)."""
    from notifications.tasks import send_email

    transaction.on_commit(lambda: send_email(to, title, body, link))


def _password_errors(password: str, user: User) -> list[str]:
    try:
        password_validation.validate_password(password, user)
    except Exception as exc:  # django ValidationError → DRF field error
        return list(getattr(exc, "messages", [str(exc)]))
    return []


# --- Password reset --------------------------------------------------------------------------------


class ResetRequestSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)


class ResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


def reset_path(user: User) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return f"/reset-password/{uid}/{default_token_generator.make_token(user)}"


def _user_from_link(uid: str, token: str) -> User | None:
    try:
        pk = force_str(urlsafe_base64_decode(uid))
        user = User.objects.filter(pk=pk, is_active=True).first()
    except ValueError, TypeError, OverflowError, Exception:
        return None
    if user is None or not default_token_generator.check_token(user, token):
        return None
    return user


class PasswordResetView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        responses={200: inline_serializer("PasswordResetStatus", {"available": serializers.BooleanField()})},
        summary="Can a password be reset by email here? (needs outgoing email)",
    )
    def get(self, request: Request) -> Response:
        return Response({"available": _mail_enabled()})

    @extend_schema(
        request=ResetRequestSerializer,
        responses={202: None},
        summary="Email a reset link; the same answer whether or not the address has an account",
    )
    def post(self, request: Request) -> Response:
        ser = ResetRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"].strip().lower()
        digest = hashlib.sha256(f"{_client_ip(request)}|{email}".encode()).hexdigest()
        key = f"pwreset:{digest}"
        count = cache.get(key, 0)
        if count >= settings.PASSWORD_RESET_MAX_REQUESTS:
            raise Throttled(detail="Too many reset requests. Try again later.")
        cache.set(key, count + 1, timeout=settings.PASSWORD_RESET_WINDOW_SECONDS)
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is not None and _mail_enabled():
            minutes = settings.PASSWORD_RESET_TIMEOUT // 60
            _send(
                user.email,
                "Reset your password",
                f"Someone asked to reset the password of this account. The link works once, for "
                f"{minutes} minutes. If it was not you, ignore this email: nothing changes.",
                reset_path(user),
            )
        return Response(status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=ResetConfirmSerializer,
        responses={204: None},
        summary="Set a new password from a reset link; signs out every session and token",
    )
    def post(self, request: Request) -> Response:
        ser = ResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        user = _user_from_link(data["uid"], data["token"])
        if user is None:
            raise ValidationError({"token": [LINK_INVALID]})
        errors = _password_errors(data["new_password"], user)
        if errors:
            raise ValidationError({"new_password": errors})
        with transaction.atomic():
            user.set_password(data["new_password"])
            user.first_login = False
            user.save(update_fields=["password", "first_login"])
            AuthToken.objects.filter(user=user).delete()  # sessions and personal tokens alike
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Invitations -----------------------------------------------------------------------------------


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token(invitation: Invitation) -> str:
    token = secrets.token_urlsafe(32)
    invitation.token_digest = _digest(token)
    invitation.expires_at = timezone.now() + timedelta(days=settings.INVITATION_DAYS)
    return token


def _accept_path(token: str) -> str:
    return f"/invite/{token}"


def _mail_invitation(invitation: Invitation, token: str, inviter: User) -> bool:
    if not _mail_enabled():
        return False
    who = f"{inviter.first_name} {inviter.last_name}".strip() or inviter.email
    _send(
        invitation.email,
        f"You are invited to {settings.PRODUCT_NAME}",
        f"{who} invited you to join the group {invitation.user_group.name}. Open the link to choose "
        f"your password. It works once and expires on {invitation.expires_at:%Y-%m-%d}.",
        _accept_path(token),
    )
    return True


class InvitationSerializer(BaseModelSerializer):
    user_group = ScopedRelatedField(model=UserGroup)
    folder = ScopedRelatedField(read_only=True)
    invited_by = ScopedRelatedField(read_only=True)
    state = serializers.CharField(read_only=True)

    class Meta:
        model = Invitation
        fields = (
            "id",
            "email",
            "user_group",
            "folder",
            "invited_by",
            "state",
            "expires_at",
            "accepted_at",
            "created_at",
        )
        read_only_fields = ("expires_at", "accepted_at", "created_at")

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise ValidationError(INVITE_HAS_ACCOUNT)
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        pending = Invitation.objects.filter(
            email__iexact=attrs["email"],
            user_group=attrs["user_group"],
            accepted_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        if pending.exists():
            raise ValidationError({"email": [INVITE_PENDING]})
        return attrs


InvitationCreated = inline_serializer(
    "InvitationCreated",
    {
        "invitation": InvitationSerializer(),
        "accept_url": serializers.CharField(help_text="Shown once: the link the invitee opens"),
        "emailed": serializers.BooleanField(),
    },
)


class InvitationViewSet(BaseModelViewSet):
    """Who manages a group may invite into it (the invitation lives in the group's folder)."""

    model = Invitation
    serializer_class = InvitationSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]  # no edits: resend instead
    filterset_fields: ClassVar = ["user_group", "folder"]
    search_fields: ClassVar = ["email"]
    ordering_fields: ClassVar = ["email", "created_at", "expires_at"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {"resend": "add_invitation"}

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("user_group", "invited_by", "folder")

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        return validated_data["user_group"].folder  # type: ignore[no-any-return]

    @extend_schema(
        request=InvitationSerializer, responses={201: InvitationCreated}, summary="Invite an email"
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not self.may_create_somewhere():
            raise PermissionDenied()
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        inviter = request_user(request)
        with transaction.atomic():
            folder = self.check_create(ser.validated_data)
            invitation = Invitation(**ser.validated_data, folder=folder, invited_by=inviter)
            token = _new_token(invitation)
            invitation.save()
            emailed = _mail_invitation(invitation, token, inviter)
        return Response(
            {
                "invitation": self.get_serializer(invitation).data,
                "accept_url": f"{settings.APP_URL.rstrip('/')}{_accept_path(token)}",
                "emailed": emailed,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        request=None,
        responses={200: InvitationCreated},
        summary="A new link for a pending or expired invitation (the old link stops working)",
    )
    @action(detail=True, methods=["post"])
    def resend(self, request: Request, pk: str | None = None) -> Response:
        invitation = self.get_object()
        if not rbac.can_on_object(request.user, "add", invitation):
            raise PermissionDenied()
        if invitation.accepted_at:
            raise ValidationError({"detail": "This invitation was already accepted."})
        inviter = request_user(request)
        with transaction.atomic():
            token = _new_token(invitation)
            invitation.save(update_fields=["token_digest", "expires_at", "updated_at"])
            emailed = _mail_invitation(invitation, token, inviter)
        return Response(
            {
                "invitation": self.get_serializer(invitation).data,
                "accept_url": f"{settings.APP_URL.rstrip('/')}{_accept_path(token)}",
                "emailed": emailed,
            }
        )


class AcceptSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")


def _pending(token: str, *, lock: bool = False) -> Invitation | None:
    qs = Invitation.objects.select_related("user_group")
    if lock:
        qs = qs.select_for_update(of=("self",))
    invitation = qs.filter(token_digest=_digest(token)).first()
    if invitation is None or invitation.state != "pending":
        return None
    return invitation


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)


class InvitationPreviewView(APIView):
    """The token travels in the body, never the query string, so request logs never hold it."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=TokenSerializer,
        responses={
            200: inline_serializer(
                "InvitationPreview",
                {
                    "email": serializers.EmailField(),
                    "group": serializers.CharField(),
                    "expires_at": serializers.DateTimeField(),
                },
            )
        },
        summary="What an invitation link is for (404 when invalid, used or expired)",
    )
    def post(self, request: Request) -> Response:
        ser = TokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        invitation = _pending(ser.validated_data["token"])
        if invitation is None:
            return Response({"detail": LINK_INVALID}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "email": invitation.email,
                "group": invitation.user_group.name,
                "expires_at": invitation.expires_at,
            }
        )


class InvitationAcceptView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=AcceptSerializer,
        responses={201: TokenResponse},
        summary="Accept: create the account, join the group, and sign in",
    )
    def post(self, request: Request) -> Response:
        ser = AcceptSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        with transaction.atomic():
            invitation = _pending(data["token"], lock=True)
            if invitation is None:
                raise ValidationError({"token": [LINK_INVALID]})
            if User.objects.filter(email__iexact=invitation.email).exists():
                raise ValidationError({"token": [INVITE_HAS_ACCOUNT]})
            errors = _password_errors(data["password"], User(email=invitation.email))
            if errors:
                raise ValidationError({"password": errors})
            user = User.objects.create_user(
                email=invitation.email,
                password=data["password"],
                first_name=data["first_name"].strip(),
                last_name=data["last_name"].strip(),
                first_login=False,
            )
            invitation.user_group.users.add(user)
            invitation.accepted_at = timezone.now()
            invitation.accepted_user = user
            invitation.save(update_fields=["accepted_at", "accepted_user", "updated_at"])
        # R3-1: where two-factor sign-in is required, the new user signs in and sets it up first.
        if tf.required():
            return Response({"sign_in": True}, status=status.HTTP_201_CREATED)
        return Response(_token_payload(user), status=status.HTTP_201_CREATED)
