"""Assets API — Spec §6.7, FR-AST-01…05, LG-18, LG-19."""

from __future__ import annotations

from typing import Any, ClassVar

import django_filters
from drf_spectacular.utils import extend_schema, extend_schema_field, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import assets
from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from core.control_views import validate_link
from core.models import Asset, FilteringLabel
from core.services import create_with_ref
from global_settings.models import GlobalSettings
from iam.models import Folder, User


class AssetSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    parent_assets = ScopedRelatedField(model=Asset, many=True, required=False)
    child_assets = ScopedRelatedField(many=True, read_only=True)
    owner = ScopedRelatedField(model=User, many=True, required=False)
    filtering_labels = ScopedRelatedField(model=FilteringLabel, many=True, required=False)
    effective_security_objectives = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "type",
            "parent_assets",
            "child_assets",
            "business_value",
            "reference_link",
            "security_objectives",
            "effective_security_objectives",
            "disaster_recovery_objectives",
            "criticality",
            "owner",
            "filtering_labels",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    def _effective(self) -> assets.Effective:
        # One graph read per response, however many assets it holds.
        root: Any = self.root
        effective: assets.Effective | None = getattr(root, "_asset_effective", None)
        if effective is None:
            effective = assets.Effective()
            root._asset_effective = effective
        return effective

    @extend_schema_field(serializers.DictField(child=serializers.IntegerField()))
    def get_effective_security_objectives(self, obj: Asset) -> dict[str, int]:
        """Enabled objectives, own (primary) or inherited (supporting), on the stored 0-4 scale."""
        return self._effective().of(obj)

    def validate_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError("An asset must belong to a domain.")
        return folder

    def validate_reference_link(self, value: str) -> str:
        return validate_link(value)

    def validate_security_objectives(self, value: Any) -> dict[str, Any]:
        cleaned = assets.clean_security_objectives(value)
        if cleaned is None:
            raise ValidationError(assets.OBJECTIVES_SHAPE)
        return cleaned

    def validate_disaster_recovery_objectives(self, value: Any) -> dict[str, Any]:
        cleaned, error = assets.clean_dr_objectives(value)
        if error:
            raise ValidationError(error)
        return cleaned or {}

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: Asset | None = self.instance
        asset_type = attrs.get("type", getattr(instance, "type", Asset.Type.PRIMARY))

        if "parent_assets" in attrs:
            parents = list(attrs["parent_assets"])
        else:
            parents = list(instance.parent_assets.all()) if instance is not None else []
        errors = assets.parent_errors(getattr(instance, "pk", None), asset_type, parents)
        if errors:
            raise ValidationError({"parent_assets": errors})

        if asset_type == Asset.Type.SUPPORTING:
            if attrs.get("security_objectives"):
                raise ValidationError({"security_objectives": [assets.SUPPORTING_NO_OBJECTIVES]})
            # A primary turned supporting drops what it can no longer hold (it now inherits).
            if instance is not None and instance.security_objectives:
                attrs["security_objectives"] = {}

        name = attrs.get("name", getattr(instance, "name", ""))
        folder = attrs.get("folder") or getattr(instance, "folder", None)
        if folder is not None and assets.name_taken(folder.pk, name, getattr(instance, "pk", None)):
            raise ValidationError({"name": [assets.NAME_TAKEN]})
        return attrs


class AssetFilter(django_filters.FilterSet):
    class Meta:
        model = Asset
        fields: ClassVar = ["folder", "type", "criticality", "parent_assets", "owner", "filtering_labels"]


class AssetViewSet(BaseModelViewSet):
    feature_flag = "assets"
    model = Asset
    serializer_class = AssetSerializer
    filterset_class = AssetFilter
    search_fields: ClassVar = ["name", "ref_id", "description", "business_value"]
    ordering_fields: ClassVar = ["ref_id", "name", "type", "criticality", "created_at", "updated_at"]
    ordering: ClassVar = ["ref_id"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder")
            .prefetch_related("parent_assets", "child_assets", "owner", "filtering_labels")
        )

    def save_new(self, serializer: Any) -> None:
        asset = create_with_ref(Asset, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=asset.pk)


class ObjectiveScaleView(APIView):
    """FR-AST-05: the five stored objective values (0-4) labelled in the configured display scale."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(
        responses={
            200: inline_serializer(
                "ObjectiveValue",
                {"value": serializers.IntegerField(), "label": serializers.CharField()},
                many=True,
            )
        },
        summary="Security objective values in the display scale",
    )
    def get(self, request: Request) -> Response:
        scale = GlobalSettings.load().merged().get("security_objective_scale", "1-4")
        labels = assets.DISPLAY_SCALES.get(scale, assets.DISPLAY_SCALES["0-4"])
        return Response([{"value": n, "label": str(label)} for n, label in enumerate(labels)])
