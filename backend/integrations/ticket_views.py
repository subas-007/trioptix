"""R3-4 tickets API: create a Jira or ServiceNow ticket from an object, list and refresh them."""

from __future__ import annotations

from typing import Any, ClassVar, cast

from django.db import models
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_serializer, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core import links
from core.api import BaseModelViewSet, ScopedRelatedField
from core.models import AppliedControl
from governance.models import Finding, Incident
from iam import rbac
from iam.models import User
from integrations import tickets
from integrations.models import Connection, Ticket

TARGETS: dict[str, tuple[type[models.Model], str]] = {
    Ticket.Target.APPLIED_CONTROL: (AppliedControl, "applied-controls"),
    Ticket.Target.FINDING: (Finding, "findings"),
    Ticket.Target.INCIDENT: (Incident, "incidents"),
}
NO_CONNECTION = "Choose an enabled Jira or ServiceNow connection."
NOT_ALLOWED = "You may not change this object, so you can't open a ticket for it."


def target_of(ticket: Ticket) -> models.Model | None:
    model, _ = TARGETS[ticket.target_type]
    return model.objects.filter(pk=ticket.target_id).first()  # type: ignore[attr-defined, no-any-return]


def refresh(ticket: Ticket, *, transport: Any = None) -> Ticket:
    """Read the ticket's status. A failure is kept on the ticket; the object is never touched by it."""
    conn = ticket.connection
    if conn is None or not conn.enabled or conn.kind not in Connection.TICKET_KINDS:
        ticket.last_error = "The connection is missing or disabled."
        ticket.save(update_fields=["last_error", "updated_at"])
        return ticket
    try:
        name, done = tickets.status(conn, ticket.key, ticket.remote_id, transport=transport)
    except tickets.TicketError as exc:
        ticket.last_error = str(exc)[:500]
        ticket.save(update_fields=["last_error", "updated_at"])
        return ticket
    ticket.status, ticket.is_done = name[:100], done
    ticket.last_synced_at = timezone.now()
    ticket.last_error = ""
    ticket.save(update_fields=["status", "is_done", "last_synced_at", "last_error", "updated_at"])
    if (
        done
        and (conn.ticket_config or {}).get("activate_control")
        and ticket.target_type == Ticket.Target.APPLIED_CONTROL
    ):
        control = AppliedControl.objects.filter(pk=ticket.target_id).first()
        if control is not None and control.status != AppliedControl.Status.ACTIVE:
            control.status = AppliedControl.Status.ACTIVE
            control.save(update_fields=["status", "updated_at"])
    return ticket


@extend_schema_serializer(component_name="Ticket")
class TicketSerializer(serializers.ModelSerializer):
    folder = ScopedRelatedField(read_only=True)
    connection = ScopedRelatedField(read_only=True)
    created_by = ScopedRelatedField(read_only=True)

    class Meta:
        model = Ticket
        fields = (
            "id",
            "folder",
            "connection",
            "target_type",
            "target_id",
            "key",
            "url",
            "summary",
            "status",
            "is_done",
            "last_synced_at",
            "last_error",
            "created_by",
            "created_at",
        )
        read_only_fields = fields


class TicketCreateSerializer(serializers.Serializer[Any]):
    connection = serializers.UUIDField()
    target_type = serializers.ChoiceField(choices=Ticket.Target.choices)
    target_id = serializers.UUIDField()
    summary = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=20000, required=False, allow_blank=True, default="")


class TicketViewSet(BaseModelViewSet):
    model = Ticket
    serializer_class = TicketSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]
    filterset_fields: ClassVar = ["target_type", "target_id", "connection", "is_done"]
    search_fields: ClassVar = ["key", "summary"]
    ordering: ClassVar = ["-created_at"]
    permission_overrides: ClassVar = {"refresh": "view_ticket"}

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder", "connection", "created_by")

    @extend_schema(
        request=TicketCreateSerializer,
        responses={201: TicketSerializer},
        summary="Create a ticket in Jira or ServiceNow for an applied control, a finding or an incident",
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = TicketCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        model, path = TARGETS[values["target_type"]]
        obj: Any = model.objects.filter(  # type: ignore[attr-defined]
            pk=values["target_id"], pk__in=rbac.viewable_ids(request.user, model)
        ).first()
        if obj is None:
            raise ValidationError({"target_id": ["Not found."]})
        if not (
            rbac.can_on_object(request.user, "change", obj)
            and rbac.is_access_allowed(request.user, "add_ticket", obj.folder)
        ):
            raise PermissionDenied(NOT_ALLOWED)
        conn = Connection.objects.filter(
            pk=values["connection"], enabled=True, kind__in=Connection.TICKET_KINDS
        ).first()
        if conn is None:
            raise ValidationError({"connection": [NO_CONNECTION]})
        ref = getattr(obj, "ref_id", "") or ""
        summary = values["summary"].strip() or f"{ref} {obj.name}".strip()
        link = links.link_url(f"/{path}/{obj.pk}")
        description = "\n\n".join(
            part
            for part in (
                (values["description"] or obj.description or "").strip(),
                f"Opened from Trioptix: {link}",
            )
            if part
        )
        try:
            remote = tickets.create(conn, summary, description)
        except tickets.TicketError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        ticket = Ticket.objects.create(
            folder=obj.folder,
            connection=conn,
            target_type=values["target_type"],
            target_id=obj.pk,
            key=remote.key[:100],
            remote_id=remote.remote_id[:100],
            url=remote.url[:2048],
            summary=summary[:255],
            created_by=cast(User, request.user),
        )
        refresh(ticket)
        return Response(
            TicketSerializer(self.get_queryset().get(pk=ticket.pk), context={"request": request}).data,
            status=201,
        )

    @extend_schema(request=None, responses={200: TicketSerializer}, summary="Read the ticket's status now")
    @action(detail=True, methods=["post"])
    def refresh(self, request: Request, pk: str | None = None) -> Response:
        ticket = refresh(self.get_object())
        return Response(self.get_serializer(self.get_queryset().get(pk=ticket.pk)).data)

    @extend_schema(
        responses={
            200: inline_serializer(
                "TicketConnection",
                {
                    "id": serializers.UUIDField(),
                    "name": serializers.CharField(),
                    "kind": serializers.CharField(),
                },
                many=True,
            )
        },
        summary="The enabled Jira and ServiceNow connections, to choose from when opening a ticket",
    )
    @action(detail=False, methods=["get"])
    def connections(self, request: Request) -> Response:
        if not rbac.holds_permission_anywhere(request.user, "add_ticket"):
            return Response([])
        rows = Connection.objects.filter(enabled=True, kind__in=Connection.TICKET_KINDS).order_by("name")
        return Response([{"id": str(c.pk), "name": c.name, "kind": c.kind} for c in rows])
