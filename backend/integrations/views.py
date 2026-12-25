"""API Integration hub (release 2, request 4): connections, a dry-run troubleshooter, manual import.

Administrators only (connections live in the root folder). Secrets are write-only: reads show
which are set, masked. Imports go through the target module's own viewset, so every rule of that
module (RBAC, feature flag, ref ids, the form schema) applies to imported records too.
"""

from __future__ import annotations

import copy
import re
from typing import Any, ClassVar
from urllib.parse import urlsplit

from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import BaseModelViewSet, Conflict, FeatureFlagRequired, ScopedRelatedField
from customization.engine import builtin_fields, schema_fields
from iam import rbac
from iam.models import Folder
from integrations import client, mapping, tickets
from integrations.crypto import mask, seal
from integrations.models import Connection

# The five hub categories of the request, then the modules any extra connection may feed.
CATEGORIES: list[dict[str, str]] = [
    {"key": "patch_management", "module": "patches"},
    {"key": "vulnerability_management", "module": "vulnerabilities"},
    {"key": "asset_management", "module": "assets"},
    {"key": "risk_management", "module": "risk-scenarios"},
    {"key": "threat_intelligence", "module": "threat-intel"},
]
VIEWSETS: dict[str, str] = {
    "patches": "secops.views.PatchViewSet",
    "vulnerabilities": "core.vulnerability_views.VulnerabilityViewSet",
    "assets": "core.asset_views.AssetViewSet",
    "risk-scenarios": "core.risk_views.RiskScenarioViewSet",
    "threat-intel": "secops.views.ThreatIndicatorViewSet",
    "applied-controls": "core.control_views.AppliedControlViewSet",
    "perimeters": "core.views.PerimeterViewSet",
    "vendors": "vendors.views.VendorViewSet",
}
SECRET_KEYS = ("token", "api_key", "password", "client_secret")
AUTH_CONFIG_KEYS = ("header_name", "username", "token_url", "client_id", "scope")
PREVIEW_ROWS = 5
BODY_SHOWN_KB = 512
ERRORS_KEPT = 50


# --- targets --------------------------------------------------------------------------------


def _kind(field: serializers.Field) -> str:
    if isinstance(field, serializers.ManyRelatedField):
        return "many"
    if isinstance(field, serializers.RelatedField):
        return "related"
    if isinstance(field, serializers.ChoiceField):
        return "choice"
    if isinstance(field, serializers.DateTimeField):
        return "datetime"
    if isinstance(field, serializers.DateField):
        return "date"
    if isinstance(field, serializers.BooleanField):
        return "boolean"
    if isinstance(field, serializers.IntegerField | serializers.DecimalField | serializers.FloatField):
        return "number"
    if isinstance(field, serializers.JSONField | serializers.DictField | serializers.ListField):
        return "json"
    return "text"


def target_fields(module: str, request: Any) -> list[dict[str, Any]]:
    """What a mapping rule may write: the module's writable fields, then its live custom fields."""
    out: list[dict[str, Any]] = []
    for name, field in builtin_fields(module).items():
        item: dict[str, Any] = {
            "id": name,
            "label": str(field.label or name.replace("_", " ").capitalize()),
            "kind": _kind(field),
            "required": bool(field.required),
            "custom": False,
        }
        if isinstance(field, serializers.ChoiceField):
            item["options"] = [{"value": k, "label": str(v)} for k, v in field.choices.items()]
        out.append(item)
    for f in schema_fields(module, request):
        if f.get("builtin") or f.get("archived"):
            continue
        item = {
            "id": f"custom_fields.{f['fieldId']}",
            "label": f["label"],
            "kind": f["type"],
            "required": bool(f.get("required")),
            "custom": True,
        }
        if f.get("options"):
            item["options"] = f["options"]
        out.append(item)
    return out


class TargetsView(APIView):
    """GET /api/integrations/targets/: the hub's categories and every module's mappable fields."""

    @extend_schema(responses={200: OpenApiTypes.OBJECT}, operation_id="integration_targets")
    def get(self, request: Request) -> Response:
        if not rbac.holds_permission_anywhere(request.user, "view_connection"):
            raise PermissionDenied()
        return Response(
            {
                "categories": CATEGORIES,
                "modules": [{"module": m, "fields": target_fields(m, request)} for m in VIEWSETS],
                "transforms": list(mapping.TRANSFORMS),
                "auth_types": [{"value": v, "label": str(label)} for v, label in Connection.Auth.choices],
                "max_records": mapping.MAX_RECORDS,
            }
        )


# --- the connection --------------------------------------------------------------------------


JIRA_PROJECT = re.compile(r"^[A-Z][A-Z0-9_]{0,49}$")
SN_TABLE = re.compile(r"^[a-z][a-z0-9_]{0,79}$")


def tickets_config(kind: str, value: Any) -> dict[str, Any]:
    """R3-4: check and clean a ticket connection's settings."""
    if not isinstance(value, dict):
        raise ValidationError({"ticket_config": ["Expected an object."]})
    out: dict[str, Any] = {"activate_control": bool(value.get("activate_control", False))}
    if kind == Connection.Kind.JIRA:
        key = str(value.get("project_key", "")).strip()
        if not JIRA_PROJECT.match(key):
            raise ValidationError(
                {"ticket_config": ["Give the Jira project key, in capitals (for example SEC)."]}
            )
        out["project_key"] = key
        out["issue_type"] = str(value.get("issue_type") or "Task").strip()[:100]
    else:
        table = str(value.get("table") or "incident").strip()
        if not SN_TABLE.match(table):
            raise ValidationError(
                {"ticket_config": ["Give the ServiceNow table name (for example incident)."]}
            )
        out["table"] = table
        done = value.get("done_statuses") or []
        if not isinstance(done, list) or any(not isinstance(d, str) or len(d) > 100 for d in done):
            raise ValidationError({"ticket_config": ["Done states are a list of state names."]})
        out["done_statuses"] = [d.strip() for d in done if d.strip()][:20]
    return out


class HeaderSerializer(serializers.Serializer):
    name = serializers.RegexField(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]{1,100}$")
    value = serializers.CharField(max_length=4000, allow_blank=True, required=False, default="")
    secret = serializers.BooleanField(required=False, default=False)


class RuleSerializer(serializers.Serializer):
    source = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")  # type: ignore[assignment]
    target = serializers.CharField(max_length=120)
    transform = serializers.ChoiceField(choices=mapping.TRANSFORMS, required=False, default="none")
    default = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")


class ConnectionSerializer(serializers.ModelSerializer):
    target_folder = ScopedRelatedField(model=Folder, required=False)
    module = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    headers = HeaderSerializer(many=True, required=False)
    mapping = RuleSerializer(many=True, required=False)
    #: Write-only. A key with a value sets it, with null or "" clears it; a key left out is kept.
    secrets = serializers.DictField(
        child=serializers.CharField(allow_blank=True, allow_null=True, max_length=8000),
        write_only=True,
        required=False,
    )
    secrets_set = serializers.SerializerMethodField()
    # Not the model's URLField validator: it refuses single-label hosts ("scanner", "backend"),
    # which a self-hosted install calls. validate_base_url checks the scheme; the address guard
    # in client.py decides which hosts may be reached.
    base_url = serializers.CharField(max_length=2048)

    class Meta:
        model = Connection
        fields = (
            "id",
            "name",
            "kind",
            "module",
            "target_folder",
            "enabled",
            "base_url",
            "method",
            "auth_type",
            "auth_config",
            "headers",
            "body",
            "polling_minutes",
            "verify_tls",
            "records_path",
            "mapping",
            "match_on",
            "ticket_config",
            "secrets",
            "secrets_set",
            "last_test",
            "last_import",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("last_test", "last_import", "created_at", "updated_at")

    def get_secrets_set(self, obj: Connection) -> dict[str, str]:
        """Which secrets are stored, masked (never the value)."""
        return {k: mask(str(v)) for k, v in obj.secrets.items() if v}

    def validate_module(self, value: str) -> str:
        if value and value not in VIEWSETS:
            raise ValidationError(f"Choose one of: {', '.join(VIEWSETS)}.")
        return value

    def validate_target_folder(self, folder: Folder) -> Folder:
        if folder.content_type != Folder.ContentType.DOMAIN:
            raise ValidationError("Imported records go into a domain.")
        return folder

    def validate_base_url(self, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValidationError("Enter an http:// or https:// URL.")
        if parts.username or parts.password:
            raise ValidationError("Put credentials in Authentication, not in the URL.")
        return value

    def validate_polling_minutes(self, value: int) -> int:
        if value and not 5 <= value <= 10080:
            raise ValidationError("Between 5 minutes and 7 days (10080), or 0 for manual only.")
        return value

    def validate_auth_config(self, value: Any) -> dict[str, str]:
        if not isinstance(value, dict):
            raise ValidationError("Expected an object.")
        unknown = set(value) - set(AUTH_CONFIG_KEYS)
        if unknown:
            raise ValidationError(f"Unknown keys: {', '.join(sorted(unknown))}.")
        return {k: str(v)[:2000] for k, v in value.items() if v not in (None, "")}

    def validate_secrets(self, value: dict[str, Any]) -> dict[str, Any]:
        for key in value:
            if key not in SECRET_KEYS and not key.startswith("header:"):
                raise ValidationError(f"Unknown secret: {key}.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        def current(name: str, default: Any = None) -> Any:
            return attrs.get(name, getattr(self.instance, name, default))

        kind = current("kind", Connection.Kind.IMPORT)
        if self.instance is not None and "kind" in attrs and attrs["kind"] != self.instance.kind:
            raise ValidationError({"kind": ["The kind of a connection can't be changed."]})
        module = current("module")
        if kind == Connection.Kind.IMPORT:
            if not module:
                raise ValidationError({"module": ["Choose the module the records go to."]})
            if current("target_folder") is None:
                raise ValidationError({"target_folder": ["Choose the domain the records go into."]})
        else:
            attrs["ticket_config"] = tickets_config(kind, current("ticket_config", {}) or {})
            attrs["module"] = ""
            if current("target_folder") is None:
                attrs["target_folder"] = Folder.get_root_folder()
        auth = current("auth_type", Connection.Auth.NONE)
        cfg = current("auth_config", {}) or {}
        if auth == Connection.Auth.BASIC and not cfg.get("username"):
            raise ValidationError({"auth_config": ["Basic auth needs a user name."]})
        if auth == Connection.Auth.OAUTH2:
            if not cfg.get("token_url") or not cfg.get("client_id"):
                raise ValidationError({"auth_config": ["OAuth 2.0 needs a token URL and a client ID."]})
            try:
                self.validate_base_url(str(cfg["token_url"]))
            except ValidationError as exc:
                raise ValidationError({"auth_config": [f"Token URL: {exc.detail[0]}"]}) from exc  # type: ignore[index]
        names = [h["name"].lower() for h in current("headers", []) or []]
        if len(names) != len(set(names)):
            raise ValidationError({"headers": ["Each header once."]})
        if module:
            request = self.context.get("request")
            targets = {f["id"] for f in target_fields(module, request)}
            rules = current("mapping", []) or []
            for i, rule in enumerate(rules):
                if rule["target"] not in targets:
                    raise ValidationError(
                        {"mapping": [f"Row {i + 1}: “{rule['target']}” is not a field of {module}."]}
                    )
            seen = [r["target"] for r in rules]
            if len(seen) != len(set(seen)):
                raise ValidationError({"mapping": ["Each field once."]})
            match_on = current("match_on", "name")
            if match_on not in targets:
                raise ValidationError({"match_on": [f"“{match_on}” is not a field of {module}."]})
        return attrs

    def _apply_secrets(
        self, instance: Connection, changes: dict[str, Any] | None, headers: list[Any]
    ) -> None:
        stored = dict(instance.secrets)
        for key, value in (changes or {}).items():
            if value in (None, ""):
                stored.pop(key, None)
            else:
                stored[key] = value
        # A header no longer secret, or gone, takes its stored value with it.
        secret_headers = {f"header:{h['name']}" for h in headers if h.get("secret")}
        stored = {k: v for k, v in stored.items() if not k.startswith("header:") or k in secret_headers}
        instance.secret_blob = seal(stored)

    def create(self, validated_data: dict[str, Any]) -> Connection:
        changes = validated_data.pop("secrets", None)
        instance = Connection(**validated_data)
        self._apply_secrets(instance, changes, instance.headers)
        instance.save()
        return instance

    def update(self, instance: Connection, validated_data: dict[str, Any]) -> Connection:
        changes = validated_data.pop("secrets", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        self._apply_secrets(instance, changes, instance.headers)
        instance.save()
        return instance


def _detail(exc: APIException) -> Any:
    return exc.detail if isinstance(exc.detail, dict | list) else [str(exc.detail)]


class ConnectionViewSet(BaseModelViewSet):
    model = Connection
    serializer_class = ConnectionSerializer
    ordering: ClassVar[list[str]] = ["name"]
    filterset_fields: ClassVar[list[str]] = ["module", "enabled", "kind"]
    search_fields: ClassVar[list[str]] = ["name", "base_url"]

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        return Folder.get_root_folder()

    def save_new(self, serializer: Any) -> None:
        serializer.save(folder=Folder.get_root_folder())

    def _staged(self, conn: Connection, request: Request) -> Connection:
        """The connection as saved, with the unsaved form values sent with the request on top."""
        overrides = request.data.get("config") if hasattr(request.data, "get") else None
        if not overrides:
            return conn
        if not isinstance(overrides, dict):
            raise ValidationError({"config": ["Expected an object."]})
        ser = ConnectionSerializer(conn, data=overrides, partial=True, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        staged = copy.copy(conn)
        data = dict(ser.validated_data)
        changes = data.pop("secrets", None)
        for key, value in data.items():
            setattr(staged, key, value)
        ser._apply_secrets(staged, changes, staged.headers)
        return staged

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    @action(detail=True, methods=["post"])
    def test(self, request: Request, pk: str | None = None) -> Response:
        """Dry run: one request, what came back, what the mapping makes of it. Nothing is saved."""
        conn = self.get_object()
        if not rbac.can_on_object(request.user, "change", conn):
            raise PermissionDenied()
        staged = self._staged(conn, request)
        if staged.kind != Connection.Kind.IMPORT:
            return self._check_tickets(conn, staged)
        out = client.run(staged)
        report = _report(out, staged)
        if staged is conn:
            conn.last_test = {
                "at": timezone.now().isoformat(),
                "ok": report["ok"],
                "status": out.status,
                "latency_ms": out.latency_ms,
            }
            conn.save(update_fields=["last_test", "updated_at"])
        return Response(report)

    def _check_tickets(self, conn: Connection, staged: Connection) -> Response:
        """R3-4: a ticket connection's check: {"ok", "message"}, recorded like a dry run."""
        try:
            ok, message = True, tickets.check(staged)
        except tickets.TicketError as exc:
            ok, message = False, str(exc)
        if staged is conn:
            conn.last_test = {"at": timezone.now().isoformat(), "ok": ok, "status": None, "latency_ms": None}
            conn.save(update_fields=["last_test", "updated_at"])
        return Response({"ok": ok, "message": message})

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT}, operation_id="connections_import")
    @action(detail=True, methods=["post"], url_path="import")
    def run_import(self, request: Request, pk: str | None = None) -> Response:
        """Run the request and create or update the mapped records in the target domain."""
        conn = self.get_object()
        if not rbac.can_on_object(request.user, "change", conn):
            raise PermissionDenied()
        if not conn.enabled:
            raise Conflict("This connection is disabled.")
        if conn.kind != Connection.Kind.IMPORT:
            raise Conflict("This connection creates tickets; it does not import records.")
        if not conn.mapping:
            raise Conflict("Map at least one field before importing.")
        out = client.run(conn)
        report = _report(out, conn)
        if not out.ok or report["records"] is None:
            raise Conflict(
                {
                    "detail": "The request did not return importable records; see the diagnostics.",
                    "diagnostics": report["diagnostics"],
                }
            )
        rows, _ = mapping.records(out.data, conn.records_path)
        result = import_records(conn, rows or [], request)
        conn.last_import = {k: v for k, v in result.items() if k != "errors"} | {
            "errors": result["errors"][:10]
        }
        conn.save(update_fields=["last_import", "updated_at"])
        return Response(result)


def _report(out: client.Outcome, conn: Connection) -> dict[str, Any]:
    rows: list[dict[str, Any]] | None = None
    sample_keys: list[str] = []
    checks: list[dict[str, Any]] = []
    preview: list[dict[str, Any]] = []
    if out.ok and out.is_json:
        rows, note = mapping.records(out.data, conn.records_path)
        if rows is None:
            out.add("error", "schema_mismatch", note + " Set the records path to where the list is.")
            out.ok = False
        else:
            if note:
                out.add("info", "records_path", note)
            out.add("ok", "records", f"{len(rows)} record(s) found.")
            if len(rows) > mapping.MAX_RECORDS:
                out.add(
                    "warning",
                    "too_many",
                    f"Only the first {mapping.MAX_RECORDS} are imported in one run; filter or page the API.",
                )
            first = rows[0] if rows else None
            sample_keys = mapping.keys_of(first) if first else []
            checks = mapping.check(first, conn.mapping)
            missing = [c["source"] for c in checks if c["source"] and not c["found"]]
            if missing:
                out.add(
                    "warning",
                    "schema_mismatch",
                    "Not in the first record: "
                    + ", ".join(missing)
                    + ". Check the key names (case matters).",
                )
            fields = target_fields(conn.module, None)
            preview = [coerce_choices(mapping.apply(r, conn.mapping), fields) for r in rows[:PREVIEW_ROWS]]
            required = [f["id"] for f in fields if f["required"] and f["id"] not in {"folder"}]
            mapped = {r["target"] for r in conn.mapping}
            lacking = [f for f in required if f not in mapped]
            if lacking and conn.mapping:
                out.add(
                    "warning",
                    "mapping_missing",
                    "Required by the module and not mapped: " + ", ".join(lacking) + ". Records will fail.",
                )
            if not conn.mapping:
                out.add("info", "mapping_empty", "Map the fields to preview what would be imported.")
    shown = out.body_text[: BODY_SHOWN_KB * 1024]
    return {
        "ok": out.ok,
        "status": out.status,
        "latency_ms": out.latency_ms,
        "request": out.request,
        "response_headers": out.response_headers,
        "body": shown,
        "body_truncated": out.truncated or len(shown) < len(out.body_text),
        "is_json": out.is_json,
        "diagnostics": [d.as_dict() for d in out.diagnostics],
        "records": None if rows is None else len(rows),
        "sample_keys": sample_keys,
        "mapping_check": checks,
        "preview": preview,
    }


# --- the import ------------------------------------------------------------------------------


def coerce_choices(payload: dict[str, Any], fields: list[dict[str, Any]]) -> dict[str, Any]:
    """A choice given by its label ("High", "critical") becomes its stored value (2, 3)."""
    for f in fields:
        options = f.get("options")
        if not options or f["custom"] or f["id"] not in payload:
            continue
        value = payload[f["id"]]
        values = [o["value"] for o in options]
        if value in values:
            continue
        text = str(value).strip().lower()
        for o in options:
            if text in {str(o["value"]).lower(), str(o["label"]).lower()}:
                payload[f["id"]] = o["value"]
                break
    return payload


def _target_view(module: str, request: Request, action_name: str) -> Any:
    view = import_string(VIEWSETS[module])()
    view.request = request
    view.args = ()
    view.kwargs = {}
    view.format_kwarg = None
    view.action = action_name
    if not FeatureFlagRequired().has_permission(request, view):
        raise PermissionDenied(f"The {module} module is disabled.")
    return view


def _match(view: Any, conn: Connection, payload: dict[str, Any]) -> Any:
    key = conn.match_on
    if key.startswith("custom_fields."):
        value = (payload.get("custom_fields") or {}).get(key.split(".", 1)[1])
        lookup = {f"custom_fields__{key.split('.', 1)[1]}": value}
    else:
        value = payload.get(key)
        lookup = {f"{key}__iexact" if isinstance(value, str) else key: value}
    if value in (None, ""):
        return None
    return view.get_queryset().filter(folder=conn.target_folder, **lookup).first()


def import_records(conn: Connection, rows: list[dict[str, Any]], request: Request) -> dict[str, Any]:
    started = timezone.now()
    created = updated = failed = 0
    errors: list[dict[str, Any]] = []
    view = _target_view(conn.module, request, "create")
    writable = builtin_fields(conn.module)
    fields = target_fields(conn.module, request)
    for index, row in enumerate(rows[: mapping.MAX_RECORDS]):
        payload = coerce_choices(mapping.apply(row, conn.mapping), fields)
        if "folder" in writable and "folder" not in payload:
            payload["folder"] = str(conn.target_folder.pk)
        try:
            with transaction.atomic():
                existing = _match(view, conn, payload)
                if existing is not None:
                    if not rbac.can_on_object(request.user, "change", existing):
                        raise PermissionDenied("You may not change this record.")
                    payload.pop("folder", None)
                    ser = view.get_serializer(existing, data=payload, partial=True)
                    ser.is_valid(raise_exception=True)
                    view.perform_update(ser)
                    updated += 1
                else:
                    ser = view.get_serializer(data=payload)
                    ser.is_valid(raise_exception=True)
                    view.perform_create(ser)
                    created += 1
        except APIException as exc:
            failed += 1
            if len(errors) < ERRORS_KEPT:
                errors.append(
                    {
                        "row": index + 1,
                        "key": payload.get(conn.match_on.split(".")[-1]),
                        "errors": _detail(exc),
                    }
                )
    return {
        "at": started.isoformat(),
        "total": min(len(rows), mapping.MAX_RECORDS),
        "skipped": max(0, len(rows) - mapping.MAX_RECORDS),
        "created": created,
        "updated": updated,
        "failed": failed,
        "errors": errors,
    }
