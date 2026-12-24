"""Evidence request links (R2-6).

Someone with rights on an evidence makes a link. A person without an account opens it, sees what
is asked, and uploads files: each becomes a new revision of that evidence and of no other. The link
works until it expires, is revoked, or has taken its number of uploads. The token is shown once
(only its SHA-256 is kept) and travels in the request body, never the URL query, so logs don't
keep it. Public calls are throttled per client address and link.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any, ClassVar

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_serializer, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import evidence as evidence_service
from core import files
from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField, request_user
from core.models import Evidence, EvidenceRequest
from iam.auth_views import _client_ip
from iam.models import Folder

LINK_INVALID = "This link is invalid, has expired, or has taken all its files."
TOO_MANY = "Too many uploads from here. Try again later."


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def upload_path(token: str) -> str:
    return f"/evidence-upload/{token}"


@extend_schema_serializer(component_name="EvidenceUploadLink")
class EvidenceRequestSerializer(BaseModelSerializer):
    evidence = ScopedRelatedField(model=Evidence)
    folder = ScopedRelatedField(read_only=True)
    requested_by = ScopedRelatedField(read_only=True)
    state = serializers.CharField(read_only=True)
    days = serializers.IntegerField(
        write_only=True, min_value=1, max_value=30, default=7, help_text="How long the link works"
    )

    class Meta:
        model = EvidenceRequest
        fields = (
            "id",
            "evidence",
            "folder",
            "requested_by",
            "recipient_email",
            "note",
            "days",
            "max_uploads",
            "uploads_count",
            "state",
            "expires_at",
            "revoked_at",
            "created_at",
        )
        read_only_fields = ("uploads_count", "expires_at", "revoked_at", "created_at")


EvidenceRequestCreated = inline_serializer(
    "EvidenceRequestCreated",
    {
        "request": EvidenceRequestSerializer(),
        "upload_url": serializers.CharField(help_text="Shown once: the link to send"),
        "emailed": serializers.BooleanField(),
    },
)


class EvidenceRequestViewSet(BaseModelViewSet):
    """Who may add revisions to an evidence may ask for one by link; listed per evidence."""

    feature_flag = "evidence"
    model = EvidenceRequest
    serializer_class = EvidenceRequestSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]
    filterset_fields: ClassVar = ["evidence"]
    ordering_fields: ClassVar = ["created_at", "expires_at"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {"revoke": "add_evidencerequest"}

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("evidence", "folder", "requested_by")

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        return validated_data["evidence"].folder  # type: ignore[no-any-return]

    @extend_schema(
        request=EvidenceRequestSerializer,
        responses={201: EvidenceRequestCreated},
        summary="Make an upload link for one evidence (the link is shown once)",
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not self.may_create_somewhere():
            raise PermissionDenied()
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        days = data.pop("days")
        user = request_user(request)
        token = secrets.token_urlsafe(32)
        with transaction.atomic():
            folder = self.check_create(data)
            obj = EvidenceRequest.objects.create(
                **data,
                folder=folder,
                requested_by=user,
                token_digest=_digest(token),
                expires_at=timezone.now() + timedelta(days=days),
            )
            emailed = _mail(obj, token, user)
        return Response(
            {
                "request": self.get_serializer(obj).data,
                "upload_url": f"{settings.APP_URL.rstrip('/')}{upload_path(token)}",
                "emailed": emailed,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=None, responses={200: EvidenceRequestSerializer}, summary="Stop the link working")
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        if obj.revoked_at is None:
            obj.revoked_at = timezone.now()
            obj.save(update_fields=["revoked_at", "updated_at"])
        return Response(self.get_serializer(obj).data)


def _mail(obj: EvidenceRequest, token: str, user: Any) -> bool:
    if not (settings.MAIL_ENABLED and obj.recipient_email):
        return False
    from notifications.tasks import send_email

    who = f"{user.first_name} {user.last_name}".strip() or user.email
    body = (
        f"{who} asks you for evidence: {obj.evidence.name}. Open the link to upload files; it works "
        f"until {obj.expires_at:%Y-%m-%d}."
    )
    if obj.note:
        body += f"\n\n{obj.note}"
    link = upload_path(token)
    transaction.on_commit(
        lambda: send_email(obj.recipient_email, f"Evidence requested: {obj.evidence.name}", body, link)
    )
    return True


# --- public ----------------------------------------------------------------------------------------


def _throttle(request: Request, token: str) -> None:
    # Per client address and link: calls made through the web app's server share one address.
    key = "evreq:" + hashlib.sha256(f"{_client_ip(request)}|{_digest(token)}".encode()).hexdigest()
    count = cache.get(key, 0)
    if count >= settings.EVIDENCE_REQUEST_CALLS_PER_HOUR:
        raise Throttled(detail=TOO_MANY)
    cache.set(key, count + 1, timeout=3600)


def _open(token: str, *, lock: bool = False) -> EvidenceRequest | None:
    qs = EvidenceRequest.objects.select_related("evidence", "requested_by")
    if lock:
        qs = qs.select_for_update(of=("self",))
    obj = qs.filter(token_digest=_digest(token)).first()
    return obj if obj is not None and obj.state == "open" else None


def _public(obj: EvidenceRequest) -> dict[str, Any]:
    by = obj.requested_by
    return {
        "evidence": obj.evidence.name,
        "note": obj.note,
        "requested_by": (f"{by.first_name} {by.last_name}".strip() or by.email) if by else "",
        "expires_at": obj.expires_at,
        "uploads_left": obj.max_uploads - obj.uploads_count,
        "max_size_mb": settings.ATTACHMENT_MAX_SIZE_MB,
    }


PublicRequest = inline_serializer(
    "EvidenceRequestPublic",
    {
        "evidence": serializers.CharField(),
        "note": serializers.CharField(),
        "requested_by": serializers.CharField(),
        "expires_at": serializers.DateTimeField(),
        "uploads_left": serializers.IntegerField(),
        "max_size_mb": serializers.IntegerField(),
    },
)


class LinkTokenSerializer(serializers.Serializer[Any]):
    token = serializers.CharField(max_length=128)


class PublicUploadSerializer(serializers.Serializer[Any]):
    token = serializers.CharField(max_length=128)
    attachment = serializers.FileField()
    submitted_by = serializers.CharField(max_length=200, help_text="The sender's name or email")
    observation = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class EvidenceRequestPreviewView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=LinkTokenSerializer,
        responses={200: PublicRequest},
        summary="What an evidence request link asks for (404 when invalid, expired, revoked or used)",
    )
    def post(self, request: Request) -> Response:
        ser = LinkTokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _throttle(request, ser.validated_data["token"])
        obj = _open(ser.validated_data["token"])
        if obj is None:
            return Response({"detail": LINK_INVALID}, status=status.HTTP_404_NOT_FOUND)
        return Response(_public(obj))


class EvidenceRequestUploadView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @extend_schema(
        request={"multipart/form-data": PublicUploadSerializer},
        responses={201: PublicRequest},
        summary="Upload one file through an evidence request link: a new revision of its evidence",
    )
    def post(self, request: Request) -> Response:
        ser = PublicUploadSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        _throttle(request, data["token"])
        checked = files.check_upload(data["attachment"])
        with transaction.atomic():
            obj = _open(data["token"], lock=True)
            if obj is None:
                raise ValidationError({"token": [LINK_INVALID]})
            revision = evidence_service.add_revision(
                obj.evidence,
                upload=data["attachment"],
                checked=checked,
                observation=data["observation"].strip(),
            )
            revision.request = obj
            revision.submitted_by = data["submitted_by"].strip()
            revision.save(update_fields=["request", "submitted_by", "updated_at"])
            obj.uploads_count += 1
            obj.save(update_fields=["uploads_count", "updated_at"])
            _notify(obj, revision)
        return Response(_public(obj), status=status.HTTP_201_CREATED)


def _notify(obj: EvidenceRequest, revision: Any) -> None:
    if obj.requested_by is None:
        return
    from notifications.events import emit

    emit(
        "evidence.request_uploaded",
        users=[obj.requested_by],
        title=f"Evidence received: {obj.evidence.name}",
        body=f"{revision.submitted_by} uploaded {revision.filename} (version {revision.version}).",
        link=f"/evidences/{obj.evidence_id}",
        payload={"evidence": str(obj.evidence_id), "revision": str(revision.pk)},
    )
