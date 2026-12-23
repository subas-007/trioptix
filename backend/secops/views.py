"""Patches and threat-intelligence API (release 2, request 4). Same rules as vulnerabilities."""

from __future__ import annotations

from typing import Any, ClassVar

import django_filters
from django.db import models
from django.db.models.functions import Lower
from rest_framework.exceptions import ValidationError

from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from core.models import Asset, FilteringLabel, Vulnerability
from core.services import create_with_ref
from iam.models import Folder
from library.models import Threat
from secops.models import Patch, ThreatIndicator

DOMAIN_ONLY = "It must belong to a domain."


class _DomainNamed(BaseModelSerializer):
    """A domain object whose name is unique in its domain, case ignored."""

    name_taken: ClassVar[str] = "An object with this name already exists in this domain."

    def validate_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError(DOMAIN_ONLY)
        return folder

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance = self.instance
        model: type[models.Model] = self.Meta.model
        name = attrs.get("name", getattr(instance, "name", ""))
        folder = attrs.get("folder") or getattr(instance, "folder", None)
        if folder is not None:
            clash = model.objects.annotate(lname=Lower("name")).filter(folder=folder, lname=name.lower())  # type: ignore[attr-defined]
            if instance is not None:
                clash = clash.exclude(pk=instance.pk)
            if clash.exists():
                raise ValidationError({"name": [self.name_taken]})
        return attrs


class PatchSerializer(_DomainNamed):
    name_taken = "A patch with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    vulnerabilities = ScopedRelatedField(model=Vulnerability, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)

    class Meta:
        model = Patch
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "vendor",
            "product",
            "patch_id",
            "severity",
            "status",
            "release_date",
            "due_date",
            "deployed_date",
            "assets",
            "vulnerabilities",
            "filtering_labels",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        status = attrs.get("status", getattr(self.instance, "status", Patch.Status.PENDING))
        deployed = attrs.get("deployed_date", getattr(self.instance, "deployed_date", None))
        if status == Patch.Status.DEPLOYED and deployed is None:
            raise ValidationError({"deployed_date": ["Give the date the patch was deployed."]})
        return attrs


class PatchFilter(django_filters.FilterSet):
    class Meta:
        model = Patch
        fields: ClassVar = ["folder", "status", "severity", "assets", "vulnerabilities", "filtering_labels"]


class PatchViewSet(BaseModelViewSet):
    feature_flag = "patches"
    model = Patch
    serializer_class = PatchSerializer
    filterset_class = PatchFilter
    search_fields: ClassVar = ["name", "ref_id", "description", "vendor", "product", "patch_id"]
    ordering_fields: ClassVar = [
        "ref_id",
        "name",
        "status",
        "severity",
        "due_date",
        "release_date",
        "created_at",
    ]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder")
            .prefetch_related("assets", "vulnerabilities", "filtering_labels")
        )

    def save_new(self, serializer: Any) -> None:
        patch = create_with_ref(Patch, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=patch.pk)


class ThreatIndicatorSerializer(_DomainNamed):
    name_taken = "An indicator with this name already exists in this domain."
    folder = ScopedRelatedField(model=Folder)
    threats = ScopedRelatedField(model=Threat, many=True, required=False)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    vulnerabilities = ScopedRelatedField(model=Vulnerability, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)

    class Meta:
        model = ThreatIndicator
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "indicator_type",
            "value",
            "confidence",
            "severity",
            "status",
            "source",
            "first_seen",
            "last_seen",
            "threats",
            "assets",
            "vulnerabilities",
            "filtering_labels",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        first = attrs.get("first_seen", getattr(self.instance, "first_seen", None))
        last = attrs.get("last_seen", getattr(self.instance, "last_seen", None))
        if first and last and last < first:
            raise ValidationError({"last_seen": ["Last seen is before first seen."]})
        return attrs


class ThreatIndicatorFilter(django_filters.FilterSet):
    class Meta:
        model = ThreatIndicator
        fields: ClassVar = [
            "folder",
            "indicator_type",
            "confidence",
            "severity",
            "status",
            "threats",
            "assets",
        ]


class ThreatIndicatorViewSet(BaseModelViewSet):
    feature_flag = "threat_intel"
    model = ThreatIndicator
    serializer_class = ThreatIndicatorSerializer
    filterset_class = ThreatIndicatorFilter
    search_fields: ClassVar = ["name", "ref_id", "description", "value", "source"]
    ordering_fields: ClassVar = [
        "ref_id",
        "name",
        "status",
        "severity",
        "confidence",
        "last_seen",
        "created_at",
    ]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder")
            .prefetch_related("threats", "assets", "vulnerabilities", "filtering_labels")
        )

    def save_new(self, serializer: Any) -> None:
        indicator = create_with_ref(ThreatIndicator, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=indicator.pk)
