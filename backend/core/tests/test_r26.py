"""R2-6: evidence request links, the evidence zip export, the calendar."""

from __future__ import annotations

import csv
import datetime
import io
import zipfile
from datetime import timedelta
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import grant
from core import clock
from core import evidence as evidence_service
from core.models import AppliedControl, Evidence, EvidenceRequest, EvidenceRevision
from global_settings.models import FeatureFlags
from notifications.models import Notification

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
TODAY = datetime.date(2027, 3, 10)


@pytest.fixture(autouse=True)
def _private_dir(settings: Any, tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.ATTACHMENT_ROOT = tmp_path / "attachments"
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def analyst(make_user: Any, corp: Any, client_for: Any) -> tuple[Any, APIClient]:
    user = make_user()
    grant(user, corp, "Analyst")
    return user, client_for(user)


def _pdf(name: str = "proof.pdf") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, PDF, content_type="application/pdf")


def _token(body: dict[str, Any]) -> str:
    return str(body["upload_url"].rsplit("/", 1)[-1])


def _send(token: str, **extra: Any) -> Any:
    body = {"token": token, "attachment": _pdf(), "submitted_by": "Pat Vendor", **extra}
    return APIClient().post("/api/evidence-request/upload/", body, format="multipart")


# --- request links -------------------------------------------------------------------------------


def test_request_link_uploads_into_its_evidence_only(analyst, corp, django_capture_on_commit_callbacks):
    user, client = analyst
    target = Evidence.objects.create(name="Pen test report", folder=corp)
    other = Evidence.objects.create(name="Other", folder=corp)
    resp = client.post(
        "/api/evidence-requests/",
        {"evidence": str(target.pk), "note": "The 2027 report, please.", "days": 3, "max_uploads": 2},
        format="json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    token = _token(body)
    assert body["request"]["state"] == "open" and "token" not in str(body["request"])
    assert EvidenceRequest.objects.get().token_digest != token  # only the digest is kept

    preview = APIClient().post("/api/evidence-request/preview/", {"token": token}, format="json")
    assert preview.status_code == 200
    assert preview.json()["evidence"] == "Pen test report" and preview.json()["uploads_left"] == 2

    # A field naming another evidence is ignored: the file goes into the link's evidence.
    with django_capture_on_commit_callbacks(execute=True):
        assert _send(token, evidence=str(other.pk)).status_code == 201
    revision = EvidenceRevision.objects.get()
    assert revision.evidence_id == target.pk and revision.submitted_by == "Pat Vendor"
    assert revision.request_id == EvidenceRequest.objects.get().pk
    assert not other.revisions.exists()
    assert Notification.objects.filter(user=user, kind="evidence.request_uploaded").exists()
    listed = client.get(f"/api/evidence-revisions/?evidence={target.pk}").json()["results"][0]
    assert listed["submitted_by"] == "Pat Vendor"

    assert _send(token).status_code == 201
    used = _send(token)  # the second of two was the last
    assert used.status_code == 400 and "token" in used.json()
    assert EvidenceRequest.objects.get().state == "used"


def test_request_link_stops_on_expiry_and_revoke(analyst, corp):
    _, client = analyst
    evidence = Evidence.objects.create(name="Insurance", folder=corp)
    first = client.post("/api/evidence-requests/", {"evidence": str(evidence.pk)}, format="json").json()
    token = _token(first)
    EvidenceRequest.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    assert (
        APIClient().post("/api/evidence-request/preview/", {"token": token}, format="json").status_code == 404
    )
    assert _send(token).status_code == 400

    second = client.post("/api/evidence-requests/", {"evidence": str(evidence.pk)}, format="json").json()
    revoked = client.post(f"/api/evidence-requests/{second['request']['id']}/revoke/")
    assert revoked.status_code == 200 and revoked.json()["state"] == "revoked"
    assert _send(_token(second)).status_code == 400
    assert _send("not-a-token").status_code == 400
    assert not EvidenceRevision.objects.exists()
    # The file is still checked like any upload.
    third = client.post("/api/evidence-requests/", {"evidence": str(evidence.pk)}, format="json").json()
    bad = _send(_token(third), attachment=SimpleUploadedFile("x.pdf", b"<html><script>1</script></html>"))
    assert bad.status_code == 400 and "attachment" in bad.json()


def test_request_link_rights(corp, make_user, make_domain, client_for):
    evidence = Evidence.objects.create(name="Secret", folder=corp)
    reader = make_user()
    grant(reader, corp, "Reader")
    resp = client_for(reader).post("/api/evidence-requests/", {"evidence": str(evidence.pk)}, format="json")
    assert resp.status_code in (400, 403)
    outsider = make_user()
    grant(outsider, make_domain("Elsewhere"), "Analyst")
    resp = client_for(outsider).post("/api/evidence-requests/", {"evidence": str(evidence.pk)}, format="json")
    assert resp.status_code == 400  # the evidence is not visible to them
    assert not EvidenceRequest.objects.exists()


def test_public_calls_are_throttled(analyst, corp, settings):
    settings.EVIDENCE_REQUEST_CALLS_PER_HOUR = 2
    for _ in range(2):
        APIClient().post("/api/evidence-request/preview/", {"token": "x"}, format="json")
    assert (
        APIClient().post("/api/evidence-request/preview/", {"token": "x"}, format="json").status_code == 429
    )


# --- zip export -------------------------------------------------------------------------------------


def _zip_rows(content: bytes) -> tuple[list[str], list[dict[str, str]]]:
    archive = zipfile.ZipFile(io.BytesIO(content))
    manifest = archive.read("manifest.csv").decode("utf-8-sig")
    return sorted(archive.namelist()), list(csv.DictReader(io.StringIO(manifest)))


def test_zip_holds_exactly_the_visible_evidence(analyst, corp, make_domain):
    _, client = analyst
    with_file = Evidence.objects.create(name="Signed policy", folder=corp, ref_id="EVD-1")
    evidence_service.add_revision(with_file, link="https://example.com/v1")
    from core.files import check_upload

    upload = _pdf("policy.pdf")
    evidence_service.add_revision(with_file, upload=upload, checked=check_upload(upload))
    link_only = Evidence.objects.create(name="=HYPERLINK(1)", folder=corp, ref_id="EVD-2", status="approved")
    evidence_service.add_revision(link_only, link="https://example.com/doc")
    hidden = Evidence.objects.create(name="Hidden", folder=make_domain("Hidden"), ref_id="EVD-3")
    evidence_service.add_revision(hidden, link="https://example.com/hidden")

    resp = client.get("/api/evidences/export/zip/")
    assert resp.status_code == 200 and resp["Content-Type"] == "application/zip"
    names, rows = _zip_rows(b"".join(resp.streaming_content))
    assert names == ["EVD-1 Signed policy/v2-policy.pdf", "manifest.csv"]
    assert [r["ref_id"] for r in rows] == ["EVD-1", "EVD-2"]
    assert rows[0]["version"] == "2" and rows[0]["sha256"]
    assert rows[1]["name"] == "'=HYPERLINK(1)"  # no formula reaches a spreadsheet
    assert rows[1]["link"] == "https://example.com/doc"

    filtered = client.get("/api/evidences/export/zip/?status=approved")
    _, rows = _zip_rows(b"".join(filtered.streaming_content))
    assert [r["ref_id"] for r in rows] == ["EVD-2"]


def test_zip_refuses_past_the_limit(admin_client, corp, settings):
    settings.EVIDENCE_ZIP_MAX_MB = 0
    item = Evidence.objects.create(name="Big", folder=corp)
    from core.files import check_upload

    upload = _pdf()
    evidence_service.add_revision(item, upload=upload, checked=check_upload(upload))
    resp = admin_client.get("/api/evidences/export/zip/")
    assert resp.status_code == 400 and "Filter the list" in resp.json()["detail"]


# --- calendar --------------------------------------------------------------------------------------


def test_calendar_lists_visible_dates(analyst, corp, make_domain):
    _, client = analyst
    AppliedControl.objects.create(
        name="MFA rollout", folder=corp, status="in_progress", eta=TODAY - timedelta(days=2)
    )
    AppliedControl.objects.create(
        name="Done one", folder=corp, status="active", eta=TODAY - timedelta(days=1)
    )
    AppliedControl.objects.create(name="Elsewhere", folder=make_domain("Far"), eta=TODAY)
    AppliedControl.objects.create(name="Next year", folder=corp, eta=TODAY + timedelta(days=500))
    Evidence.objects.create(name="Certificate", folder=corp, expiry_date=TODAY + timedelta(days=5))

    resp = client.get("/api/calendar/?start=2027-03-01&end=2027-03-31")
    assert resp.status_code == 200, resp.content
    events = [(e["model"], e["name"], e["field"], e["overdue"]) for e in resp.json()]
    assert events == [
        ("applied-controls", "MFA rollout", "eta", True),
        ("applied-controls", "Done one", "eta", False),
        ("evidences", "Certificate", "expiry_date", False),
    ]

    flags = FeatureFlags.load()
    flags.value = {**(flags.value or {}), "evidence": False}
    flags.save()
    names = [e["name"] for e in client.get("/api/calendar/?start=2027-03-01&end=2027-03-31").json()]
    assert "Certificate" not in names

    assert client.get("/api/calendar/?start=2027-03-31&end=2027-03-01").status_code == 400
    assert client.get("/api/calendar/?start=2027-01-01&end=2028-06-01").status_code == 400
    assert client.get("/api/calendar/?start=nope&end=2027-03-01").status_code == 400
