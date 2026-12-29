"""Third-party governance API (release 2, request 6): vendors, reviews, findings and the KPIs."""

from __future__ import annotations

import datetime
import uuid
from typing import Any, ClassVar

import django_filters
from django.db.models import Count, Max, Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import clock
from core.api import BaseModelSerializer, BaseModelViewSet, FeatureFlagRequired, ScopedRelatedField
from core.models import Evidence, FilteringLabel, RiskScenario
from core.services import create_with_ref
from iam import rbac
from iam.models import Folder, User
from secops.views import _DomainNamed
from vendors.models import Vendor, VendorFinding, VendorReview, next_review_due

#: Alerts look this far ahead.
RENEWAL_WINDOW_DAYS = 60
REVIEW_WINDOW_DAYS = 30
HIGH_RISK_SCORE = 70


def _annotated(qs: Any) -> Any:
    return qs.annotate(
        last_approved=Max("reviews__completed_date", filter=Q(reviews__status=VendorReview.Status.APPROVED)),
        open_findings=Count(
            "findings", filter=Q(findings__status__in=VendorFinding.OPEN_STATES), distinct=True
        ),
        open_reviews=Count("reviews", filter=~Q(reviews__status__in=VendorReview.CLOSED), distinct=True),
    )


def is_high_risk(vendor: Vendor) -> bool:
    return vendor.criticality in {Vendor.Tier.CRITICAL, Vendor.Tier.HIGH} or (
        vendor.risk_score is not None and vendor.risk_score >= HIGH_RISK_SCORE
    )


# --- vendors -------------------------------------------------------------------------------


class VendorSerializer(_DomainNamed):
    name_taken = "A vendor with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)
    last_review_date = serializers.SerializerMethodField()
    next_review_due = serializers.SerializerMethodField()
    review_overdue = serializers.SerializerMethodField()
    open_findings = serializers.SerializerMethodField()
    high_risk = serializers.SerializerMethodField()

    class Meta:
        model = Vendor
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "category",
            "service",
            "criticality",
            "data_classification",
            "status",
            "owner",
            "website",
            "contact_email",
            "contract_start",
            "contract_end",
            "risk_score",
            "review_frequency",
            "filtering_labels",
            "last_review_date",
            "next_review_due",
            "review_overdue",
            "open_findings",
            "high_risk",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def _last(self, obj: Vendor) -> datetime.date | None:
        if hasattr(obj, "last_approved"):
            return obj.last_approved  # type: ignore[no-any-return]
        return obj.reviews.filter(status=VendorReview.Status.APPROVED).aggregate(d=Max("completed_date"))["d"]

    def get_last_review_date(self, obj: Vendor) -> str | None:
        last = self._last(obj)
        return last.isoformat() if last else None

    def get_next_review_due(self, obj: Vendor) -> str | None:
        if obj.status == Vendor.Status.OFFBOARDED:
            return None
        return next_review_due(obj, self._last(obj), clock.today()).isoformat()

    def get_review_overdue(self, obj: Vendor) -> bool:
        if obj.status == Vendor.Status.OFFBOARDED:
            return False
        last = self._last(obj)
        # Never reviewed counts as overdue once the vendor is active; onboarding has its first review open.
        if last is None:
            return obj.status == Vendor.Status.ACTIVE
        return next_review_due(obj, last, clock.today()) < clock.today()

    def get_open_findings(self, obj: Vendor) -> int:
        if hasattr(obj, "open_findings"):
            return int(obj.open_findings)
        return obj.findings.filter(status__in=VendorFinding.OPEN_STATES).count()

    def get_high_risk(self, obj: Vendor) -> bool:
        return is_high_risk(obj)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        start = attrs.get("contract_start", getattr(self.instance, "contract_start", None))
        end = attrs.get("contract_end", getattr(self.instance, "contract_end", None))
        if start and end and end < start:
            raise ValidationError({"contract_end": ["The contract ends before it starts."]})
        return attrs


class VendorFilter(django_filters.FilterSet):
    overdue = django_filters.BooleanFilter(method="filter_overdue")
    high_risk = django_filters.BooleanFilter(method="filter_high_risk")

    class Meta:
        model = Vendor
        fields: ClassVar = ["folder", "category", "criticality", "data_classification", "status", "owner"]

    def filter_overdue(self, qs: Any, name: str, value: bool) -> Any:
        """The same rule as `review_overdue`, in SQL (the queryset carries `last_approved`)."""
        today = clock.today()
        late = (
            Q(last_approved__isnull=True, status=Vendor.Status.ACTIVE)
            | Q(
                last_approved__lt=today - datetime.timedelta(days=365),
                review_frequency=Vendor.Frequency.ANNUAL,
            )
            | Q(
                last_approved__lt=today - datetime.timedelta(days=182),
                review_frequency=Vendor.Frequency.SEMI_ANNUAL,
            )
        ) & ~Q(status=Vendor.Status.OFFBOARDED)
        return qs.filter(late) if value else qs.exclude(late)

    def filter_high_risk(self, qs: Any, name: str, value: bool) -> Any:
        high = Q(criticality__in=[Vendor.Tier.CRITICAL, Vendor.Tier.HIGH]) | Q(
            risk_score__gte=HIGH_RISK_SCORE
        )
        return qs.filter(high) if value else qs.exclude(high)


class VendorViewSet(BaseModelViewSet):
    feature_flag = "third_party"
    model = Vendor
    serializer_class = VendorSerializer
    filterset_class = VendorFilter
    search_fields: ClassVar = ["name", "ref_id", "description", "service"]
    ordering_fields: ClassVar = [
        "ref_id",
        "name",
        "criticality",
        "risk_score",
        "contract_end",
        "status",
        "created_at",
    ]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return _annotated(
            super().get_queryset().select_related("folder").prefetch_related("owner", "filtering_labels")
        )

    def save_new(self, serializer: Any) -> None:
        vendor = create_with_ref(Vendor, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=vendor.pk)

    def perform_update(self, serializer: Any) -> None:
        super().perform_update(serializer)
        serializer.instance = self.get_queryset().get(pk=serializer.instance.pk)


# --- reviews -------------------------------------------------------------------------------

EVIDENCE_KINDS = {k for k, _ in VendorReview.EvidenceKind.choices}


class VendorReviewSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    vendor = ScopedRelatedField(model=Vendor)
    reviewers = ScopedRelatedField(model=User, many=True, required=False)
    evidences = ScopedRelatedField(model=Evidence, many=True, required=False)
    overdue = serializers.SerializerMethodField()
    next_statuses = serializers.SerializerMethodField()

    class Meta:
        model = VendorReview
        fields = (
            "id",
            "ref_id",
            "name",
            "folder",
            "vendor",
            "status",
            "due_date",
            "completed_date",
            "reviewers",
            "evidence_refs",
            "evidences",
            "conclusion",
            "overdue",
            "next_statuses",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_overdue(self, obj: VendorReview) -> bool:
        return bool(obj.due_date and obj.status not in VendorReview.CLOSED and obj.due_date < clock.today())

    def get_next_statuses(self, obj: VendorReview) -> list[str]:
        return list(VendorReview.FLOW.get(obj.status, ()))

    def validate_vendor(self, vendor: Vendor) -> Vendor:
        if self.instance is not None and vendor.pk != self.instance.vendor_id:
            raise ValidationError("A review stays with its vendor.")
        return vendor

    def validate_evidence_refs(self, value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list) or len(value) > 50:
            raise ValidationError("Expected a list of at most 50 references.")
        out = []
        for i, item in enumerate(value):
            if not isinstance(item, dict) or item.get("kind") not in EVIDENCE_KINDS:
                raise ValidationError(f"Item {i + 1}: choose a kind ({', '.join(sorted(EVIDENCE_KINDS))}).")
            reference = str(item.get("reference", "")).strip()[:300]
            valid_until = item.get("valid_until") or None
            if valid_until is not None:
                try:
                    valid_until = datetime.date.fromisoformat(str(valid_until)).isoformat()
                except ValueError as exc:
                    raise ValidationError(f"Item {i + 1}: valid until is YYYY-MM-DD.") from exc
            out.append({"kind": item["kind"], "reference": reference, "valid_until": valid_until})
        return out

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        before = getattr(self.instance, "status", None)
        after = attrs.get("status", before or VendorReview.Status.NOT_STARTED)
        if before is not None and after != before and after not in VendorReview.FLOW[before]:
            labels = dict(VendorReview.Status.choices)
            allowed = ", ".join(str(labels[s]) for s in VendorReview.FLOW[before]) or "none (closed)"
            raise ValidationError({"status": [f"From {labels[before]} the review can move to: {allowed}."]})
        if after in VendorReview.CLOSED and not attrs.get(
            "completed_date", getattr(self.instance, "completed_date", None)
        ):
            attrs["completed_date"] = clock.today()
        if after == VendorReview.Status.APPROVED:
            refs = attrs.get("evidence_refs", getattr(self.instance, "evidence_refs", []))
            evidences = attrs.get("evidences")
            has_files = bool(evidences) or (
                evidences is None and self.instance is not None and self.instance.evidences.exists()
            )
            if not refs and not has_files:
                raise ValidationError(
                    {
                        "evidence_refs": [
                            "Record the evidence reviewed (SOC 2, ISO 27001, pentest…) to approve."
                        ]
                    }
                )
        return attrs


class VendorReviewFilter(django_filters.FilterSet):
    open = django_filters.BooleanFilter(method="filter_open")

    class Meta:
        model = VendorReview
        fields: ClassVar = ["folder", "vendor", "status", "reviewers"]

    def filter_open(self, qs: Any, name: str, value: bool) -> Any:
        return (
            qs.exclude(status__in=VendorReview.CLOSED) if value else qs.filter(status__in=VendorReview.CLOSED)
        )


class VendorReviewViewSet(BaseModelViewSet):
    feature_flag = "third_party"
    model = VendorReview
    serializer_class = VendorReviewSerializer
    filterset_class = VendorReviewFilter
    search_fields: ClassVar = ["name", "ref_id", "vendor__name", "conclusion"]
    ordering_fields: ClassVar = ["ref_id", "name", "status", "due_date", "completed_date", "created_at"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "vendor")
            .prefetch_related("reviewers", "evidences")
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["vendor"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        data = dict(serializer.validated_data)
        data["folder"] = data["vendor"].folder
        review = create_with_ref(VendorReview, data)
        serializer.instance = self.get_queryset().get(pk=review.pk)


# --- findings ------------------------------------------------------------------------------


class VendorFindingSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    vendor = ScopedRelatedField(model=Vendor)
    review = ScopedRelatedField(model=VendorReview, required=False, allow_null=True)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    risk_scenarios = ScopedRelatedField(model=RiskScenario, many=True, required=False)
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = VendorFinding
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "vendor",
            "review",
            "severity",
            "status",
            "owner",
            "due_date",
            "risk_scenarios",
            "overdue",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_overdue(self, obj: VendorFinding) -> bool:
        return bool(obj.due_date and obj.status in VendorFinding.OPEN_STATES and obj.due_date < clock.today())

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        vendor = attrs.get("vendor", getattr(self.instance, "vendor", None))
        if self.instance is not None and vendor is not None and vendor.pk != self.instance.vendor_id:
            raise ValidationError({"vendor": ["A finding stays with its vendor."]})
        review = attrs.get("review", getattr(self.instance, "review", None))
        if review is not None and vendor is not None and review.vendor_id != vendor.pk:
            raise ValidationError({"review": ["That review is of another vendor."]})
        return attrs


class VendorFindingFilter(django_filters.FilterSet):
    open = django_filters.BooleanFilter(method="filter_open")

    class Meta:
        model = VendorFinding
        fields: ClassVar = ["folder", "vendor", "review", "severity", "status", "owner", "risk_scenarios"]

    def filter_open(self, qs: Any, name: str, value: bool) -> Any:
        states = VendorFinding.OPEN_STATES
        return qs.filter(status__in=states) if value else qs.exclude(status__in=states)


class VendorFindingViewSet(BaseModelViewSet):
    feature_flag = "third_party"
    model = VendorFinding
    serializer_class = VendorFindingSerializer
    filterset_class = VendorFindingFilter
    search_fields: ClassVar = ["name", "ref_id", "description", "vendor__name"]
    ordering_fields: ClassVar = ["ref_id", "name", "severity", "status", "due_date", "created_at"]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "vendor", "review")
            .prefetch_related("owner", "risk_scenarios")
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["vendor"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        data = dict(serializer.validated_data)
        data["folder"] = data["vendor"].folder
        finding = create_with_ref(VendorFinding, data)
        serializer.instance = self.get_queryset().get(pk=finding.pk)


# --- KPIs and alerts -----------------------------------------------------------------------


class ThirdPartyOverviewView(APIView):
    """GET /api/third-party/overview/?folder=: the four KPIs, the tier mix and what needs attention."""

    # P5 (pen test): naming only the flag here dropped the default sign-in check.
    permission_classes = (IsAuthenticated, FeatureFlagRequired)
    feature_flag = "third_party"

    @extend_schema(
        parameters=[OpenApiParameter("folder", OpenApiTypes.UUID, required=False)],
        responses={200: OpenApiTypes.OBJECT},
        operation_id="third_party_overview",
    )
    def get(self, request: Request) -> Response:
        today = clock.today()
        vendors = Vendor.objects.filter(pk__in=rbac.viewable_ids(request.user, Vendor))
        findings = VendorFinding.objects.filter(pk__in=rbac.viewable_ids(request.user, VendorFinding))
        folder = request.query_params.get("folder")
        if folder:
            try:
                folder_id = uuid.UUID(folder)
            except ValueError as exc:
                raise ValidationError({"folder": ["Not a domain id."]}) from exc
            vendors = vendors.filter(folder_id=folder_id)
            findings = findings.filter(folder_id=folder_id)
        live = list(_annotated(vendors.exclude(status=Vendor.Status.OFFBOARDED)).select_related("folder"))
        ser = VendorSerializer(context={"request": request})
        alerts: list[dict[str, Any]] = []
        overdue = 0
        for v in live:
            due = next_review_due(v, v.last_approved, today)
            if ser.get_review_overdue(v):
                overdue += 1
                alerts.append(_alert("review_overdue", v, due, today))
            elif v.last_approved is not None and (due - today).days <= REVIEW_WINDOW_DAYS:
                alerts.append(_alert("review_due", v, due, today))
            if v.contract_end and 0 <= (v.contract_end - today).days <= RENEWAL_WINDOW_DAYS:
                alerts.append(_alert("renewal", v, v.contract_end, today))
            elif v.contract_end and v.contract_end < today and v.status == Vendor.Status.ACTIVE:
                alerts.append(_alert("contract_expired", v, v.contract_end, today))
        open_findings = findings.filter(status__in=VendorFinding.OPEN_STATES)
        late = open_findings.filter(due_date__lt=today).select_related("vendor")[:20]
        for f in late:
            alerts.append(
                {
                    "kind": "finding_overdue",
                    "vendor": {"id": str(f.vendor_id), "str": f.vendor.name},
                    "object": {"id": str(f.pk), "str": f.name},
                    "date": f.due_date.isoformat() if f.due_date else None,
                    "days": (f.due_date - today).days if f.due_date else None,
                }
            )
        order = {
            "review_overdue": 0,
            "contract_expired": 1,
            "finding_overdue": 2,
            "renewal": 3,
            "review_due": 4,
        }
        alerts.sort(key=lambda a: (order[a["kind"]], a["days"] if a["days"] is not None else 0))
        tiers = {t: 0 for t, _ in Vendor.Tier.choices}
        for v in live:
            tiers[v.criticality] += 1
        return Response(
            {
                "kpis": {
                    "total_vendors": len(live),
                    "overdue_reviews": overdue,
                    "high_risk_vendors": sum(1 for v in live if is_high_risk(v)),
                    "open_findings": open_findings.count(),
                },
                "tiers": [{"tier": t, "count": n} for t, n in tiers.items()],
                "findings_by_severity": list(
                    open_findings.values("severity").annotate(count=Count("id")).order_by("-severity")
                ),
                "alerts": alerts[:50],
            }
        )


def _alert(kind: str, vendor: Vendor, date: datetime.date, today: datetime.date) -> dict[str, Any]:
    return {
        "kind": kind,
        "vendor": {"id": str(vendor.pk), "str": vendor.name},
        "object": None,
        "date": date.isoformat(),
        "days": (date - today).days,
    }
