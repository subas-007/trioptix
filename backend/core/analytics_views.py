"""Analytics overview and the E2E clock (Spec §12, FR-RPT-01; ADR-0006)."""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import analytics, clock, demo, executive, xray
from core.api import NOT_ACCESSIBLE, request_payload
from iam import rbac
from iam.models import Folder


class AnalyticsOverviewView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        parameters=[OpenApiParameter("folder", OpenApiTypes.UUID, description="Only this folder and below")],
        responses={200: OpenApiTypes.OBJECT},
        summary="Every dashboard figure, computed over what the caller may view (Spec §12)",
    )
    def get(self, request: Request) -> Response:
        folder = None
        raw = request.query_params.get("folder")
        if raw:
            folder = _viewable_folder(request.user, raw)
            if folder is None:
                raise ValidationError({"folder": [NOT_ACCESSIBLE]})
        return Response(analytics.overview(request.user, folder))


class ExecutiveOverviewView(APIView):
    """Release 2, request 7: the executive charts (core.executive)."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="analytics_executive",
        parameters=[
            OpenApiParameter("folder", OpenApiTypes.UUID, description="Only this folder and below"),
            OpenApiParameter(
                "days",
                OpenApiTypes.INT,
                enum=list(executive.RANGES),
                description=f"Risk trend range in days (default {executive.DEFAULT_RANGE})",
            ),
        ],
        responses={200: OpenApiTypes.OBJECT},
        summary="Risk trend, vulnerability aging, patch compliance and vendor tiers",
    )
    def get(self, request: Request) -> Response:
        folder = None
        raw = request.query_params.get("folder")
        if raw:
            folder = _viewable_folder(request.user, raw)
            if folder is None:
                raise ValidationError({"folder": [NOT_ACCESSIBLE]})
        raw_days = request.query_params.get("days")
        days = executive.DEFAULT_RANGE
        if raw_days:
            if not raw_days.isdigit() or int(raw_days) not in executive.RANGES:
                raise ValidationError({"days": [f"One of {', '.join(map(str, executive.RANGES))}."]})
            days = int(raw_days)
        return Response(executive.executive(request.user, folder, days))


XRayItems = inline_serializer(
    "XRayItem",
    {
        "model": serializers.CharField(help_text="The object's list, e.g. applied-controls"),
        "id": serializers.UUIDField(),
        "ref_id": serializers.CharField(),
        "name": serializers.CharField(),
        "context": serializers.CharField(help_text="The audit or risk assessment it belongs to, if any"),
    },
    many=True,
    help_text=f"The first {xray.ITEMS}",
)
XRayCheck = inline_serializer(
    "XRayCheck",
    {
        "key": serializers.ChoiceField(choices=[c[0] for c in xray.CHECKS]),
        "count": serializers.IntegerField(),
        "items": XRayItems,
    },
    many=True,
)


class XRayView(APIView):
    """R2-7: quality checks over what the caller may view (core.xray)."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(
        parameters=[OpenApiParameter("folder", OpenApiTypes.UUID, description="Only this folder and below")],
        responses={200: XRayCheck},
        summary="X-ray: requirements without evidence, controls without owner or ETA, untreated scenarios",
    )
    def get(self, request: Request) -> Response:
        folders = None
        raw = request.query_params.get("folder")
        if raw:
            folder = _viewable_folder(request.user, raw)
            if folder is None:
                raise ValidationError({"folder": [NOT_ACCESSIBLE]})
            folders = analytics.subtree_ids(folder)
        return Response(xray.run(request.user, folders))


def _viewable_folder(user: Any, raw: str) -> Folder | None:
    try:
        pk = uuid.UUID(raw)
    except ValueError:
        return None
    return Folder.objects.filter(pk__in=rbac.viewable_ids(user, Folder), pk=pk).first()


ClockPayload = inline_serializer(
    "ClockPayload", {"offset_days": serializers.IntegerField(min_value=-3650, max_value=3650)}
)
ClockState = inline_serializer(
    "ClockState", {"offset_days": serializers.IntegerField(), "today": serializers.DateField()}
)


class ClockView(APIView):
    """ADR-0006: only when E2E_CLOCK_ENABLED, only for administrators; 404 otherwise."""

    permission_classes = (IsAuthenticated,)

    def _check(self, request: Request) -> None:
        if not getattr(settings, "E2E_CLOCK_ENABLED", False):
            raise NotFound()
        if not rbac.is_admin(request.user):
            raise PermissionDenied()

    def _state(self) -> dict[str, Any]:
        return {"offset_days": clock.offset_days(), "today": clock.today()}

    @extend_schema(responses={200: ClockState}, summary="The test clock (E2E only)")
    def get(self, request: Request) -> Response:
        self._check(request)
        return Response(self._state())

    @extend_schema(
        request=ClockPayload, responses={200: ClockState}, summary="Shift the test clock (E2E only)"
    )
    def post(self, request: Request) -> Response:
        self._check(request)
        body = serializers.IntegerField(min_value=-3650, max_value=3650)
        raw = request_payload(request).get("offset_days")
        try:
            days = body.run_validation(raw)
        except serializers.ValidationError as exc:
            raise ValidationError({"offset_days": exc.detail}) from exc
        clock.set_offset_days(days)
        return Response(self._state())


DemoState = inline_serializer(
    "DemoState", {"enabled": serializers.BooleanField(), "loaded": serializers.BooleanField()}
)


class DemoDataView(APIView):
    """FR-PLT-10: administrators load (or reload) the synthetic demo data, when DEMO_DATA_ENABLED."""

    permission_classes = (IsAuthenticated,)

    def _check(self, request: Request) -> None:
        if not rbac.is_admin(request.user):
            raise PermissionDenied()

    @extend_schema(responses={200: DemoState}, summary="Whether demo data can be loaded and is loaded")
    def get(self, request: Request) -> Response:
        self._check(request)
        return Response({"enabled": bool(settings.DEMO_DATA_ENABLED), "loaded": demo.present()})

    @extend_schema(
        request=None,
        responses={201: OpenApiTypes.OBJECT},
        summary="Load the demo data, replacing earlier demo data (other data is untouched)",
    )
    def post(self, request: Request) -> Response:
        self._check(request)
        if not settings.DEMO_DATA_ENABLED:
            raise PermissionDenied(DEMO_DISABLED)
        try:
            counts = demo.seed(reset_first=True, keep=request.user)
        except demo.DemoError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(counts, status=status.HTTP_201_CREATED)


DEMO_DISABLED = "Demo data is disabled on this server (DEMO_DATA_ENABLED)."
