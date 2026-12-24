"""Audit reviews (R2-4, Spec §6.9): the reviewers' verdicts, and the rule that `done` needs them all.

- When an audit goes into review, every reviewer gets a review waiting for them (`submitted`).
  A reviewer who already has a live review sees it waiting again; a validation stays validated.
- Only that reviewer decides: `validate` or `request-changes` (with an observation).
- Any edit to the audit or its requirements makes the live reviews out of date (`deprecated`).
  The next review round starts fresh.
- With reviewers named, the audit can be `done` only when each has a live, validated review.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import BaseModelSerializer, BaseModelViewSet, Conflict, ScopedRelatedField
from core.models import ComplianceAssessment, ComplianceAssessmentReview

R = ComplianceAssessmentReview.State
ONLY_REVIEWER = "Only the reviewer of this review can decide it."
CHANGES_NEED_NOTE = "Say what should change."


def deprecate(audit: ComplianceAssessment) -> int:
    """The audit was edited: its live reviews no longer apply."""
    return ComplianceAssessmentReview.objects.filter(
        compliance_assessment=audit, state__in=ComplianceAssessmentReview.LIVE
    ).update(state=R.DEPRECATED, updated_at=timezone.now())


def request_reviews(audit: ComplianceAssessment) -> list[ComplianceAssessmentReview]:
    """The audit went into review: one waiting review per reviewer (validations are kept)."""
    live = {
        r.reviewer_id: r
        for r in ComplianceAssessmentReview.objects.filter(
            compliance_assessment=audit, state__in=ComplianceAssessmentReview.LIVE
        )
    }
    waiting = []
    for reviewer in audit.reviewers.all():
        review = live.get(reviewer.pk)
        if review is None:
            review = ComplianceAssessmentReview.objects.create(
                compliance_assessment=audit, folder_id=audit.folder_id, reviewer=reviewer, state=R.SUBMITTED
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
            "audit.review_requested",
            users=[r.reviewer for r in waiting],
            title=f"Audit to review: {audit.name}",
            body="The audit is ready for your review.",
            link=f"/compliance-assessments/{audit.pk}",
            payload={"audit": {"id": str(audit.pk), "name": audit.name}},
        )
    return waiting


def missing_validations(audit: ComplianceAssessment) -> list[str]:
    """The reviewers (emails, sorted) without a live validated review; empty when none are named."""
    validated = set(
        ComplianceAssessmentReview.objects.filter(compliance_assessment=audit, state=R.VALIDATED).values_list(
            "reviewer_id", flat=True
        )
    )
    return sorted(u.email for u in audit.reviewers.all() if u.pk not in validated)


def waiting_message(emails: list[str]) -> str:
    return f"Every reviewer must validate the audit first. Waiting for: {', '.join(emails)}."


class ComplianceAssessmentReviewSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    compliance_assessment = ScopedRelatedField(read_only=True)
    reviewer = ScopedRelatedField(read_only=True)

    class Meta:
        model = ComplianceAssessmentReview
        fields = (
            "id",
            "folder",
            "compliance_assessment",
            "reviewer",
            "state",
            "observation",
            "decided_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class VerdictSerializer(serializers.Serializer):
    observation = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")


class ComplianceAssessmentReviewViewSet(BaseModelViewSet):
    """Reviews are made by the audit's move into review; here they are read and decided."""

    feature_flag = "compliance"
    model = ComplianceAssessmentReview
    serializer_class = ComplianceAssessmentReviewSerializer
    http_method_names = ("get", "post", "head", "options")
    filterset_fields: ClassVar = ["compliance_assessment", "reviewer", "state"]
    ordering_fields: ClassVar = ["created_at", "state"]
    ordering: ClassVar = ["-created_at"]
    # Deciding needs only sight of the review: being its reviewer is the grant (checked below).
    permission_overrides: ClassVar = {
        "validate": "view_complianceassessmentreview",
        "request_changes": "view_complianceassessmentreview",
    }

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", "compliance_assessment", "reviewer")

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        from rest_framework.exceptions import MethodNotAllowed

        raise MethodNotAllowed("POST")

    def object_permissions(self, obj: Any) -> dict[str, Any]:
        rights: dict[str, Any] = super().object_permissions(obj)
        mine = obj.reviewer_id == self.request.user.pk and obj.state in (R.CREATED, R.SUBMITTED)
        rights["actions"] = ["validate", "request_changes"] if mine else []
        return rights

    def _decide(self, request: Request, to: str) -> Response:
        review = self.get_object()
        if review.reviewer_id != request.user.pk:
            raise PermissionDenied(ONLY_REVIEWER)
        ser = VerdictSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        note = ser.validated_data["observation"].strip()
        if to == R.CHANGES_REQUESTED and not note:
            raise ValidationError({"observation": [CHANGES_NEED_NOTE]})
        with transaction.atomic():
            review = ComplianceAssessmentReview.objects.select_for_update().get(pk=review.pk)
            if review.state not in (R.CREATED, R.SUBMITTED):
                raise Conflict("This review is already decided or out of date.")
            review.state, review.observation, review.decided_at = to, note, timezone.now()
            review.save(update_fields=["state", "observation", "decided_at", "updated_at"])
            audit = review.compliance_assessment
            from notifications.events import emit

            verb = "validated" if to == R.VALIDATED else "changes requested"
            emit(
                "audit.review_decided",
                users=list(audit.authors.all()),
                title=f"Review {verb}: {audit.name}",
                body=note or f"{request.user.email} validated the audit.",
                link=f"/compliance-assessments/{audit.pk}",
                payload={"audit": {"id": str(audit.pk), "name": audit.name}, "state": to},
            )
        data = dict(self.get_serializer(review).data)
        data["permissions"] = self.object_permissions(review)
        return Response(data)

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
