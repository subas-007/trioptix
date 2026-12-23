"""AT-FILES-* and AT-EVD-* (FR-EVD-01…05; Spec §6.6, §8.7; LG-16, LG-17)."""

from __future__ import annotations

import datetime
import io
import zipfile
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import grant
from core import clock
from core.compliance import create_audit
from core.models import Evidence, EvidenceRevision, Perimeter, RequirementAssessment
from library import services
from library.models import Framework, StoredLibrary

pytestmark = pytest.mark.django_db

EVD = "/api/evidences/"
REV = "/api/evidence-revisions/"
TODAY = datetime.date(2027, 3, 10)
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)
HTML = b"<!DOCTYPE html><html><body><script>alert(1)</script></body></html>"
SVG = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
EXE = (
    b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00"
    + b"\x00" * 48
    + b"PE\x00\x00"
    + b"\x00" * 200
)


def _zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a.txt", "hello")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _private_dir(settings: Any, tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    settings.ATTACHMENT_ROOT = tmp_path / "attachments"
    settings.ATTACHMENT_MAX_SIZE_MB = 1
    monkeypatch.setattr(clock, "today", lambda: TODAY)
    return settings.ATTACHMENT_ROOT


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def other(make_domain: Any) -> Any:
    return make_domain("Other")


@pytest.fixture
def evidence(corp: Any) -> Evidence:
    return Evidence.objects.create(name="Policy", folder=corp, ref_id="EVD-1")


def _upload(client: Any, evidence: Evidence, content: bytes | None, name: str = "f.pdf", **extra: Any) -> Any:
    body: dict[str, Any] = {"evidence": str(evidence.pk), **extra}
    if content is not None:
        body["attachment"] = SimpleUploadedFile(name, content, content_type="application/pdf")
    return client.post(REV, body, format="multipart")


# --- LG-16 acceptance table -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("report.pdf", PDF, 201),
        ("evil.pdf", HTML, 400),  # polyglot: the extension says pdf, the bytes say html
        ("logo.svg", SVG, 400),
        ("data.csv", b"id,name\n1,alpha\n2,beta\n", 201),
        ("notes.txt", b"plain notes\n", 201),
        ("sneaky.txt", b"hello <script>alert(1)</script>", 400),
        ("script.exe", EXE, 400),
        # A DOS stub libmagic calls text/plain; refused by its header (UAT-EVD-04, D-16).
        ("tool.pdf", b"MZ" + b"\x90" * 1024, 400),
        ("tool.txt", b"\x7fELF" + b"a" * 64, 400),
        ("shot.png", PNG, 201),
        ("bundle.zip", _zip(), 201),
        ("data.json", b'{"a": [1, 2, 3]}', 201),
        ("empty.pdf", b"", 400),
    ],
)
def test_file_acceptance(name, content, expected, admin_client, evidence):
    resp = _upload(admin_client, evidence, content, name)
    assert resp.status_code == expected, resp.content
    if expected == 400:
        assert "attachment" in resp.json()
        assert EvidenceRevision.objects.count() == 0


def test_size_limit(admin_client, evidence):
    big = _zip() + b"\x00" * (1024 * 1024 + 1)
    resp = _upload(admin_client, evidence, big, "big.zip")
    assert resp.status_code == 400 and resp.json()["attachment"] == ["The file is larger than 1 MB."]


@pytest.mark.parametrize(
    ("link", "expected"),
    [("https://drive.example.test/doc", 201), ("javascript:alert(1)", 400), ("", 400)],
)
def test_link_revisions(link, expected, admin_client, evidence):
    resp = _upload(admin_client, evidence, None, link=link)
    assert resp.status_code == expected, resp.content


# --- FR-EVD-02 versions, immutability, storage ---------------------------------------------------


def test_versions_hash_and_private_storage(admin_client, evidence, _private_dir):
    first = _upload(admin_client, evidence, PDF, "../../etc/Report Q1?.pdf").json()
    second = _upload(admin_client, evidence, None, link="https://x.example.test/v2").json()
    assert (first["version"], second["version"]) == (1, 2)
    assert first["filename"] == "Report Q1.pdf" and first["content_type"] == "application/pdf"
    assert first["size"] == len(PDF) and len(first["hash"]) == 64 and first["has_attachment"] is True
    assert "attachment" not in first  # never a URL
    stored = EvidenceRevision.objects.get(pk=first["id"]).attachment.name
    assert len(stored) == 32 and "." not in stored  # random name, no extension
    assert (_private_dir / stored).read_bytes() == PDF
    assert admin_client.patch(f"{REV}{first['id']}/", {"observation": "x"}, format="json").status_code == 405
    detail = admin_client.get(f"{EVD}{evidence.pk}/").json()
    assert detail["revisions_count"] == 2 and detail["last_revision"]["version"] == 2


def test_delete_removes_file(admin_client, evidence, _private_dir, django_capture_on_commit_callbacks):
    rev = _upload(admin_client, evidence, PDF).json()
    stored = _private_dir / EvidenceRevision.objects.get(pk=rev["id"]).attachment.name
    with django_capture_on_commit_callbacks(execute=True):
        assert admin_client.delete(f"{REV}{rev['id']}/").status_code == 204
    assert not stored.exists()
    second = _upload(admin_client, evidence, PDF).json()
    stored = _private_dir / EvidenceRevision.objects.get(pk=second["id"]).attachment.name
    with django_capture_on_commit_callbacks(execute=True):
        assert admin_client.delete(f"{EVD}{evidence.pk}/").status_code == 204  # cascades to revisions
    assert not stored.exists()


# --- LG-17 download --------------------------------------------------------------------------


def test_download_headers_and_permission(admin_client, evidence, corp, other, make_user, client_for):
    rev = _upload(admin_client, evidence, PDF, "Q1 report.pdf").json()
    resp = admin_client.get(f"{REV}{rev['id']}/attachment/", HTTP_ACCEPT="*/*")
    assert resp.status_code == 200
    assert b"".join(resp.streaming_content) == PDF
    assert resp["Content-Disposition"] == 'attachment; filename="Q1 report.pdf"'
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["Content-Security-Policy"] == "sandbox"
    # Inline is for images only.
    pdf_inline = admin_client.get(f"{REV}{rev['id']}/attachment/?inline=1")
    assert pdf_inline["Content-Disposition"].startswith("attachment;")
    image = _upload(admin_client, evidence, PNG, "shot.png").json()
    inline = admin_client.get(f"{REV}{image['id']}/attachment/?inline=1")
    assert inline["Content-Disposition"] == 'inline; filename="shot.png"'
    assert inline["Content-Security-Policy"] == "sandbox"
    reader = make_user()
    grant(reader, corp, "Reader")
    assert client_for(reader).get(f"{REV}{rev['id']}/attachment/").status_code == 200
    outsider = make_user()
    grant(outsider, other, "Analyst")
    assert client_for(outsider).get(f"{REV}{rev['id']}/attachment/").status_code == 404
    link_only = _upload(admin_client, evidence, None, link="https://x.example.test").json()
    assert admin_client.get(f"{REV}{link_only['id']}/attachment/").status_code == 404


def test_reader_cannot_upload(evidence, corp, make_user, client_for):
    reader = make_user()
    grant(reader, corp, "Reader")
    assert _upload(client_for(reader), evidence, PDF).status_code == 403


def test_upload_needs_a_viewable_evidence(admin_client, evidence, other, make_user, client_for):
    analyst = make_user()
    grant(analyst, other, "Analyst")
    resp = _upload(client_for(analyst), evidence, PDF)
    assert resp.status_code == 400 and resp.json()["evidence"] == ["Object not found or not accessible."]


# --- FR-EVD-01 evidences ---------------------------------------------------------------------


def test_evidence_crud_and_expiry(admin_client, corp, root):
    resp = admin_client.post(EVD, {"name": "Backup report", "folder": str(corp.pk)}, format="json")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["ref_id"] == "EVD-1" and body["status"] == "draft" and body["effective_status"] == "draft"
    dup = admin_client.post(EVD, {"name": "backup REPORT", "folder": str(corp.pk)}, format="json")
    assert dup.status_code == 400 and "name" in dup.json()
    assert admin_client.post(EVD, {"name": "Root", "folder": str(root.pk)}, format="json").status_code == 400
    expired = admin_client.patch(
        f"{EVD}{body['id']}/", {"status": "approved", "expiry_date": "2027-03-09"}, format="json"
    ).json()
    assert (
        expired["status"] == "approved" and expired["effective_status"] == "expired" and expired["is_expired"]
    )
    today = admin_client.patch(f"{EVD}{body['id']}/", {"expiry_date": "2027-03-10"}, format="json").json()
    assert today["effective_status"] == "approved"
    assert admin_client.get(f"{EVD}?expired=true").json()["count"] == 0
    statuses = [c["value"] for c in admin_client.get("/api/evidences/status/").json()]
    assert statuses == ["draft", "missing", "in_review", "approved", "rejected", "expired"]


# --- requirement page: link existing, upload new ----------------------------------------------


@pytest.fixture
def audit(corp: Any) -> Any:
    services.import_library(StoredLibrary.objects.get(urn="urn:demo:risk:library:demo-security-baseline"))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1", "perimeter": perimeter, "framework": Framework.objects.get()})


def _ra(audit: Any) -> RequirementAssessment:
    ra = RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__assessable=True
    ).first()
    assert ra is not None
    return ra


def test_upload_evidence_from_requirement(audit, corp, make_user, client_for, admin_client):
    ra = _ra(audit)
    analyst = make_user()
    grant(analyst, corp, "Analyst")
    url = f"/api/requirement-assessments/{ra.pk}/upload-evidence/"
    resp = client_for(analyst).post(
        url, {"name": "Signed policy", "attachment": SimpleUploadedFile("p.pdf", PDF)}, format="multipart"
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["folder"]["id"] == str(corp.pk) and body["revisions_count"] == 1
    assert list(ra.evidences.values_list("pk", flat=True)) == [Evidence.objects.get().pk]
    bad = client_for(analyst).post(
        url, {"name": "Bad", "attachment": SimpleUploadedFile("x.pdf", HTML)}, format="multipart"
    )
    assert bad.status_code == 400 and Evidence.objects.count() == 1
    assert client_for(analyst).post(url, {"name": "Nothing"}, format="multipart").status_code == 400
    reader = make_user()
    grant(reader, corp, "Reader")
    denied = client_for(reader).post(url, {"name": "R", "link": "https://x.example.test"}, format="multipart")
    assert denied.status_code == 403
    audit.is_locked = True
    audit.save()
    locked = admin_client.post(url, {"name": "L", "link": "https://x.example.test"}, format="multipart")
    assert locked.status_code == 403 and locked.json()["detail"] == "Audit is locked."


def test_link_existing_evidence_and_baseline(audit, corp, other, admin_client):
    ra = _ra(audit)
    mine = Evidence.objects.create(name="Mine", folder=corp)
    resp = admin_client.patch(
        f"/api/requirement-assessments/{ra.pk}/", {"evidences": [str(mine.pk)]}, format="json"
    )
    assert resp.status_code == 200 and resp.json()["evidences"][0]["id"] == str(mine.pk)
    listed = admin_client.get(f"{EVD}?requirement_assessments={ra.pk}").json()["results"]
    assert [e["id"] for e in listed] == [str(mine.pk)]
    second = create_audit(
        {"name": "Q2", "perimeter": audit.perimeter, "framework": audit.framework}, baseline=audit
    )
    copied = RequirementAssessment.objects.get(compliance_assessment=second, requirement=ra.requirement)
    assert list(copied.evidences.all()) == [mine]
