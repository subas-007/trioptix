"""AT-PLT-* and AT-SEC-* (FR-PLT-01…09, NFR-SEC-03/04)."""

from __future__ import annotations

import threading

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connection, transaction
from rest_framework.test import APIClient

from config.env import resolve_secret_key
from config.logging import REDACTED, redact_sensitive
from conftest import grant
from core.models import FilteringLabel, Perimeter
from core.services import next_ref_id

# --- settings / logging (AT-SEC-SETTINGS) ------------------------------------------------


def test_secret_key_required_without_debug(monkeypatch):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    with pytest.raises(ImproperlyConfigured):
        resolve_secret_key(debug=False)
    monkeypatch.setenv("DJANGO_SECRET_KEY", "change-me")
    with pytest.raises(ImproperlyConfigured):
        resolve_secret_key(debug=False)
    monkeypatch.setenv("DJANGO_SECRET_KEY", "a-real-secret-value")
    assert resolve_secret_key(debug=False) == "a-real-secret-value"


def test_log_redaction():
    event = {
        "event": "login",
        "password": "p",
        "headers": {"Authorization": "Token abc", "x": 1},
        "items": [{"token": "t"}],
        "user": "ana",
    }
    out = redact_sensitive(None, "info", event)
    assert out["password"] == REDACTED
    assert out["headers"] == {"Authorization": REDACTED, "x": 1}
    assert out["items"] == [{"token": REDACTED}]
    assert out["user"] == "ana"


# --- health / build / headers ----------------------------------------------------------


@pytest.mark.django_db
def test_health_is_public_and_checks_db():
    resp = APIClient().get("/api/health/")
    assert resp.status_code == 200 and resp.json() == {"status": "ok"}


@pytest.mark.django_db
def test_build_info(admin_client):
    body = admin_client.get("/api/build/").json()
    assert body["product"] == "Trioptix" and {"version", "commit"} <= set(body)


@pytest.mark.django_db
def test_security_headers():
    resp = APIClient().get("/api/health/")
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["X-Frame-Options"] == "DENY"
    assert resp["Referrer-Policy"] == "same-origin"
    assert "default-src 'none'" in resp["Content-Security-Policy"]


@pytest.mark.django_db
def test_list_conventions(admin_client, make_domain):
    corp = make_domain("Corp")
    for n in range(3):
        Perimeter.objects.create(name=f"P{n}", folder=corp, ref_id=f"PER-{n + 1}")
    page = admin_client.get("/api/perimeters/?limit=2&ordering=-name").json()
    assert set(page) == {"count", "next", "previous", "results"}
    assert page["count"] == 3 and [r["name"] for r in page["results"]] == ["P2", "P1"]
    assert admin_client.get("/api/perimeters/?search=P1").json()["count"] == 1
    assert admin_client.get(f"/api/perimeters/?folder={corp.pk}").json()["count"] == 3
    capped = admin_client.get("/api/perimeters/?limit=100000")
    assert capped.status_code == 200


@pytest.mark.django_db
def test_choice_endpoints(admin_client):
    assert {"value": "in_prod", "label": "In production"} in admin_client.get(
        "/api/perimeters/lc_status/"
    ).json()
    assert [c["value"] for c in admin_client.get("/api/folders/content_type/").json()] == ["GL", "DO", "EN"]


# --- filtering labels (FR-PLT-03) --------------------------------------------------------


@pytest.mark.django_db
def test_filtering_label_rules(make_domain, make_user, client_for, admin_client):
    corp = make_domain("Corp")
    analyst, reader = make_user(), make_user()
    grant(analyst, corp, "Analyst")
    grant(reader, corp, "Reader")
    created = client_for(analyst).post("/api/filtering-labels/", {"label": "pci_scope"}, format="json")
    assert created.status_code == 201
    label_id = created.json()["id"]
    assert client_for(reader).get("/api/filtering-labels/").json()["count"] == 1
    assert client_for(reader).post("/api/filtering-labels/", {"label": "x"}, format="json").status_code == 403
    assert (
        client_for(analyst)
        .patch(f"/api/filtering-labels/{label_id}/", {"label": "y"}, format="json")
        .status_code
        == 403
    )
    bad = client_for(analyst).post("/api/filtering-labels/", {"label": "has space"}, format="json")
    assert bad.status_code == 400
    assert admin_client.delete(f"/api/filtering-labels/{label_id}/").status_code == 204
    assert not FilteringLabel.objects.exists()


# --- settings singletons (FR-PLT-04) ----------------------------------------------------------


@pytest.mark.django_db
def test_global_settings_and_flags(make_domain, make_user, client_for, admin_client):
    reader = make_user()
    grant(reader, make_domain("Corp"), "Reader")
    assert client_for(reader).get("/api/settings/global/").json()["value"]["currency"] == "€"
    assert (
        client_for(reader)
        .patch("/api/settings/global/", {"value": {"currency": "$"}}, format="json")
        .status_code
        == 403
    )
    ok = admin_client.patch("/api/settings/global/", {"value": {"currency": "$"}}, format="json")
    assert ok.status_code == 200 and ok.json()["value"]["currency"] == "$"
    assert (
        admin_client.patch("/api/settings/global/", {"value": {"nope": 1}}, format="json").status_code == 400
    )
    flags = admin_client.patch("/api/settings/feature-flags/", {"value": {"risk": False}}, format="json")
    assert flags.json()["value"]["risk"] is False


MODULE_PATHS = {
    "compliance": [
        "/api/compliance-assessments/",
        "/api/requirement-assessments/",
        "/api/requirement-assignments/",
    ],
    "risk": ["/api/risk-assessments/", "/api/risk-scenarios/"],
    "assets": ["/api/assets/"],
    "vulnerabilities": ["/api/vulnerabilities/"],
    "evidence": ["/api/evidences/", "/api/evidence-revisions/"],
}


@pytest.mark.django_db
@pytest.mark.parametrize("module", list(MODULE_PATHS))
def test_disabled_module_is_403_for_everyone_and_others_stay(module, admin_client):
    """FR-PLT-04 / UAT-PLT-05 (dry run D-05): flags were stored but not enforced."""
    for path in MODULE_PATHS[module]:
        assert admin_client.get(path).status_code == 200, path
    admin_client.patch("/api/settings/feature-flags/", {"value": {module: False}}, format="json")
    for path in MODULE_PATHS[module]:
        resp = admin_client.get(path)
        assert resp.status_code == 403 and resp.json() == {"detail": "This module is disabled."}, path
        assert admin_client.post(path, {}, format="json").status_code == 403, path
    others = [p for m, paths in MODULE_PATHS.items() if m != module for p in paths]
    for path in [*others, "/api/applied-controls/", "/api/frameworks/", "/api/perimeters/"]:
        assert admin_client.get(path).status_code == 200, path
    admin_client.patch("/api/settings/feature-flags/", {"value": {module: True}}, format="json")
    assert admin_client.get(MODULE_PATHS[module][0]).status_code == 200


# --- audit log (FR-PLT-02) -------------------------------------------------------------------


@pytest.mark.django_db
def test_audit_log_admin_only_and_filterable(make_domain, make_user, client_for, admin_client, admin_user):
    corp = make_domain("Corp")
    admin_client.post("/api/perimeters/", {"name": "Office", "folder": str(corp.pk)}, format="json")
    log = admin_client.get("/api/audit-log/?model=perimeter").json()
    assert log["count"] >= 1 and log["results"][0]["model"] == "perimeter"
    assert log["results"][0]["actor"]["id"] == str(admin_user.pk)
    assert admin_client.get(f"/api/audit-log/?actor={admin_user.pk}&model=perimeter").json()["count"] >= 1
    manager = make_user()
    grant(manager, corp, "Domain manager")
    assert client_for(manager).get("/api/audit-log/").status_code == 403


@pytest.mark.django_db
def test_password_never_in_audit_log(admin_client):
    admin_client.post(
        "/api/users/", {"email": "n@example.test", "password": "Correct-Horse-Battery-9"}, format="json"
    )
    from auditlog.models import LogEntry

    assert all("password" not in (e.changes or {}) for e in LogEntry.objects.all())


# --- ref_id under concurrency (LG-24) ----------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_ref_id_distinct_under_concurrency(make_domain):
    corp = make_domain("Corp")
    errors: list[BaseException] = []

    def worker(tag: str) -> None:
        try:
            for n in range(25):
                with transaction.atomic():
                    ref = next_ref_id(Perimeter, corp, "PER")
                    Perimeter.objects.create(name=f"{tag}-{n}", folder=corp, ref_id=ref)
        except BaseException as exc:
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    refs = list(Perimeter.objects.values_list("ref_id", flat=True))
    assert len(refs) == 50 and len(set(refs)) == 50


def test_ref_id_requires_transaction():
    with pytest.raises(RuntimeError):
        next_ref_id(Perimeter, None, "PER")


# --- API contract (AT-API-SCHEMA) ------------------------------------------------------------


@pytest.mark.django_db
def test_openapi_schema_validates_without_warnings(tmp_path):
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(tmp_path / "openapi.yaml"))
    assert (tmp_path / "openapi.yaml").stat().st_size > 1000


# --- CSV export (FR-RPT-03, AT-FE-CRUD export) ---------------------------------------------


def _csv(resp):
    import csv
    import io

    assert resp.status_code == 200, resp.content
    assert resp["Content-Type"].startswith("text/csv")
    assert resp["Content-Disposition"].startswith('attachment; filename="')
    body = b"".join(resp.streaming_content).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(body)))


@pytest.mark.django_db
def test_csv_export_is_scoped_and_filtered(make_domain, make_user, client_for):
    acme, other = make_domain("Acme"), make_domain("Other")
    Perimeter.objects.create(name="Office", folder=acme, lc_status="in_prod")
    Perimeter.objects.create(name="Lab", folder=acme, lc_status="undefined")
    Perimeter.objects.create(name="Secret", folder=other)
    reader = make_user("reader@example.com")
    grant(reader, acme, "Reader")
    client = client_for(reader)

    rows = _csv(client.get("/api/perimeters/export/csv/"))
    assert sorted(r["name"] for r in rows) == ["Lab", "Office"]  # never the other domain
    assert rows[0]["folder"] == "Acme"  # refs exported as their label, not a dict
    assert _csv(client.get("/api/perimeters/export/csv/?search=off"))[0]["name"] == "Office"
    assert [r["name"] for r in _csv(client.get("/api/perimeters/export/csv/?lc_status=undefined"))] == ["Lab"]


@pytest.mark.django_db
def test_csv_export_neutralises_formulas(admin_client, make_domain):
    Perimeter.objects.create(name="=HYPERLINK(1)", folder=make_domain("Acme"), description="+1;@x")
    (row,) = _csv(admin_client.get("/api/perimeters/export/csv/"))
    assert row["name"] == "'=HYPERLINK(1)" and row["description"] == "'+1;@x"


@pytest.mark.django_db
def test_csv_export_uses_the_callers_serializer(make_domain, make_user, client_for):
    acme = make_domain("Acme")
    analyst = make_user("analyst@example.com")
    grant(analyst, acme, "Analyst")
    rows = _csv(client_for(analyst).get("/api/users/export/csv/"))
    assert set(rows[0]) == {"id", "email", "first_name", "last_name"}  # the directory, not admin fields
    assert "password" not in rows[0]


@pytest.mark.django_db
def test_csv_export_requires_authentication():
    assert APIClient().get("/api/perimeters/export/csv/").status_code == 401


# --- OpenAPI schema (CI "OpenAPI schema" step) --------------------------------------------


@pytest.mark.django_db
def test_schema_needs_no_database(tmp_path, django_assert_num_queries):
    """CI builds the schema on an empty database: no view may query while being described."""
    with django_assert_num_queries(0):
        call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(tmp_path / "openapi.yaml"))


@pytest.mark.django_db
def test_no_default_language_setting(admin_client):
    """English only (owner, 2026-12-24): the setting is gone, and a stored one is not shown."""
    from global_settings.models import GlobalSettings

    assert "default_language" not in admin_client.get("/api/settings/global/").json()["value"]
    bad = admin_client.patch("/api/settings/global/", {"value": {"default_language": "fr"}}, format="json")
    assert bad.status_code == 400
    row = GlobalSettings.objects.get()
    row.value = {**row.value, "default_language": "fr"}
    row.save(update_fields=["value"])
    assert "default_language" not in admin_client.get("/api/settings/global/").json()["value"]
