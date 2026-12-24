"""R3-3 EBIOS RM API: studies, the parts of their workshops, and workshop 5's risk assessment."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db.models import Count
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_field,
    extend_schema_serializer,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core import risk
from core.api import BaseModelSerializer, BaseModelViewSet, ScopedRelatedField
from core.models import AppliedControl, Asset, ComplianceAssessment, Perimeter, RiskScenario
from core.services import create_with_ref
from ebios import treatment
from ebios.models import (
    NOT_RATED,
    EbiosStudy,
    FearedEvent,
    OperationalScenario,
    RoTo,
    Stakeholder,
    StrategicScenario,
)
from iam import rbac
from iam.models import Folder, User
from library.models import RiskMatrix, Threat
from vendors.models import Vendor

OTHER_STUDY = "Choose items of this study."
STUDY_IMMUTABLE = "A part cannot be moved to another study."
MATRIX_IMMUTABLE = "The risk matrix of a study cannot be changed."
PERIMETER_IMMUTABLE = "The perimeter of a study cannot be changed."
NAME_TAKEN = "A study with this name and version already exists on this perimeter."
FEARED_NAME_TAKEN = "A feared event with this name already exists in this study."
QUALIFICATIONS = {str(v) for v in RiskScenario.Qualification.values}
CREATE_DENIED = "You do not have permission to create the risk assessment and its scenarios here."


def _scale(definition: dict[str, Any], axis: str) -> list[dict[str, Any]]:
    return [
        {"id": i, "name": str(item.get("name", i)), "hexcolor": item.get("hexcolor")}
        for i, item in enumerate(definition.get(axis) or [])
    ]


def _check_index(value: int, size: int, axis: str) -> None:
    if not (value == NOT_RATED or 0 <= value < size):
        raise ValidationError(risk.out_of_range(axis, size))


# --- studies ------------------------------------------------------------------------------------


@extend_schema_serializer(component_name="EbiosStudy")
class EbiosStudySerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    perimeter = ScopedRelatedField(model=Perimeter)
    risk_matrix = ScopedRelatedField(model=RiskMatrix)
    authors = ScopedRelatedField(model=User, many=True, required=False)
    reviewers = ScopedRelatedField(model=User, many=True, required=False)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    compliance_assessments = ScopedRelatedField(model=ComplianceAssessment, many=True, required=False)
    risk_assessment = ScopedRelatedField(read_only=True)
    counts = serializers.SerializerMethodField()
    scales = serializers.SerializerMethodField()

    class Meta:
        model = EbiosStudy
        fields = (
            "id",
            "ref_id",
            "name",
            "description",
            "folder",
            "perimeter",
            "risk_matrix",
            "version",
            "status",
            "due_date",
            "authors",
            "reviewers",
            "observation",
            "assets",
            "compliance_assessments",
            "baseline_notes",
            "risk_assessment",
            "counts",
            "scales",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")

    @extend_schema_field(serializers.DictField(child=serializers.IntegerField()))
    def get_counts(self, obj: EbiosStudy) -> dict[str, int]:
        return {
            name: int(getattr(obj, f"n_{name}", 0) or 0)
            for name in (
                "feared_events",
                "ro_to",
                "stakeholders",
                "strategic_scenarios",
                "operational_scenarios",
            )
        }

    @extend_schema_field(
        inline_serializer(
            "EbiosScales",
            {
                "impact": serializers.ListField(child=serializers.DictField()),
                "probability": serializers.ListField(child=serializers.DictField()),
            },
        )
    )
    def get_scales(self, obj: EbiosStudy) -> dict[str, list[dict[str, Any]]]:
        definition = obj.risk_matrix.json_definition
        return {"impact": _scale(definition, "impact"), "probability": _scale(definition, "probability")}

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance: EbiosStudy | None = self.instance
        if instance is not None:
            if "risk_matrix" in attrs and attrs["risk_matrix"].pk != instance.risk_matrix_id:
                raise ValidationError({"risk_matrix": [MATRIX_IMMUTABLE]})
            if "perimeter" in attrs and attrs["perimeter"].pk != instance.perimeter_id:
                raise ValidationError({"perimeter": [PERIMETER_IMMUTABLE]})
            attrs.pop("risk_matrix", None)
            attrs.pop("perimeter", None)
        else:
            if not attrs["risk_matrix"].is_enabled:
                raise ValidationError({"risk_matrix": [risk.MATRIX_DISABLED]})
            attrs["folder"] = attrs["perimeter"].folder
        perimeter: Perimeter = attrs.get("perimeter") or instance.perimeter  # type: ignore[union-attr]
        name = attrs.get("name", getattr(instance, "name", ""))
        version = attrs.get("version", getattr(instance, "version", "1.0"))
        clash = EbiosStudy.objects.filter(perimeter=perimeter, name__iexact=name, version=version)
        if instance is not None:
            clash = clash.exclude(pk=instance.pk)
        if clash.exists():
            raise ValidationError({"name": [NAME_TAKEN]})
        return attrs


class TreatmentResultSerializer(serializers.Serializer[Any]):
    risk_assessment = serializers.DictField(help_text="{id, str}")
    created = serializers.IntegerField(help_text="Risk scenarios made now.")
    updated = serializers.IntegerField(help_text="Risk scenarios made before, now updated.")


class EbiosStudyViewSet(BaseModelViewSet):
    feature_flag = "risk"
    model = EbiosStudy
    serializer_class = EbiosStudySerializer
    filterset_fields: ClassVar = ["folder", "perimeter", "status"]
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["name", "ref_id", "status", "due_date", "created_at"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {"risk_assessment": "change_ebiosstudy"}

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "perimeter", "risk_matrix", "risk_assessment")
            .prefetch_related("authors", "reviewers", "assets", "compliance_assessments")
            .annotate(
                n_feared_events=Count("feared_events", distinct=True),
                n_ro_to=Count("ro_to", distinct=True),
                n_stakeholders=Count("stakeholders", distinct=True),
                n_strategic_scenarios=Count("strategic_scenarios", distinct=True),
                n_operational_scenarios=Count("operational_scenarios", distinct=True),
            )
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["perimeter"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        study = create_with_ref(EbiosStudy, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=study.pk)

    def object_permissions(self, obj: Any) -> dict[str, bool]:
        rights = super().object_permissions(obj)
        user = self.request.user
        rights["risk_assessment"] = rights["change"] and all(
            rbac.is_access_allowed(user, perm, obj.folder)
            for perm in ("add_riskassessment", "add_riskscenario", "change_riskscenario")
        )
        return rights

    @extend_schema(
        request=None,
        responses={200: TreatmentResultSerializer},
        summary="Workshop 5: create or update the risk assessment, one scenario per operational scenario",
    )
    @action(detail=True, methods=["post"], url_path="risk-assessment")
    def risk_assessment(self, request: Request, pk: str | None = None) -> Response:
        study = self.get_object()
        if not self.object_permissions(study)["risk_assessment"]:
            raise PermissionDenied(CREATE_DENIED)
        try:
            result = treatment.apply(study)
        except treatment.TreatmentError as exc:
            raise ValidationError({"non_field_errors": [str(exc)]}) from exc
        return Response(
            {
                "risk_assessment": {"id": str(result.risk_assessment.pk), "str": str(result.risk_assessment)},
                "created": result.created,
                "updated": result.updated,
            }
        )


# --- the parts of a study -------------------------------------------------------------------------


class _PartSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    study = ScopedRelatedField(model=EbiosStudy)
    #: Fields whose objects must belong to the same study.
    same_study: ClassVar[tuple[str, ...]] = ()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance = self.instance
        if instance is not None:
            if "study" in attrs and attrs["study"].pk != instance.study_id:
                raise ValidationError({"study": [STUDY_IMMUTABLE]})
            attrs.pop("study", None)
        study: EbiosStudy = attrs.get("study") or instance.study  # type: ignore[union-attr]
        if instance is None:
            attrs["folder"] = study.folder
        for field in self.same_study:
            value = attrs.get(field)
            items = value if isinstance(value, list) else [value] if value is not None else []
            if any(getattr(item, "study_id", None) != study.pk for item in items):
                raise ValidationError({field: [OTHER_STUDY]})
        self.check_part(attrs, study)
        return attrs

    def check_part(self, attrs: dict[str, Any], study: EbiosStudy) -> None:
        """Model-specific checks, with the study known."""


_PART_FIELDS = ("id", "ref_id", "name", "description", "folder", "study", "is_selected", "justification")
_STAMPS = ("created_at", "updated_at")


@extend_schema_serializer(component_name="FearedEvent")
class FearedEventSerializer(_PartSerializer):
    assets = ScopedRelatedField(model=Asset, many=True, required=False)

    class Meta:
        model = FearedEvent
        fields = (*_PART_FIELDS, "assets", "qualifications", "gravity", *_STAMPS)
        read_only_fields = _STAMPS

    def check_part(self, attrs: dict[str, Any], study: EbiosStudy) -> None:
        if "gravity" in attrs:
            size = len(study.risk_matrix.json_definition.get("impact") or [])
            try:
                _check_index(attrs["gravity"], size, "severity")
            except ValidationError as exc:
                raise ValidationError({"gravity": exc.detail}) from exc
        quals = attrs.get("qualifications")
        if quals is not None and (not isinstance(quals, list) or any(q not in QUALIFICATIONS for q in quals)):
            raise ValidationError({"qualifications": [f"Choose among: {', '.join(sorted(QUALIFICATIONS))}."]})
        if any(a.type != Asset.Type.PRIMARY for a in attrs.get("assets", [])):
            raise ValidationError(
                {"assets": ["Feared events concern business values: choose primary assets."]}
            )
        name = attrs.get("name", getattr(self.instance, "name", ""))
        clash = FearedEvent.objects.filter(study=study, name__iexact=name)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError({"name": [FEARED_NAME_TAKEN]})


@extend_schema_serializer(component_name="RoTo")
class RoToSerializer(_PartSerializer):
    same_study = ("feared_events",)
    feared_events = ScopedRelatedField(model=FearedEvent, many=True, required=False)
    pertinence = serializers.IntegerField(
        read_only=True, help_text="Rounded-up average of the three ratings, 1-4"
    )

    class Meta:
        model = RoTo
        fields = (
            *_PART_FIELDS,
            "risk_origin",
            "motivation",
            "resources",
            "activity",
            "pertinence",
            "feared_events",
            *_STAMPS,
        )
        read_only_fields = _STAMPS


@extend_schema_serializer(component_name="Stakeholder")
class StakeholderSerializer(_PartSerializer):
    vendor = ScopedRelatedField(model=Vendor, required=False, allow_null=True)
    applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    threat_level = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
        help_text="(dependency × penetration) / (maturity × trust)",
    )

    class Meta:
        model = Stakeholder
        fields = (
            *_PART_FIELDS,
            "category",
            "vendor",
            "dependency",
            "penetration",
            "maturity",
            "trust",
            "threat_level",
            "applied_controls",
            *_STAMPS,
        )
        read_only_fields = _STAMPS


@extend_schema_serializer(component_name="StrategicScenario")
class StrategicScenarioSerializer(_PartSerializer):
    same_study = ("ro_to", "feared_events", "stakeholders")
    ro_to = ScopedRelatedField(model=RoTo)
    feared_events = ScopedRelatedField(model=FearedEvent, many=True, required=False)
    stakeholders = ScopedRelatedField(model=Stakeholder, many=True, required=False)
    gravity = serializers.IntegerField(
        read_only=True, help_text="Its worst selected feared event's severity, or -1"
    )

    class Meta:
        model = StrategicScenario
        fields = (*_PART_FIELDS, "ro_to", "feared_events", "stakeholders", "gravity", *_STAMPS)
        read_only_fields = _STAMPS


@extend_schema_serializer(component_name="OperationalScenario")
class OperationalScenarioSerializer(_PartSerializer):
    same_study = ("strategic_scenario",)
    strategic_scenario = ScopedRelatedField(model=StrategicScenario)
    threats = ScopedRelatedField(model=Threat, many=True, required=False)
    assets = ScopedRelatedField(model=Asset, many=True, required=False)
    applied_controls = ScopedRelatedField(model=AppliedControl, many=True, required=False)
    risk_scenario = ScopedRelatedField(read_only=True)
    gravity = serializers.SerializerMethodField()
    risk_level = serializers.SerializerMethodField()

    class Meta:
        model = OperationalScenario
        fields = (
            *_PART_FIELDS,
            "strategic_scenario",
            "threats",
            "assets",
            "applied_controls",
            "likelihood",
            "gravity",
            "risk_level",
            "risk_scenario",
            *_STAMPS,
        )
        read_only_fields = _STAMPS

    @extend_schema_field(serializers.IntegerField(help_text="Its strategic scenario's severity, or -1"))
    def get_gravity(self, obj: OperationalScenario) -> int:
        return obj.strategic_scenario.gravity

    @extend_schema_field(
        serializers.DictField(
            allow_null=True, help_text="{id, name, hexcolor, levels_count} on the study matrix"
        )
    )
    def get_risk_level(self, obj: OperationalScenario) -> dict[str, Any] | None:
        definition = obj.study.risk_matrix.json_definition
        value = risk.level(definition, obj.likelihood, obj.strategic_scenario.gravity)
        levels = definition.get("risk") or []
        if value < 0 or value >= len(levels):
            return None
        item = levels[value]
        return {
            "id": value,
            "name": str(item.get("name", value)),
            "hexcolor": item.get("hexcolor"),
            "levels_count": len(levels),
        }

    def check_part(self, attrs: dict[str, Any], study: EbiosStudy) -> None:
        if "likelihood" in attrs:
            size = len(study.risk_matrix.json_definition.get("probability") or [])
            try:
                _check_index(attrs["likelihood"], size, "likelihood")
            except ValidationError as exc:
                raise ValidationError({"likelihood": exc.detail}) from exc
        if any(a.type != Asset.Type.SUPPORTING for a in attrs.get("assets", [])):
            raise ValidationError({"assets": ["Operational scenarios go through supporting assets."]})


class _PartViewSet(BaseModelViewSet):
    feature_flag = "risk"
    search_fields: ClassVar = ["name", "ref_id", "description"]
    ordering_fields: ClassVar = ["ref_id", "name", "created_at"]
    ordering: ClassVar = ["ref_id", "created_at"]
    related: ClassVar[tuple[str, ...]] = ()
    many: ClassVar[tuple[str, ...]] = ()

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("folder", "study", "study__risk_matrix", *self.related)
            .prefetch_related(*self.many)
        )

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        folder: Folder = validated_data["study"].folder
        return folder

    def save_new(self, serializer: Any) -> None:
        obj = create_with_ref(self.model, dict(serializer.validated_data))
        serializer.instance = self.get_queryset().get(pk=obj.pk)


class FearedEventViewSet(_PartViewSet):
    model = FearedEvent
    serializer_class = FearedEventSerializer
    filterset_fields: ClassVar = ["study", "is_selected", "gravity"]
    ordering_fields: ClassVar = ["ref_id", "name", "gravity", "created_at"]
    many = ("assets",)


class RoToViewSet(_PartViewSet):
    model = RoTo
    serializer_class = RoToSerializer
    filterset_fields: ClassVar = ["study", "is_selected", "risk_origin"]
    many = ("feared_events",)


class StakeholderViewSet(_PartViewSet):
    model = Stakeholder
    serializer_class = StakeholderSerializer
    filterset_fields: ClassVar = ["study", "is_selected", "category", "vendor"]
    related = ("vendor",)
    many = ("applied_controls",)


class StrategicScenarioViewSet(_PartViewSet):
    model = StrategicScenario
    serializer_class = StrategicScenarioSerializer
    filterset_fields: ClassVar = ["study", "is_selected", "ro_to"]
    related = ("ro_to",)
    many = ("feared_events", "stakeholders")


class OperationalScenarioViewSet(_PartViewSet):
    model = OperationalScenario
    serializer_class = OperationalScenarioSerializer
    filterset_fields: ClassVar = ["study", "is_selected", "strategic_scenario"]
    ordering_fields: ClassVar = ["ref_id", "name", "likelihood", "created_at"]
    related = ("strategic_scenario", "risk_scenario")
    many = ("threats", "assets", "applied_controls", "strategic_scenario__feared_events")
