"""Release 2, request 2: form definitions per module, applied by the API on every save."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from core.models import Asset, Evidence

pytestmark = pytest.mark.django_db

URL = "/api/form-schemas/"
ASSETS = URL + "assets/"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


def _put(
    client: Any, fields: list[dict[str, Any]], version: int | None = None, module: str = "assets"
) -> Any:
    if version is None:
        version = client.get(f"{URL}{module}/").json()["version"]
    return client.put(
        f"{URL}{module}/", {"definition": {"fields": fields}, "version": version}, format="json"
    )


CUSTOM = [
    {
        "fieldId": "hostname",
        "label": "Host name",
        "type": "text",
        "required": True,
        "validationRule": {"regex": r"[a-z0-9.-]+", "message": "Lowercase host name."},
    },
    {"fieldId": "cvss", "label": "CVSS", "type": "number", "validationRule": {"min": 0, "max": 10}},
    {
        "fieldId": "tier",
        "label": "Tier",
        "type": "select",
        "options": [{"value": "gold", "label": "Gold"}, {"value": "silver", "label": "Silver"}],
    },
    {
        "fieldId": "tags",
        "label": "Tags",
        "type": "multi-select",
        "options": [{"value": "a", "label": "A"}, {"value": "b", "label": "B"}],
    },
    {"fieldId": "audited", "label": "Audited", "type": "toggle"},
    {"fieldId": "seen", "label": "Seen on", "type": "date"},
    {"fieldId": "page", "label": "Page", "type": "url"},
    {"fieldId": "contact", "label": "Contact", "type": "email"},
    {"fieldId": "proof", "label": "Proof", "type": "file"},
]


def _asset(client: Any, corp: Any, **extra: Any) -> Any:
    return client.post("/api/assets/", {"name": "CRM", "folder": str(corp.pk), **extra}, format="json")


def test_everyone_reads_only_administrators_change(admin_client, make_user, client_for, corp):
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    listing = client_for(analyst).get(URL)
    assert listing.status_code == 200
    modules = {r["module"] for r in listing.json()["results"]}
    assert {"assets", "applied-controls", "risk-scenarios"} <= modules
    assert all(r["can_change"] is False for r in listing.json()["results"])
    assert _put(client_for(analyst), CUSTOM).status_code == 403
    saved = _put(admin_client, CUSTOM)
    assert saved.status_code == 200, saved.json()
    assert saved.json()["version"] == 1 and saved.json()["can_change"] is True


def test_stale_version_is_a_conflict(admin_client):
    assert _put(admin_client, CUSTOM, version=0).status_code == 200
    assert _put(admin_client, CUSTOM, version=0).status_code == 409


@pytest.mark.parametrize(
    ("fields", "needle"),
    [
        ([{"fieldId": "x", "label": "X", "type": "text"}], "custom field id"),
        ([{"fieldId": "name", "label": "N", "type": "text"}], "built-in"),
        ([{"fieldId": "pick", "label": "P", "type": "select"}], "at least one option"),
        (
            [{"fieldId": "num", "label": "N", "type": "number", "options": [{"value": "a", "label": "A"}]}],
            "only choice fields",
        ),
        ([{"fieldId": "pat", "label": "P", "type": "text", "validationRule": {"regex": "("}}], "regular"),
        ([{"fieldId": "lim", "label": "L", "type": "number", "validationRule": {"min": 5, "max": 1}}], "min"),
        ([{"fieldId": "name", "builtin": True, "archived": True}], "cannot be hidden"),
        ([{"fieldId": "nope", "builtin": True}], "not a field"),
        ([{"fieldId": "name.first", "builtin": True}], "not a field"),
        ([{"fieldId": "security_objectives.", "builtin": True}], "not a field"),
        ([{"fieldId": "bad", "label": "B", "type": "colour"}], "colour"),
    ],
)
def test_definition_is_checked(admin_client, fields, needle):
    response = _put(admin_client, fields)
    assert response.status_code == 400
    assert needle in " ".join(response.json()["definition"])


def test_custom_fields_cannot_be_deleted_or_retyped(admin_client):
    assert _put(admin_client, CUSTOM).status_code == 200
    gone = _put(admin_client, CUSTOM[1:])
    assert gone.status_code == 400 and "archive hostname" in " ".join(gone.json()["definition"])
    retyped = [{**CUSTOM[0], "type": "textarea"}, *CUSTOM[1:]]
    assert "cannot change" in " ".join(_put(admin_client, retyped).json()["definition"])


def test_values_are_validated_and_stored(admin_client, corp):
    _put(admin_client, CUSTOM)
    missing = _asset(admin_client, corp)
    assert missing.status_code == 400
    assert missing.json()["custom_fields"] == {"hostname": ["This field is required."]}
    bad = _asset(
        admin_client,
        corp,
        custom_fields={
            "hostname": "CRM!",
            "cvss": 11,
            "tier": "bronze",
            "tags": ["c"],
            "audited": "yes",
            "seen": "2026-13-01",
            "page": "javascript:x",
            "contact": "nobody",
            "proof": "x",
            "extra": 1,
        },
    )
    errors = bad.json()["custom_fields"]
    assert errors["hostname"] == ["Lowercase host name."]
    assert set(errors) == {
        "hostname",
        "cvss",
        "tier",
        "tags",
        "audited",
        "seen",
        "page",
        "contact",
        "proof",
        "extra",
    }
    evidence = Evidence.objects.create(name="Pentest", folder=corp)
    good = _asset(
        admin_client,
        corp,
        custom_fields={
            "hostname": "crm.local",
            "cvss": "7.5",
            "tier": "gold",
            "tags": ["a", "a", "b"],
            "audited": True,
            "seen": "2026-12-01",
            "page": "https://x.test",
            "contact": "Ops@X.test",
            "proof": str(evidence.pk),
        },
    )
    assert good.status_code == 201, good.json()
    body = good.json()["custom_fields"]
    assert body["cvss"] == 7.5 and body["tags"] == ["a", "b"] and body["contact"] == "ops@x.test"
    assert body["proof"] == {"id": str(evidence.pk), "str": "Pentest"}
    stored = Asset.objects.get(pk=good.json()["id"]).custom_fields
    assert stored["proof"] == str(evidence.pk)


def test_archived_fields_keep_their_values(admin_client, corp):
    _put(admin_client, CUSTOM[:2])
    created = _asset(admin_client, corp, custom_fields={"hostname": "crm", "cvss": 3})
    pk = created.json()["id"]
    archived = [{**CUSTOM[0], "archived": True}, CUSTOM[1]]
    assert _put(admin_client, archived).status_code == 200
    # A required field that is archived no longer blocks a save, and its value stays.
    patched = admin_client.patch(f"/api/assets/{pk}/", {"custom_fields": {"cvss": 4}}, format="json")
    assert patched.status_code == 200, patched.json()
    assert patched.json()["custom_fields"] == {"hostname": "crm", "cvss": 4}
    frozen = admin_client.patch(f"/api/assets/{pk}/", {"custom_fields": {"hostname": "y"}}, format="json")
    assert frozen.status_code == 400 and "archived" in frozen.json()["custom_fields"]["hostname"][0]
    # A record saved before a field became required is not blocked by it on a later edit.
    _put(
        admin_client,
        [*archived, {"fieldId": "owner_team", "label": "Team", "type": "text", "required": True}],
    )
    assert admin_client.patch(f"/api/assets/{pk}/", {"description": "x"}, format="json").status_code == 200


def test_builtin_overrides_are_enforced(admin_client, corp):
    fields = [
        {"fieldId": "description", "builtin": True, "label": "Summary", "required": True},
        {"fieldId": "reference_link", "builtin": True, "validationRule": {"regex": r"https://intranet\..*"}},
    ]
    assert _put(admin_client, fields).status_code == 200
    missing = _asset(admin_client, corp)
    assert missing.json() == {"description": ["This field is required."]}
    wrong = _asset(admin_client, corp, description="CRM", reference_link="https://example.test")
    assert "reference_link" in wrong.json()
    ok = _asset(admin_client, corp, description="CRM", reference_link="https://intranet.example")
    assert ok.status_code == 201, ok.json()


def test_keys_inside_json_fields_can_be_customised(admin_client, corp):
    """The asset form shows each objective as its own field: the customizer saves them by path."""
    fields = [
        {"fieldId": "name", "builtin": True},
        {"fieldId": "security_objectives.privacy", "builtin": True, "label": "Privacy", "required": True},
        {"fieldId": "disaster_recovery_objectives.rpo", "builtin": True, "archived": True},
    ]
    saved = _put(admin_client, fields)
    assert saved.status_code == 200, saved.json()
    missing = _asset(
        admin_client,
        corp,
        security_objectives={"objectives": {"integrity": {"value": 2, "is_enabled": True}}},
    )
    assert missing.status_code == 400
    assert missing.json() == {"security_objectives": ["Privacy: This field is required."]}
    ok = _asset(
        admin_client, corp, security_objectives={"objectives": {"privacy": {"value": 1, "is_enabled": True}}}
    )
    assert ok.status_code == 201, ok.json()
    # An edit that leaves the objectives alone isn't held to the rule.
    edit = admin_client.patch(f"/api/assets/{ok.json()['id']}/", {"description": "x"}, format="json")
    assert edit.status_code == 200, edit.json()


def test_schema_changes_are_audited(admin_client):
    from auditlog.models import LogEntry

    _put(admin_client, CUSTOM[:1])
    assert LogEntry.objects.filter(content_type__model="formschema").exists()
