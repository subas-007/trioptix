"""Campaigns (R2-4): one framework audited over several perimeters, with shared dates.

Creating a campaign creates one audit per perimeter, named after the campaign. Adding a perimeter
later adds its audit. Removing one detaches its audit, which is kept. Changing the campaign's
dates changes its audits' dates.

The campaign's progress is worked out over all its audits together: the requirements assessed,
over the requirements in scope, summed across the audits.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import transaction
from django.db.models import Count, Q
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError

from core import compliance
from core.api import BaseModelViewSet, ScopedRelatedField
from core.models import Campaign, ComplianceAssessment, Perimeter, RequirementAssessment
from iam import rbac
from iam.models import Folder
from library.models import Framework
from secops.views import _DomainNamed

NOT_ASSESSED = RequirementAssessment.Result.NOT_ASSESSED
PERIMETER_OUTSIDE = "Every perimeter must be in the campaign's domain or one of its sub-domains."
FRAMEWORK_FIXED = "The framework of a campaign cannot be changed."


def campaign_annotations() -> dict[str, Any]:
    ra = "audits__requirement_assessments"
    in_a = Q(**{f"{ra}__requirement__assessable": True, f"{ra}__selected": True})
    return {
        "audits_count": Count("audits", distinct=True),
        "selected_count": Count(ra, filter=in_a),
        "assessed_count": Count(ra, filter=in_a & ~Q(**{f"{ra}__result": NOT_ASSESSED})),
        "compliant_count": Count(ra, filter=in_a & Q(**{f"{ra}__result": "compliant"})),
        "not_applicable_count": Count(ra, filter=in_a & Q(**{f"{ra}__result": "not_applicable"})),
    }


class CampaignSerializer(_DomainNamed):
    name_taken = "A campaign with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    framework = ScopedRelatedField(model=Framework)
    perimeters = ScopedRelatedField(model=Perimeter, many=True)
    selected_implementation_groups = serializers.ListField(
        child=serializers.CharField(), required=False, allow_null=True, write_only=True
    )
    audits_count = serializers.IntegerField(read_only=True, default=0)
    progress = serializers.SerializerMethodField()
    compliance_percentage = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = (
            "id",
            "name",
            "description",
            "folder",
            "framework",
            "perimeters",
            "status",
            "eta",
            "due_date",
            "selected_implementation_groups",
            "audits_count",
            "progress",
            "compliance_percentage",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def get_progress(self, obj: Any) -> int:
        return compliance.progress(getattr(obj, "selected_count", 0), getattr(obj, "assessed_count", 0))

    def get_compliance_percentage(self, obj: Any) -> int | None:
        return compliance.compliance_percentage(
            getattr(obj, "selected_count", 0),
            getattr(obj, "compliant_count", 0),
            getattr(obj, "not_applicable_count", 0),
        )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        instance: Campaign | None = self.instance  # type: ignore[assignment]
        if instance is not None:
            if "framework" in attrs and attrs["framework"].pk != instance.framework_id:
                raise ValidationError({"framework": [FRAMEWORK_FIXED]})
            attrs.pop("framework", None)
            if "folder" in attrs and attrs["folder"].pk != instance.folder_id:
                raise ValidationError({"folder": ["The domain of a campaign cannot be changed."]})
        folder: Folder = attrs.get("folder") or instance.folder  # type: ignore[union-attr]
        framework: Framework = attrs.get("framework") or instance.framework  # type: ignore[union-attr]
        if "perimeters" in attrs:
            if not attrs["perimeters"]:
                raise ValidationError({"perimeters": ["Choose at least one perimeter."]})
            allowed = {folder.pk, *folder.get_descendants().values_list("pk", flat=True)}
            if any(p.folder_id not in allowed for p in attrs["perimeters"]):
                raise ValidationError({"perimeters": [PERIMETER_OUTSIDE]})
            known = set(instance.perimeters.values_list("pk", flat=True)) if instance else set()
            name = attrs.get("name", getattr(instance, "name", ""))
            for p in attrs["perimeters"]:
                if p.pk in known:
                    continue
                if ComplianceAssessment.objects.filter(perimeter=p, name=name, version="1.0").exists():
                    raise ValidationError({"perimeters": [f"{p.name} already has an audit named {name}."]})
        groups = attrs.get("selected_implementation_groups")
        if groups is not None:
            unknown = sorted(set(groups) - set(compliance.framework_groups(framework)))
            if unknown:
                raise ValidationError(
                    {
                        "selected_implementation_groups": [
                            f"Unknown implementation group: {', '.join(unknown)}."
                        ]
                    }
                )
        return attrs


class CampaignViewSet(BaseModelViewSet):
    feature_flag = "compliance"
    model = Campaign
    serializer_class = CampaignSerializer
    filterset_fields: ClassVar = ["folder", "framework", "status", "perimeters"]
    search_fields: ClassVar = ["name", "description"]
    ordering_fields: ClassVar = ["name", "status", "due_date", "created_at"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "framework")
            .prefetch_related("perimeters")
            .annotate(**campaign_annotations())
        )

    def _check_audit_rights(self, perimeters: list[Perimeter]) -> None:
        user = self.request.user
        if not all(rbac.is_access_allowed(user, "add_complianceassessment", p.folder) for p in perimeters):
            raise PermissionDenied("You cannot create audits on every perimeter you chose.")

    def _add_audits(self, campaign: Campaign, perimeters: list[Perimeter], groups: Any) -> None:
        for perimeter in perimeters:
            data: dict[str, Any] = {
                "name": campaign.name,
                "description": campaign.description,
                "perimeter": perimeter,
                "framework": campaign.framework,
                "eta": campaign.eta,
                "due_date": campaign.due_date,
                "campaign": campaign,
            }
            if groups is not None:
                data["selected_implementation_groups"] = list(groups)
            compliance.create_audit(data)

    def save_new(self, serializer: Any) -> None:
        data = dict(serializer.validated_data)
        perimeters = data.pop("perimeters")
        groups = data.pop("selected_implementation_groups", None)
        self._check_audit_rights(perimeters)
        with transaction.atomic():
            campaign = Campaign.objects.create(**data)
            campaign.perimeters.set(perimeters)
            self._add_audits(campaign, perimeters, groups)
        serializer.instance = self.get_queryset().get(pk=campaign.pk)

    def perform_update(self, serializer: Any) -> None:
        campaign: Campaign = serializer.instance
        before = set(campaign.perimeters.values_list("pk", flat=True))
        data = serializer.validated_data
        groups = data.pop("selected_implementation_groups", None)
        added = [p for p in data.get("perimeters", []) if p.pk not in before]
        self._check_audit_rights(added)
        with transaction.atomic():
            super().perform_update(serializer)
            if "perimeters" in data:
                removed = before - {p.pk for p in data["perimeters"]}
                ComplianceAssessment.objects.filter(campaign=campaign, perimeter_id__in=removed).update(
                    campaign=None
                )
                self._add_audits(campaign, added, groups)
            dates = {k: data[k] for k in ("eta", "due_date") if k in data}
            if dates:
                ComplianceAssessment.objects.filter(campaign=campaign).update(**dates)
        serializer.instance = self.get_queryset().get(pk=campaign.pk)
