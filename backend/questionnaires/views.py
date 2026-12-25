"""R3-2: quick forms and the third-party portal.

A **questionnaire** is a form in the R2-4 question format. **Sending** it makes a request with its
own copy of the questions and a link, shown once (and emailed when mail is on). The person who
opens the link sees the questions, saves a draft, attaches files and submits. Submitted answers
are read-only through the link; the sender may send them back for changes. Expired or revoked
links answer 404.

A request made from a **vendor review** is the third-party portal: sending moves the review from
*Not started* to *Questionnaire sent*, and submitting moves it on to *Under review*.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, ClassVar

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_serializer, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import files, links
from core import questions as qa
from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField, request_user
from core.services import create_with_ref
from iam import rbac
from iam.models import Folder
from questionnaires.models import Questionnaire, QuestionnaireFile, QuestionnaireRequest
from vendors.models import VendorReview

LINK_INVALID = "This link is invalid, has expired, or has been withdrawn."
NOT_EDITABLE = "These answers were submitted. Ask the sender to send them back for changes."
UNANSWERED = "Answer every question with choices before you submit: {ids}."
TOO_MANY_FILES = "At most {n} files can be attached."
NO_QUESTIONS = "Add at least one question first."
SCORE_BOUNDS = (-1_000_000, 1_000_000)


def link_path(token: str) -> str:
    return f"/form/{token}"


def _validated_questions(value: Any) -> list[dict[str, Any]]:
    try:
        return qa.validate_questions(value) if value else []
    except qa.QuestionError as exc:
        raise ValidationError({"questions": exc.messages}) from exc


# --- questionnaires ---------------------------------------------------------------------------


@extend_schema_serializer(component_name="QuestionnaireForm")
class QuestionnaireSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    requests_count = serializers.SerializerMethodField()

    class Meta:
        model = Questionnaire
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "intro",
            "questions",
            "requests_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("ref_id", "created_at", "updated_at")

    def get_requests_count(self, obj: Questionnaire) -> int:
        return obj.requests.count()

    def validate_questions(self, value: Any) -> list[dict[str, Any]]:
        return _validated_questions(value)


class QuestionnaireViewSet(BaseModelViewSet):
    model = Questionnaire
    serializer_class = QuestionnaireSerializer
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "created_at", "updated_at"]
    ordering: ClassVar = ["name"]
    filterset_fields: ClassVar = ["folder"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder")

    def save_new(self, serializer: Any) -> None:
        serializer.instance = create_with_ref(Questionnaire, dict(serializer.validated_data))


# --- requests (authenticated side) ---------------------------------------------------------------


class QuestionnaireRequestSerializer(BaseModelSerializer):
    questionnaire = ScopedRelatedField(model=Questionnaire)
    vendor_review = ScopedRelatedField(model=VendorReview, required=False, allow_null=True)
    folder = ScopedRelatedField(read_only=True)
    sent_by = ScopedRelatedField(read_only=True)
    link_state = serializers.CharField(read_only=True)
    files = serializers.SerializerMethodField()
    days = serializers.IntegerField(
        write_only=True, min_value=1, max_value=90, default=14, help_text="How long the link works"
    )

    class Meta:
        model = QuestionnaireRequest
        fields = (
            "id",
            "questionnaire",
            "vendor_review",
            "folder",
            "title",
            "intro",
            "questions",
            "recipient_name",
            "recipient_email",
            "note",
            "days",
            "sent_by",
            "status",
            "link_state",
            "expires_at",
            "revoked_at",
            "answers",
            "result",
            "score",
            "submitted_by",
            "submitted_at",
            "return_note",
            "files",
            "created_at",
        )
        read_only_fields = (
            "title",
            "intro",
            "questions",
            "status",
            "expires_at",
            "revoked_at",
            "answers",
            "result",
            "score",
            "submitted_by",
            "submitted_at",
            "return_note",
            "created_at",
        )

    def get_files(self, obj: QuestionnaireRequest) -> list[dict[str, Any]]:
        return [
            {"id": str(f.pk), "filename": f.filename, "size": f.size, "created_at": f.created_at}
            for f in obj.files.all()
        ]


RequestCreated = inline_serializer(
    "QuestionnaireRequestCreated",
    {
        "request": QuestionnaireRequestSerializer(),
        "link": serializers.CharField(help_text="Shown once: the link to send"),
        "emailed": serializers.BooleanField(),
    },
)


class QuestionnaireRequestViewSet(BaseModelViewSet):
    """Who may add requests in a domain sends questionnaires there; listed per questionnaire or review."""

    model = QuestionnaireRequest
    serializer_class = QuestionnaireRequestSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]
    filterset_fields: ClassVar = ["questionnaire", "vendor_review", "status"]
    search_fields: ClassVar = ["title", "recipient_name", "recipient_email"]
    ordering_fields: ClassVar = ["created_at", "expires_at", "submitted_at"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {
        "revoke": "change_questionnairerequest",
        "send_back": "change_questionnairerequest",
    }

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "sent_by", "questionnaire", "vendor_review")
            .prefetch_related("files")
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        review = validated_data.get("vendor_review")
        folder: Folder = review.folder if review is not None else validated_data["questionnaire"].folder
        return folder

    @extend_schema(
        request=QuestionnaireRequestSerializer,
        responses={201: RequestCreated},
        summary="Send a questionnaire by link (the link is shown once)",
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not self.may_create_somewhere():
            raise PermissionDenied()
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        days = data.pop("days")
        form: Questionnaire = data["questionnaire"]
        if not form.questions:
            raise ValidationError({"questionnaire": [NO_QUESTIONS]})
        review: VendorReview | None = data.get("vendor_review")
        if review is not None and not data.get("recipient_email"):
            data["recipient_email"] = review.vendor.contact_email
        user = request_user(request)
        token, digest = links.new_token()
        with transaction.atomic():
            folder = self.check_create(data)
            obj = QuestionnaireRequest.objects.create(
                **data,
                folder=folder,
                title=form.name if review is None else f"{form.name}: {review.vendor.name}",
                intro=form.intro,
                questions=form.questions,
                sent_by=user,
                token_digest=digest,
                expires_at=timezone.now() + timedelta(days=days),
            )
            if review is not None and review.status == VendorReview.Status.NOT_STARTED:
                review.status = VendorReview.Status.QUESTIONNAIRE_SENT
                review.save(update_fields=["status", "updated_at"])
            emailed = _mail(obj, token, user)
        return Response(
            {
                "request": self.get_serializer(obj).data,
                "link": links.link_url(link_path(token)),
                "emailed": emailed,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        request=None, responses={200: QuestionnaireRequestSerializer}, summary="Stop the link working"
    )
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        if obj.revoked_at is None:
            obj.revoked_at = timezone.now()
            obj.save(update_fields=["revoked_at", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @extend_schema(
        request=inline_serializer("SendBack", {"note": serializers.CharField(max_length=2000)}),
        responses={200: QuestionnaireRequestSerializer},
        summary="Send submitted answers back for changes (the same link opens them again)",
    )
    @action(detail=True, methods=["post"], url_path="send-back")
    def send_back(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        note = str(request.data.get("note", "")).strip()[:2000] if hasattr(request.data, "get") else ""
        if not note:
            raise ValidationError({"note": ["Say what should change."]})
        if obj.status != QuestionnaireRequest.Status.SUBMITTED or obj.link_state != "submitted":
            raise ValidationError(
                {"non_field_errors": ["Only submitted answers on a working link can be sent back."]}
            )
        obj.status = QuestionnaireRequest.Status.RETURNED
        obj.return_note = note
        obj.save(update_fields=["status", "return_note", "updated_at"])
        return Response(self.get_serializer(obj).data)

    @extend_schema(
        responses={(200, "application/octet-stream"): OpenApiResponse(description="The file")},
        summary="Download a file attached to the answers",
    )
    @action(detail=True, methods=["get"], url_path=r"files/(?P<file_id>[0-9a-f-]{36})")
    def file(self, request: Request, pk: str | None = None, file_id: str | None = None) -> FileResponse:
        obj = self.get_object()
        row = obj.files.filter(pk=file_id).first()
        if row is None:
            raise Http404
        response = FileResponse(row.attachment.open("rb"), content_type=row.content_type)
        for name, value in files.download_headers(row.filename, row.content_type, inline=False).items():
            response[name] = value
        return response


def _mail(obj: QuestionnaireRequest, token: str, user: Any) -> bool:
    if not (settings.MAIL_ENABLED and obj.recipient_email):
        return False
    from notifications.tasks import send_email

    body = (
        f"{links.who(user)} asks you to answer a questionnaire: {obj.title}. Open the link to answer; "
        f"you can save a draft and come back. It works until {obj.expires_at:%Y-%m-%d}."
    )
    if obj.note:
        body += f"\n\n{obj.note}"
    path = link_path(token)
    transaction.on_commit(lambda: send_email(obj.recipient_email, f"Questionnaire: {obj.title}", body, path))
    return True


# --- the link (no account) ---------------------------------------------------------------------


def _find(token: str, *, lock: bool = False) -> QuestionnaireRequest | None:
    qs = QuestionnaireRequest.objects.select_related("sent_by", "vendor_review")
    if lock:
        qs = qs.select_for_update(of=("self",))
    obj = qs.filter(token_digest=links.digest(str(token))).first()
    return obj if obj is not None and obj.link_state in ("open", "submitted") else None


def _public(obj: QuestionnaireRequest) -> dict[str, Any]:
    return {
        "title": obj.title,
        "intro": obj.intro,
        "note": obj.note,
        "sent_by": links.who(obj.sent_by),
        "recipient_name": obj.recipient_name,
        "expires_at": obj.expires_at,
        "questions": obj.questions,
        "answers": obj.answers,
        "status": obj.status,
        "editable": obj.status in QuestionnaireRequest.EDITABLE,
        "return_note": obj.return_note if obj.status == QuestionnaireRequest.Status.RETURNED else "",
        "submitted_by": obj.submitted_by,
        "submitted_at": obj.submitted_at,
        "files": [{"id": str(f.pk), "filename": f.filename, "size": f.size} for f in obj.files.all()],
        "max_files": QuestionnaireFile.MAX_PER_REQUEST,
        "max_size_mb": settings.ATTACHMENT_MAX_SIZE_MB,
    }


PublicForm = inline_serializer(
    "QuestionnaireLink",
    {
        "title": serializers.CharField(),
        "intro": serializers.CharField(),
        "note": serializers.CharField(),
        "sent_by": serializers.CharField(),
        "recipient_name": serializers.CharField(),
        "expires_at": serializers.DateTimeField(),
        "questions": serializers.ListField(child=serializers.DictField()),
        "answers": serializers.DictField(),
        "status": serializers.CharField(),
        "editable": serializers.BooleanField(),
        "return_note": serializers.CharField(),
        "submitted_by": serializers.CharField(),
        "submitted_at": serializers.DateTimeField(allow_null=True),
        "files": serializers.ListField(child=serializers.DictField()),
        "max_files": serializers.IntegerField(),
        "max_size_mb": serializers.IntegerField(),
    },
)


@extend_schema_serializer(component_name="QuestionnaireLinkToken")
class TokenSerializer(serializers.Serializer[Any]):
    token = serializers.CharField(max_length=128)


@extend_schema_serializer(component_name="QuestionnaireLinkSave")
class SaveSerializer(TokenSerializer):
    answers = serializers.DictField(required=False, default=dict)
    submit = serializers.BooleanField(required=False, default=False)
    submitted_by = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


@extend_schema_serializer(component_name="QuestionnaireLinkUpload")
class UploadSerializer(TokenSerializer):
    attachment = serializers.FileField()


@extend_schema_serializer(component_name="QuestionnaireLinkRemoveFile")
class RemoveFileSerializer(TokenSerializer):
    file = serializers.UUIDField()


class _Public(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def open(self, request: Request, ser_class: type[serializers.Serializer[Any]]) -> dict[str, Any]:
        ser = ser_class(data=request.data)
        ser.is_valid(raise_exception=True)
        links.throttle(request, "form", ser.validated_data["token"])
        return dict(ser.validated_data)

    def not_found(self) -> Response:
        return Response({"detail": LINK_INVALID}, status=status.HTTP_404_NOT_FOUND)


class QuestionnaireLinkView(_Public):
    @extend_schema(request=TokenSerializer, responses={200: PublicForm}, summary="Open a questionnaire link")
    def post(self, request: Request) -> Response:
        data = self.open(request, TokenSerializer)
        obj = _find(data["token"])
        return Response(_public(obj)) if obj is not None else self.not_found()


class QuestionnaireSaveView(_Public):
    @extend_schema(
        request=SaveSerializer,
        responses={200: PublicForm},
        summary="Save answers as a draft, or submit them (`submit: true`)",
    )
    def post(self, request: Request) -> Response:
        data = self.open(request, SaveSerializer)
        with transaction.atomic():
            obj = _find(data["token"], lock=True)
            if obj is None:
                return self.not_found()
            if obj.status not in QuestionnaireRequest.EDITABLE:
                raise ValidationError({"non_field_errors": [NOT_EDITABLE]})
            try:
                answers = qa.validate_answers(obj.questions, data["answers"])
            except qa.QuestionError as exc:
                raise ValidationError({"answers": exc.messages}) from exc
            obj.answers = answers
            if data["submit"]:
                missing = [q["id"] for q in obj.questions if q["type"] != "text" and q["id"] not in answers]
                if missing:
                    raise ValidationError({"answers": [UNANSWERED.format(ids=", ".join(missing))]})
                name = data["submitted_by"].strip()
                if not name:
                    raise ValidationError({"submitted_by": ["Say who is answering."]})
                result, score = qa.compute(obj.questions, answers, *SCORE_BOUNDS)
                obj.result = result or ""
                obj.score = score
                obj.status = QuestionnaireRequest.Status.SUBMITTED
                obj.submitted_by = name
                obj.submitted_at = timezone.now()
                _move_review(obj)
                _notify(obj)
            else:
                obj.status = QuestionnaireRequest.Status.DRAFT
            obj.save()
        return Response(_public(obj))


class QuestionnaireUploadView(_Public):
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @extend_schema(
        request={"multipart/form-data": UploadSerializer},
        responses={201: PublicForm},
        summary="Attach a file to the answers (while they can be changed)",
    )
    def post(self, request: Request) -> Response:
        data = self.open(request, UploadSerializer)
        checked = files.check_upload(data["attachment"])
        with transaction.atomic():
            obj = _find(data["token"], lock=True)
            if obj is None:
                return self.not_found()
            if obj.status not in QuestionnaireRequest.EDITABLE:
                raise ValidationError({"non_field_errors": [NOT_EDITABLE]})
            if obj.files.count() >= QuestionnaireFile.MAX_PER_REQUEST:
                raise ValidationError(
                    {"attachment": [TOO_MANY_FILES.format(n=QuestionnaireFile.MAX_PER_REQUEST)]}
                )
            QuestionnaireFile.objects.create(
                request=obj,
                folder=obj.folder,
                attachment=data["attachment"],
                filename=checked.filename,
                size=checked.size,
                content_type=checked.content_type,
                hash=checked.sha256,
            )
        return Response(_public(obj), status=status.HTTP_201_CREATED)


class QuestionnaireRemoveFileView(_Public):
    @extend_schema(
        request=RemoveFileSerializer, responses={200: PublicForm}, summary="Remove an attached file"
    )
    def post(self, request: Request) -> Response:
        data = self.open(request, RemoveFileSerializer)
        with transaction.atomic():
            obj = _find(data["token"], lock=True)
            if obj is None:
                return self.not_found()
            if obj.status not in QuestionnaireRequest.EDITABLE:
                raise ValidationError({"non_field_errors": [NOT_EDITABLE]})
            row = obj.files.filter(pk=data["file"]).first()
            if row is not None:
                row.delete()
        return Response(_public(obj))


def _move_review(obj: QuestionnaireRequest) -> None:
    review = obj.vendor_review
    if review is not None and review.status in (
        VendorReview.Status.NOT_STARTED,
        VendorReview.Status.QUESTIONNAIRE_SENT,
    ):
        review.status = VendorReview.Status.UNDER_REVIEW
        review.save(update_fields=["status", "updated_at"])


def _notify(obj: QuestionnaireRequest) -> None:
    from notifications.events import emit

    users = [obj.sent_by] if obj.sent_by is not None else []
    if obj.vendor_review is not None:
        users += list(obj.vendor_review.reviewers.all())
    link = (
        f"/vendor-reviews/{obj.vendor_review_id}"
        if obj.vendor_review_id
        else f"/questionnaires/{obj.questionnaire_id}"
    )
    emit(
        "questionnaire.submitted",
        users=[u for u in users if rbac.can_on_object(u, "view", obj)],
        title=f"Questionnaire answered: {obj.title}",
        body=f"{obj.submitted_by} submitted the answers.",
        link=link,
        payload={"request": str(obj.pk)},
    )
