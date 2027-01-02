"""The form schema engine (release 2, request 2).

An administrator customises each module's Add/Edit form: built-in fields get a new label, help,
placeholder, order, Required, or are hidden; custom fields are added with their type and rules.
Every record keeps its custom values in `custom_fields`. The API checks those values here, on every
create and update, against the module's current definition, so a change takes effect at once.
"""

from __future__ import annotations

import datetime as dt
import re
from functools import cache
from importlib import import_module
from typing import Any

import jsonschema
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import EmailValidator
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

# module key (the web app's URL name) -> (app_label.Model, serializer "module.Class")
MODULES: dict[str, tuple[str, str]] = {
    "perimeters": ("core.Perimeter", "core.views.PerimeterSerializer"),
    "compliance-assessments": (
        "core.ComplianceAssessment",
        "core.compliance_views.ComplianceAssessmentSerializer",
    ),
    "applied-controls": ("core.AppliedControl", "core.control_views.AppliedControlSerializer"),
    "evidences": ("core.Evidence", "core.evidence_views.EvidenceSerializer"),
    "assets": ("core.Asset", "core.asset_views.AssetSerializer"),
    "vulnerabilities": ("core.Vulnerability", "core.vulnerability_views.VulnerabilitySerializer"),
    "risk-assessments": ("core.RiskAssessment", "core.risk_views.RiskAssessmentSerializer"),
    "risk-scenarios": ("core.RiskScenario", "core.risk_views.RiskScenarioSerializer"),
    "patches": ("secops.Patch", "secops.views.PatchSerializer"),
    "threat-intel": ("secops.ThreatIndicator", "secops.views.ThreatIndicatorSerializer"),
    "vendors": ("vendors.Vendor", "vendors.views.VendorSerializer"),
    "vendor-reviews": ("vendors.VendorReview", "vendors.views.VendorReviewSerializer"),
    "vendor-findings": ("vendors.VendorFinding", "vendors.views.VendorFindingSerializer"),
}

FIELD_TYPES = (
    "text",
    "number",
    "select",
    "multi-select",
    "date",
    "textarea",
    "toggle",
    "url",
    "email",
    "file",
)
MAX_CUSTOM_FIELDS = 50
MAX_TEXT = 1000
MAX_TEXTAREA = 10000
MAX_OPTIONS = 100
CUSTOM_ID = re.compile(r"^[a-z][a-z0-9_]{1,48}$")

_RULE = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "regex": {"type": "string", "maxLength": 200},
        "min": {"type": "number"},
        "max": {"type": "number"},
        "message": {"type": "string", "maxLength": 200},
    },
}
_OPTION = {
    "type": "object",
    "additionalProperties": False,
    "required": ["value", "label"],
    "properties": {
        "value": {"type": "string", "minLength": 1, "maxLength": 100},
        "label": {"type": "string", "minLength": 1, "maxLength": 200},
    },
}
DEFINITION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fields"],
    "properties": {
        "fields": {
            "type": "array",
            "maxItems": 200,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["fieldId"],
                "properties": {
                    "fieldId": {"type": "string", "minLength": 1, "maxLength": 50},
                    "builtin": {"type": "boolean"},
                    "label": {"type": "string", "maxLength": 100},
                    "type": {"enum": list(FIELD_TYPES)},
                    "required": {"type": "boolean"},
                    "placeholder": {"type": "string", "maxLength": 200},
                    "helpText": {"type": "string", "maxLength": 500},
                    "options": {"type": "array", "maxItems": MAX_OPTIONS, "items": _OPTION},
                    "validationRule": _RULE,
                    "archived": {"type": "boolean"},
                },
            },
        }
    },
}

EMPTY: tuple[Any, ...] = (None, "", [])
REQUIRED = "This field is required."


@cache
def model_label_for(module: str) -> str:
    return MODULES[module][0]


@cache
def module_for_model(label: str) -> str | None:
    for module, (model_label, _serializer) in MODULES.items():
        if model_label == label:
            return module
    return None


def serializer_class(module: str) -> type[serializers.Serializer]:
    path = MODULES[module][1]
    mod, _, name = path.rpartition(".")
    cls: type[serializers.Serializer] = getattr(import_module(mod), name)
    return cls


def builtin_fields(module: str) -> dict[str, serializers.Field]:
    """The writable fields of the module's serializer: what a built-in entry may name."""
    fields = serializer_class(module)().get_fields()
    return {name: f for name, f in fields.items() if not f.read_only and name not in {"custom_fields", "id"}}


def _json_key(builtins: dict[str, serializers.Field], fid: str) -> tuple[str, str] | None:
    """`security_objectives.privacy`: a key inside one of the module's writable JSON fields.

    The forms show some JSON fields as one field per key (an asset's objectives, a control's
    costs), so the customizer lists each key, under its dotted path.
    """
    head, dot, key = fid.partition(".")
    if dot and key and isinstance(builtins.get(head), serializers.JSONField) and CUSTOM_ID.match(key):
        return head, key
    return None


def _json_member(holder: Any, key: str) -> Any:
    """A key's value in a JSON field: flat (`{"build": …}`) or the objectives shape
    (`{"objectives": {"privacy": {"value": 2, …}}}`)."""
    if not isinstance(holder, dict):
        return None
    inner = holder.get("objectives")
    member = inner.get(key) if isinstance(inner, dict) else holder.get(key)
    return member.get("value") if isinstance(member, dict) and "value" in member else member


# --- the definition ------------------------------------------------------------------


def clean_definition(module: str, definition: Any, previous: list[dict[str, Any]]) -> dict[str, Any]:
    """Check a definition an administrator saves. Raises ValidationError with readable messages."""
    try:
        jsonschema.validate(definition, DEFINITION_SCHEMA)
    except jsonschema.ValidationError as exc:
        where = "/".join(str(p) for p in exc.absolute_path)
        raise ValidationError({"definition": [f"{where or 'definition'}: {exc.message}"]}) from exc

    builtins = builtin_fields(module)
    before = {f["fieldId"]: f for f in previous if not f.get("builtin")}
    seen: set[str] = set()
    errors: list[str] = []
    custom = 0
    out: list[dict[str, Any]] = []
    for field in definition["fields"]:
        fid = field["fieldId"]
        if fid in seen:
            errors.append(f"{fid}: listed twice.")
            continue
        seen.add(fid)
        if field.get("builtin"):
            if fid not in builtins and not _json_key(builtins, fid):
                errors.append(f"{fid}: not a field of this form.")
                continue
            platform_required = fid in builtins and builtins[fid].required
            if field.get("archived") and platform_required:
                errors.append(f"{fid}: a field the platform requires cannot be hidden.")
            entry = {
                k: v
                for k, v in field.items()
                if k
                in {
                    "fieldId",
                    "builtin",
                    "label",
                    "required",
                    "placeholder",
                    "helpText",
                    "archived",
                    "validationRule",
                }
            }
            if platform_required:
                entry.pop("required", None)  # always required; nothing to override
            _check_rule(fid, entry.get("validationRule"), errors)
            out.append(entry)
            continue
        custom += 1
        if not CUSTOM_ID.match(fid):
            errors.append(
                f"{fid}: a custom field id is 2–49 lowercase letters, digits or _, starting with a letter."
            )
        if fid in builtins:
            errors.append(f"{fid}: already the name of a built-in field.")
        if not field.get("label", "").strip():
            errors.append(f"{fid}: give a label.")
        ftype = field.get("type")
        if ftype is None:
            errors.append(f"{fid}: give a type.")
            continue
        old = before.get(fid)
        if old and old.get("type") != ftype:
            errors.append(
                f"{fid}: the type of a field cannot change once records may hold it; "
                "archive it and add a new one."
            )
        if ftype in {"select", "multi-select"}:
            options = field.get("options") or []
            values = [o["value"] for o in options]
            if not options:
                errors.append(f"{fid}: a choice field needs at least one option.")
            if len(set(values)) != len(values):
                errors.append(f"{fid}: two options have the same value.")
        elif field.get("options"):
            errors.append(f"{fid}: only choice fields have options.")
        _check_rule(fid, field.get("validationRule"), errors)
        out.append({"builtin": False, "required": False, "archived": False, **field})
    if custom > MAX_CUSTOM_FIELDS:
        errors.append(f"At most {MAX_CUSTOM_FIELDS} custom fields per form.")
    removed = sorted(set(before) - seen)
    if removed:
        errors.append(
            "Custom fields cannot be deleted, so records keep their values: "
            f"archive {', '.join(removed)} instead."
        )
    if errors:
        raise ValidationError({"definition": errors})
    return {"fields": out}


def _check_rule(fid: str, rule: dict[str, Any] | None, errors: list[str]) -> None:
    if not rule:
        return
    if "regex" in rule:
        try:
            re.compile(rule["regex"])
        except re.error as exc:
            errors.append(f"{fid}: the pattern is not a valid regular expression ({exc}).")
    if "min" in rule and "max" in rule and rule["min"] > rule["max"]:
        errors.append(f"{fid}: min is greater than max.")


# --- values on a record ----------------------------------------------------------------


def schema_fields(module: str, request: Any) -> list[dict[str, Any]]:
    """The module's current fields, read once per request (a change applies from the next request)."""
    cache_attr = "_trioptix_form_schemas"
    store: dict[str, list[dict[str, Any]]] | None = getattr(request, cache_attr, None) if request else None
    if store is not None and module in store:
        return store[module]
    from customization.models import FormSchema

    row = FormSchema.objects.filter(module=module).first()
    fields = row.fields if row else []
    if request is not None:
        if store is None:
            store = {}
            setattr(request, cache_attr, store)
        store[module] = fields
    return fields


def validate_record(
    serializer: serializers.ModelSerializer, module: str, attrs: dict[str, Any], data: Any
) -> dict[str, Any]:
    """Apply the module's definition to a create or update: built-in rules, then custom values."""
    request = serializer.context.get("request")
    fields = schema_fields(module, request)
    instance = serializer.instance
    creating = instance is None
    errors: dict[str, Any] = {}

    for field in fields:
        if not field.get("builtin") or field.get("archived"):
            continue
        name = field["fieldId"]
        head, dot, key = name.partition(".")
        if dot:  # a key inside a JSON field: checked there, reported on the JSON field
            present = head in attrs
            value = _json_member(attrs.get(head), key)
            if not present and not creating:
                continue
            label = field.get("label") or key
            if field.get("required") and _empty(value):
                errors.setdefault(head, []).append(f"{label}: {REQUIRED}")
            elif not _empty(value) and field.get("validationRule"):
                msg = _rule_error(field, value)
                if msg:
                    errors.setdefault(head, []).append(f"{label}: {msg}")
            continue
        present = name in attrs
        value = attrs.get(name)
        if field.get("required") and (creating or present) and _empty(value):
            errors[name] = [REQUIRED]
        elif present and not _empty(value) and field.get("validationRule"):
            msg = _rule_error(field, value)
            if msg:
                errors[name] = [msg]

    incoming = attrs.pop("custom_fields", None) if "custom_fields" in attrs else None
    if incoming is not None and not isinstance(incoming, dict):
        raise ValidationError({"custom_fields": ["Expected an object of field id → value."]})
    existing: dict[str, Any] = dict(getattr(instance, "custom_fields", None) or {})
    if incoming is not None or creating:
        merged, custom_errors = _clean_custom(fields, incoming or {}, existing, creating, request)
        if custom_errors:
            errors["custom_fields"] = custom_errors
        attrs["custom_fields"] = merged
    if errors:
        raise ValidationError(errors)
    return attrs


def _clean_custom(
    fields: list[dict[str, Any]],
    incoming: dict[str, Any],
    existing: dict[str, Any],
    creating: bool,
    request: Any,
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    custom = {f["fieldId"]: f for f in fields if not f.get("builtin")}
    errors: dict[str, list[str]] = {}
    out = dict(existing)  # archived fields and fields not sent keep their values
    for key in incoming:
        if key not in custom:
            errors[key] = ["Not a field of this form."]
        elif custom[key].get("archived"):
            errors[key] = ["This field is archived; its value can no longer change."]
    for fid, field in custom.items():
        if field.get("archived"):
            continue
        if fid in incoming:
            value = incoming[fid]
            if _empty(value):
                out.pop(fid, None)
                if field.get("required"):
                    errors[fid] = [REQUIRED]
                continue
            cleaned, msg = _clean_value(field, value, request)
            if msg:
                errors[fid] = [msg]
            else:
                out[fid] = cleaned
        elif creating and field.get("required"):
            errors[fid] = [REQUIRED]
    return out, errors


def _empty(value: Any) -> bool:
    if hasattr(value, "exists") and callable(value.exists):  # an m2m list
        return not value
    return any(value is e or value == e for e in EMPTY) if not isinstance(value, bool) else False


def _clean_value(field: dict[str, Any], value: Any, request: Any) -> tuple[Any, str | None]:
    ftype = field["type"]
    rule = field.get("validationRule") or {}
    message = rule.get("message")
    if ftype in {"text", "textarea"}:
        limit = MAX_TEXT if ftype == "text" else MAX_TEXTAREA
        if not isinstance(value, str):
            return None, "Enter text."
        value = value.strip()
        if len(value) > limit:
            return None, f"At most {limit} characters."
    elif ftype == "number":
        if isinstance(value, str):
            try:
                value = float(value) if any(c in value for c in ".eE") else int(value)
            except ValueError:
                return None, "Enter a number."
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None, "Enter a number."
    elif ftype == "toggle":
        if not isinstance(value, bool):
            return None, "Expected true or false."
        return value, None
    elif ftype == "date":
        if not isinstance(value, str):
            return None, "Enter a date as YYYY-MM-DD."
        try:
            dt.date.fromisoformat(value)
        except ValueError:
            return None, "Enter a date as YYYY-MM-DD."
        if len(value) != 10:
            return None, "Enter a date as YYYY-MM-DD."
    elif ftype == "select":
        if value not in {o["value"] for o in field.get("options", [])}:
            return None, "Pick one of the options."
        return value, None
    elif ftype == "multi-select":
        if isinstance(value, str):
            value = [value]
        allowed = {o["value"] for o in field.get("options", [])}
        if not isinstance(value, list) or any(v not in allowed for v in value):
            return None, "Pick from the options."
        value = list(dict.fromkeys(value))
    elif ftype == "url":
        from core.control_views import validate_link

        if not isinstance(value, str) or len(value) > 2048:
            return None, "Enter an http(s) link."
        try:
            validate_link(value.strip())
        except ValidationError, DjangoValidationError:
            return None, "Enter an http(s) link."
        value = value.strip()
    elif ftype == "email":
        if not isinstance(value, str):
            return None, "Enter an email address."
        try:
            EmailValidator()(value.strip())
        except DjangoValidationError:
            return None, "Enter an email address."
        value = value.strip().lower()
    elif ftype == "file":
        return _clean_file(value, request)
    msg = _rule_error(field, value)
    if msg:
        return None, message or msg
    return value, None


def _rule_error(field: dict[str, Any], value: Any) -> str | None:
    rule = field.get("validationRule") or {}
    message = rule.get("message")
    lo, hi, pattern = rule.get("min"), rule.get("max"), rule.get("regex")
    if isinstance(value, str):
        if pattern and not re.fullmatch(pattern, value):
            return message or "Does not match the expected format."
        size: float = len(value)
        unit = "characters"
    elif isinstance(value, int | float) and not isinstance(value, bool):
        size, unit = value, ""
    elif isinstance(value, list):
        size, unit = len(value), "choices"
    else:
        return None
    if lo is not None and size < lo:
        return message or (f"At least {lo:g} {unit}".strip() + ".")
    if hi is not None and size > hi:
        return message or (f"At most {hi:g} {unit}".strip() + ".")
    return None


def _clean_file(value: Any, request: Any) -> tuple[Any, str | None]:
    """A file field holds a reference to an evidence the user can see (uploads stay in Evidence)."""
    from core.models import Evidence
    from iam import rbac

    if isinstance(value, dict):
        value = value.get("id")
    if not isinstance(value, str) or request is None:
        return None, "Pick an evidence."
    try:
        ok = Evidence.objects.filter(pk=value, pk__in=rbac.viewable_ids(request.user, Evidence)).exists()
    except DjangoValidationError:
        ok = False
    return (value, None) if ok else (None, "Pick an evidence you can open.")


def represent(module: str, values: dict[str, Any] | None, request: Any) -> dict[str, Any]:
    """Custom values as the API returns them: a file reference becomes {id, str}."""
    values = dict(values or {})
    files = [f["fieldId"] for f in schema_fields(module, request) if f.get("type") == "file"]
    if not files:
        return values
    from core.models import Evidence

    ids = [values[f] for f in files if isinstance(values.get(f), str)]
    names = {str(e.pk): str(e) for e in Evidence.objects.filter(pk__in=ids)} if ids else {}
    for f in files:
        if isinstance(values.get(f), str):
            values[f] = {"id": values[f], "str": names.get(values[f], values[f])}
    return values
