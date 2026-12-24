"""R3-2: the auditor pre-read, a read-only link to one audit for someone without an account.

Who may change an audit makes the link (shown once, emailed when mail is on). Through it the
auditor sees the audit's summary (the same figures as the audit page), its results per top-level
section, and each requirement in scope with its result, score, observation, applied controls and
evidence names; with `include_evidence`, the latest file of each of those evidences downloads.
Nothing else is reachable through it. Every view and download is logged on the share; expired or
revoked links answer 404.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, ClassVar

from django.conf import settings
from django.db import transaction
from django.http import FileResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_serializer, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import audit_export, compliance, files, links
from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField, request_user
from core.models import (
    AuditShare,
    AuditShareAccess,
    ComplianceAssessment,
    EvidenceRevision,
    RequirementAssessment,
)
from iam.auth_views import _client_ip
from iam.models import Folder

LINK_INVALID = "This link is invalid, has expired, or has been withdrawn."


def share_path(token: str) -> str:
    return f"/audit-share/{token}"


@extend_schema_serializer(component_name="AuditShare")
class AuditShareSerializer(BaseModelSerializer):
    compliance_assessment = ScopedRelatedField(model=ComplianceAssessment)
    folder = ScopedRelatedField(read_only=True)
    created_by = ScopedRelatedField(read_only=True)
    state = serializers.CharField(read_only=True)
    views = serializers.SerializerMethodField()
    downloads = serializers.SerializerMethodField()
    days = serializers.IntegerField(
        write_only=True, min_value=1, max_value=90, default=14, help_text="How long the link works"
    )

    class Meta:
        model = AuditShare
        fields = (
            "id",
            "compliance_assessment",
            "folder",
            "created_by",
            "recipient_name",
            "recipient_email",
            "note",
            "include_evidence",
            "days",
            "state",
            "expires_at",
            "revoked_at",
            "opened_at",
            "views",
            "downloads",
            "created_at",
        )
        read_only_fields = ("expires_at", "revoked_at", "opened_at", "created_at")

    def get_views(self, obj: AuditShare) -> int:
        return obj.accesses.filter(kind=AuditShareAccess.Kind.VIEW).count()

    def get_downloads(self, obj: AuditShare) -> int:
        return obj.accesses.filter(kind=AuditShareAccess.Kind.DOWNLOAD).count()


ShareCreated = inline_serializer(
    "AuditShareCreated",
    {
        "share": AuditShareSerializer(),
        "link": serializers.CharField(help_text="Shown once: the link to send"),
        "emailed": serializers.BooleanField(),
    },
)

AccessItem = inline_serializer(
    "AuditShareAccessItem",
    {
        "at": serializers.DateTimeField(),
        "kind": serializers.CharField(),
        "address": serializers.CharField(),
        "detail": serializers.CharField(),
    },
    many=True,
)


class AuditShareViewSet(BaseModelViewSet):
    """Shares follow their audit: who may change it shares it; who may view it sees the log."""

    feature_flag = "compliance"
    model = AuditShare
    serializer_class = AuditShareSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]
    filterset_fields: ClassVar = ["compliance_assessment"]
    ordering_fields: ClassVar = ["created_at", "expires_at"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {"revoke": "change_auditshare"}

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("compliance_assessment", "folder", "created_by")

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["compliance_assessment"].folder
        return folder

    @extend_schema(
        request=AuditShareSerializer,
        responses={201: ShareCreated},
        summary="Share an audit read-only with an external auditor (the link is shown once)",
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not self.may_create_somewhere():
            raise PermissionDenied()
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        days = data.pop("days")
        user = request_user(request)
        token, digest = links.new_token()
        with transaction.atomic():
            folder = self.check_create(data)
            obj = AuditShare.objects.create(
                **data,
                folder=folder,
                created_by=user,
                token_digest=digest,
                expires_at=timezone.now() + timedelta(days=days),
            )
            emailed = _mail(obj, token, user)
        return Response(
            {
                "share": self.get_serializer(obj).data,
                "link": links.link_url(share_path(token)),
                "emailed": emailed,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=None, responses={200: AuditShareSerializer}, summary="Stop the link working")
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        if obj.revoked_at is None:
            obj.revoked_at = timezone.now()
            obj.save(update_fields=["revoked_at", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @extend_schema(responses={200: AccessItem}, summary="Every view and download through this link")
    @action(detail=True, methods=["get"])
    def accesses(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        return Response(
            [
                {"at": a.at, "kind": a.kind, "address": a.address, "detail": a.detail}
                for a in obj.accesses.all()[:500]
            ]
        )


def _mail(obj: AuditShare, token: str, user: Any) -> bool:
    if not (settings.MAIL_ENABLED and obj.recipient_email):
        return False
    from notifications.tasks import send_email

    audit = obj.compliance_assessment
    body = (
        f"{links.who(user)} shares the audit {audit.name} with you, read-only. The link works until "
        f"{obj.expires_at:%Y-%m-%d}."
    )
    if obj.note:
        body += f"\n\n{obj.note}"
    path = share_path(token)
    transaction.on_commit(lambda: send_email(obj.recipient_email, f"Audit shared: {audit.name}", body, path))
    return True


# --- the link (no account) ---------------------------------------------------------------------


def _find(token: str) -> AuditShare | None:
    obj = (
        AuditShare.objects.select_related("compliance_assessment__framework", "created_by")
        .filter(token_digest=links.digest(str(token)))
        .first()
    )
    return obj if obj is not None and obj.state == "open" else None


def _log(request: Request, share: AuditShare, kind: str, detail: str = "") -> None:
    AuditShareAccess.objects.create(
        share=share, kind=kind, address=_client_ip(request)[:64], detail=detail[:300]
    )
    if share.opened_at is None:
        AuditShare.objects.filter(pk=share.pk, opened_at__isnull=True).update(opened_at=timezone.now())
        _notify_opened(share)


def _notify_opened(share: AuditShare) -> None:
    if share.created_by is None:
        return
    from notifications.events import emit

    audit = share.compliance_assessment
    emit(
        "audit_share.opened",
        users=[share.created_by],
        title=f"Shared audit opened: {audit.name}",
        body=f"{share.recipient_name or share.recipient_email or 'The auditor'} opened the link.",
        link=f"/compliance-assessments/{audit.pk}",
        payload={"share": str(share.pk), "audit": str(audit.pk)},
    )


def _requirements(audit: ComplianceAssessment) -> Any:
    return (
        RequirementAssessment.objects.filter(compliance_assessment=audit, archived=False, selected=True)
        .select_related("requirement")
        .prefetch_related("applied_controls__owner", "applied_controls__owner_teams", "evidences")
        .order_by("requirement__order_id")
    )


def _latest_files(evidence_ids: set[Any]) -> dict[Any, EvidenceRevision]:
    latest: dict[Any, EvidenceRevision] = {}
    for rev in (
        EvidenceRevision.objects.filter(evidence_id__in=evidence_ids)
        .exclude(attachment="")
        .order_by("evidence_id", "-version")
    ):
        latest.setdefault(rev.evidence_id, rev)
    return latest


def pre_read(share: AuditShare) -> dict[str, Any]:
    audit = share.compliance_assessment
    visible = list(_requirements(audit))
    rows = compliance.audit_csv_rows(audit, visible)
    files_by_evidence = (
        _latest_files({e.pk for ra in visible for e in ra.evidences.all()}) if share.include_evidence else {}
    )
    requirements = []
    for ra, row in zip((ra for ra in visible if ra.requirement.assessable), rows, strict=True):
        requirements.append(
            {
                "ref_id": row["ref_id"],
                "name": row["name"],
                "section": row["section"],
                "result": row["result"],
                "status": row["status"],
                "score": row["score"],
                "observation": row["observation"],
                "answers": row["answers"],
                "applied_controls": row["applied_controls"],
                "evidences": [
                    {
                        "name": e.name,
                        "file": (
                            {"id": str(f.pk), "filename": f.filename, "size": f.size}
                            if (f := files_by_evidence.get(e.pk))
                            else None
                        ),
                    }
                    for e in ra.evidences.all()
                ],
            }
        )
    return {
        "audit": {
            "name": audit.name,
            "description": audit.description,
            "framework": str(audit.framework),
            "status": audit.status,
            "eta": audit.eta,
            "due_date": audit.due_date,
        },
        "shared_by": links.who(share.created_by),
        "note": share.note,
        "expires_at": share.expires_at,
        "include_evidence": share.include_evidence,
        "metrics": compliance.metrics(audit),
        "sections": audit_export.sections(rows),
        "requirements": requirements,
    }


PreRead = inline_serializer(
    "AuditPreRead",
    {
        "audit": serializers.DictField(),
        "shared_by": serializers.CharField(),
        "note": serializers.CharField(),
        "expires_at": serializers.DateTimeField(),
        "include_evidence": serializers.BooleanField(),
        "metrics": serializers.DictField(),
        "sections": serializers.ListField(child=serializers.DictField()),
        "requirements": serializers.ListField(child=serializers.DictField()),
    },
)


@extend_schema_serializer(component_name="AuditShareToken")
class ShareTokenSerializer(serializers.Serializer[Any]):
    token = serializers.CharField(max_length=128)


@extend_schema_serializer(component_name="AuditShareFile")
class ShareFileSerializer(ShareTokenSerializer):
    file = serializers.UUIDField()


class _Public(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def open(self, request: Request, ser_class: type[serializers.Serializer[Any]]) -> dict[str, Any]:
        ser = ser_class(data=request.data)
        ser.is_valid(raise_exception=True)
        links.throttle(request, "audit", ser.validated_data["token"])
        return dict(ser.validated_data)


class AuditShareOpenView(_Public):
    @extend_schema(request=ShareTokenSerializer, responses={200: PreRead}, summary="Open an audit share")
    def post(self, request: Request) -> Response:
        share = _find(self.open(request, ShareTokenSerializer)["token"])
        if share is None:
            return Response({"detail": LINK_INVALID}, status=status.HTTP_404_NOT_FOUND)
        _log(request, share, AuditShareAccess.Kind.VIEW)
        return Response(pre_read(share))


class AuditShareFileView(_Public):
    @extend_schema(
        request=ShareFileSerializer,
        responses={(200, "application/octet-stream"): OpenApiResponse(description="The file")},
        summary="Download an evidence file through an audit share (when it includes evidence)",
    )
    def post(self, request: Request) -> Response | FileResponse:
        data = self.open(request, ShareFileSerializer)
        share = _find(data["token"])
        missing = Response({"detail": LINK_INVALID}, status=status.HTTP_404_NOT_FOUND)
        if share is None or not share.include_evidence:
            return missing
        evidence_ids = set(
            RequirementAssessment.evidences.through.objects.filter(
                requirementassessment__in=_requirements(share.compliance_assessment)
            ).values_list("evidence_id", flat=True)
        )
        # Only the latest file of an evidence the audit shows: never an older version, never another.
        revision = _latest_files(evidence_ids)
        wanted = next((r for r in revision.values() if str(r.pk) == str(data["file"])), None)
        if wanted is None:
            return missing
        _log(request, share, AuditShareAccess.Kind.DOWNLOAD, f"{wanted.evidence} — {wanted.filename}")
        response = FileResponse(wanted.attachment.open("rb"), content_type=wanted.content_type)
        for name, value in files.download_headers(wanted.filename, wanted.content_type, inline=False).items():
            response[name] = value
        return response
