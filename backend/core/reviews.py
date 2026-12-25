"""Assessment reviews (Spec §6.9): the reviewers' verdicts, and the rule that `done` needs them all.

Audits (R2-4) and risk assessments (P1-1) follow the same rules:

- When an assessment goes into review, every reviewer gets a review waiting for them (`submitted`).
  A reviewer who already has a live review sees it waiting again; a validation stays validated.
- Only that reviewer decides: `validate` or `request-changes` (with an observation).
- Any edit to the assessment or its parts (an audit's requirements, a risk assessment's scenarios)
  makes the live reviews out of date (`deprecated`). The next review round starts fresh.
- With reviewers named, the assessment can be `done` only when each has a live, validated review.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from django.db import models, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import BaseModelSerializer, BaseModelViewSet, Conflict, ScopedRelatedField
from core.models import ComplianceAssessment, ComplianceAssessmentReview, RiskAssessment, RiskAssessmentReview

R = ComplianceAssessmentReview.State
ONLY_REVIEWER = "Only the reviewer of this review can decide it."
CHANGES_NEED_NOTE = "Say what should change."


@dataclass(frozen=True)
class Kind:
    """What differs between an audit's reviews and a risk assessment's."""

    review: type[models.Model]
    field: str  # the review's foreign key to the assessment
    noun: str  # in messages: "audit", "risk assessment"
    event: str  # event kind prefix
    link: str  # the assessment page in the web app


AUDIT = Kind(ComplianceAssessmentReview, "compliance_assessment", "audit", "audit", "/compliance-assessments")
RISK = Kind(
    RiskAssessmentReview, "risk_assessment", "risk assessment", "risk_assessment", "/risk-assessments"
)


def kind_of(assessment: models.Model) -> Kind:
    if isinstance(assessment, ComplianceAssessment):
        return AUDIT
    if isinstance(assessment, RiskAssessment):
        return RISK
    raise TypeError(f"No reviews for {type(assessment).__name__}")


def _reviews(assessment: Any) -> Any:
    k = kind_of(assessment)
    return k.review.objects.filter(**{k.field: assessment})  # type: ignore[attr-defined]


def deprecate(assessment: Any) -> int:
    """The assessment was edited: its live reviews no longer apply."""
    return int(
        _reviews(assessment)
        .filter(state__in=ComplianceAssessmentReview.LIVE)
        .update(state=R.DEPRECATED, updated_at=timezone.now())
    )


def request_reviews(assessment: Any) -> list[Any]:
    """The assessment went into review: one waiting review per reviewer (validations are kept)."""
    k = kind_of(assessment)
    live = {r.reviewer_id: r for r in _reviews(assessment).filter(state__in=ComplianceAssessmentReview.LIVE)}
    waiting = []
    for reviewer in assessment.reviewers.all():
        review = live.get(reviewer.pk)
        if review is None:
            review = k.review.objects.create(  # type: ignore[attr-defined]
                **{k.field: assessment}, folder_id=assessment.folder_id, reviewer=reviewer, state=R.SUBMITTED
            )
        elif review.state != R.VALIDATED:
            review.state = R.SUBMITTED
            review.save(update_fields=["state", "updated_at"])
        else:
            continue
        waiting.append(review)
    if waiting:
        from notifications.events import emit

        emit(
            f"{k.event}.review_requested",
            users=[r.reviewer for r in waiting],
            title=f"{k.noun.capitalize()} to review: {assessment.name}",
            body=f"The {k.noun} is ready for your review.",
            link=f"{k.link}/{assessment.pk}",
            payload={k.event: {"id": str(assessment.pk), "name": assessment.name}},
        )
    return waiting


def waiting_for(assessment: Any, named: list[Any], voided: bool = False) -> list[str]:
    """The named reviewers (emails, sorted) without a live validated review.

    `voided`: other edits sent with `done` void the validations, so every named reviewer waits.
    """
    validated: set[Any] = (
        set()
        if voided
        else set(_reviews(assessment).filter(state=R.VALIDATED).values_list("reviewer_id", flat=True))
    )
    return sorted(u.email for u in named if u.pk not in validated)


def missing_validations(assessment: Any) -> list[str]:
    """The reviewers (emails, sorted) without a live validated review; empty when none are named."""
    return waiting_for(assessment, list(assessment.reviewers.all()))


def waiting_message(emails: list[str], noun: str = "audit") -> str:
    return f"Every reviewer must validate the {noun} first. Waiting for: {', '.join(emails)}."


_REVIEW_FIELDS = (
    "id",
    "folder",
    "reviewer",
    "state",
    "observation",
    "decided_at",
    "created_at",
    "updated_at",
)


class ComplianceAssessmentReviewSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    compliance_assessment = ScopedRelatedField(read_only=True)
    reviewer = ScopedRelatedField(read_only=True)

    class Meta:
        model = ComplianceAssessmentReview
        fields = (*_REVIEW_FIELDS[:2], "compliance_assessment", *_REVIEW_FIELDS[2:])
        read_only_fields = fields


class RiskAssessmentReviewSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    risk_assessment = ScopedRelatedField(read_only=True)
    reviewer = ScopedRelatedField(read_only=True)

    class Meta:
        model = RiskAssessmentReview
        fields = (*_REVIEW_FIELDS[:2], "risk_assessment", *_REVIEW_FIELDS[2:])
        read_only_fields = fields


class VerdictSerializer(serializers.Serializer):
    observation = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")


class _ReviewViewSet(BaseModelViewSet):
    """Reviews are made by the assessment's move into review; here they are read and decided."""

    kind: ClassVar[Kind]
    http_method_names = ("get", "post", "head", "options")
    ordering_fields: ClassVar = ["created_at", "state"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", self.kind.field, "reviewer")

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        from rest_framework.exceptions import MethodNotAllowed

        raise MethodNotAllowed("POST")

    def object_permissions(self, obj: Any) -> dict[str, Any]:
        rights: dict[str, Any] = super().object_permissions(obj)
        mine = obj.reviewer_id == self.request.user.pk and obj.state in (R.CREATED, R.SUBMITTED)
        rights["actions"] = ["validate", "request_changes"] if mine else []
        return rights

    def _decide(self, request: Request, to: str) -> Response:
        k = self.kind
        review = self.get_object()
        if review.reviewer_id != request.user.pk:
            raise PermissionDenied(ONLY_REVIEWER)
        ser = VerdictSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        note = ser.validated_data["observation"].strip()
        if to == R.CHANGES_REQUESTED and not note:
            raise ValidationError({"observation": [CHANGES_NEED_NOTE]})
        with transaction.atomic():
            review = k.review.objects.select_for_update().get(pk=review.pk)  # type: ignore[attr-defined]
            if review.state not in (R.CREATED, R.SUBMITTED):
                raise Conflict("This review is already decided or out of date.")
            review.state, review.observation, review.decided_at = to, note, timezone.now()
            review.save(update_fields=["state", "observation", "decided_at", "updated_at"])
            assessment = getattr(review, k.field)
            from notifications.events import emit

            verb = "validated" if to == R.VALIDATED else "changes requested"
            emit(
                f"{k.event}.review_decided",
                users=list(assessment.authors.all()),
                title=f"Review {verb}: {assessment.name}",
                body=note or f"{request.user.email} validated the {k.noun}.",
                link=f"{k.link}/{assessment.pk}",
                payload={k.event: {"id": str(assessment.pk), "name": assessment.name}, "state": to},
            )
        data = dict(self.get_serializer(review).data)
        data["permissions"] = self.object_permissions(review)
        return Response(data)


class ComplianceAssessmentReviewViewSet(_ReviewViewSet):
    kind = AUDIT
    feature_flag = "compliance"
    model = ComplianceAssessmentReview
    serializer_class = ComplianceAssessmentReviewSerializer
    filterset_fields: ClassVar = ["compliance_assessment", "reviewer", "state"]
    # Deciding needs only sight of the review: being its reviewer is the grant (checked below).
    permission_overrides: ClassVar = {
        "validate": "view_complianceassessmentreview",
        "request_changes": "view_complianceassessmentreview",
    }

    @extend_schema(
        request=VerdictSerializer,
        responses={200: ComplianceAssessmentReviewSerializer},
        summary="Validate the audit (the reviewer)",
    )
    @action(detail=True, methods=["post"])
    def validate(self, request: Request, pk: str | None = None) -> Response:
        return self._decide(request, R.VALIDATED)

    @extend_schema(
        request=VerdictSerializer,
        responses={200: ComplianceAssessmentReviewSerializer},
        summary="Ask for changes, saying what (the reviewer)",
    )
    @action(detail=True, methods=["post"], url_path="request-changes")
    def request_changes(self, request: Request, pk: str | None = None) -> Response:
        return self._decide(request, R.CHANGES_REQUESTED)


class RiskAssessmentReviewViewSet(_ReviewViewSet):
    kind = RISK
    feature_flag = "risk"
    model = RiskAssessmentReview
    serializer_class = RiskAssessmentReviewSerializer
    filterset_fields: ClassVar = ["risk_assessment", "reviewer", "state"]
    permission_overrides: ClassVar = {
        "validate": "view_riskassessmentreview",
        "request_changes": "view_riskassessmentreview",
    }

    @extend_schema(
        request=VerdictSerializer,
        responses={200: RiskAssessmentReviewSerializer},
        summary="Validate the risk assessment (the reviewer)",
    )
    @action(detail=True, methods=["post"])
    def validate(self, request: Request, pk: str | None = None) -> Response:
        return self._decide(request, R.VALIDATED)

    @extend_schema(
        request=VerdictSerializer,
        responses={200: RiskAssessmentReviewSerializer},
        summary="Ask for changes, saying what (the reviewer)",
    )
    @action(detail=True, methods=["post"], url_path="request-changes")
    def request_changes(self, request: Request, pk: str | None = None) -> Response:
        return self._decide(request, R.CHANGES_REQUESTED)
