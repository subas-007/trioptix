"""R3-2: the auditor pre-read (docs/14 exit gate)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import grant
from core import evidence as evidence_service
from core import files
from core.compliance import create_audit
from core.models import AuditShare, AuditShareAccess, Evidence, Perimeter, RequirementAssessment
from library import services
from library.models import Framework, StoredLibrary
from notifications.models import Notification

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


@pytest.fixture(autouse=True)
def _private_dir(settings: Any, tmp_path: Any) -> None:
    settings.ATTACHMENT_ROOT = tmp_path / "attachments"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def audit(corp: Any) -> Any:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1 audit", "perimeter": perimeter, "framework": Framework.objects.get()})


@pytest.fixture
def analyst(make_user: Any, corp: Any, client_for: Any) -> tuple[Any, APIClient]:
    user = make_user()
    grant(user, corp, "Analyst")
    return user, client_for(user)


def _file(evidence: Evidence, content: bytes = PDF, name: str = "proof.pdf") -> Any:
    upload = SimpleUploadedFile(name, content, content_type="application/pdf")
    return evidence_service.add_revision(
        evidence, upload=upload, checked=files.check_upload(upload), observation=""
    )


def _share(client: APIClient, audit: Any, **extra: Any) -> tuple[str, dict[str, Any]]:
    resp = client.post("/api/audit-shares/", {"compliance_assessment": str(audit.pk), **extra}, format="json")
    assert resp.status_code == 201, resp.content
    return str(resp.json()["link"].rsplit("/", 1)[-1]), resp.json()["share"]


def _open(token: str) -> Any:
    return APIClient().post("/api/audit-share/", {"token": token}, format="json")


def test_pre_read_shows_what_the_audit_page_shows(
    analyst: Any, audit: Any, corp: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user, client = analyst
    items = list(
        RequirementAssessment.objects.filter(
            compliance_assessment=audit, requirement__assessable=True
        ).order_by("requirement__order_id")
    )
    items[0].result, items[0].observation = "compliant", "MFA on every admin account."
    items[0].save()
    items[1].result = "non_compliant"
    items[1].save()
    token, share = _share(client, audit, recipient_name="Ext Auditor")
    assert AuditShare.objects.get().token_digest != token

    with django_capture_on_commit_callbacks(execute=True):
        body = _open(token)
    assert body.status_code == 200
    data = body.json()
    assert data["metrics"] == client.get(f"/api/compliance-assessments/{audit.pk}/metrics/").json()
    assert data["audit"]["name"] == "Q1 audit" and data["include_evidence"] is False
    first = data["requirements"][0]
    assert first["result"] == "compliant" and first["observation"] == "MFA on every admin account."
    assert len(data["requirements"]) == sum(1 for ra in items if ra.selected)
    assert sum(s["total"] for s in data["sections"]) == len(data["requirements"])

    # Logged, and the sharer is told once.
    with django_capture_on_commit_callbacks(execute=True):
        _open(token)
    assert AuditShareAccess.objects.filter(share_id=share["id"], kind="view").count() == 2
    assert Notification.objects.filter(user=user, kind="audit_share.opened").count() == 1
    log = client.get(f"/api/audit-shares/{share['id']}/accesses/").json()
    assert [a["kind"] for a in log] == ["view", "view"]


def test_evidence_downloads_only_when_included_and_only_the_audits(
    analyst: Any, audit: Any, corp: Any
) -> None:
    _, client = analyst
    ra = RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__assessable=True
    ).first()
    shown = Evidence.objects.create(name="MFA report", folder=corp)
    ra.evidences.add(shown)
    old = _file(shown, PDF + b"%old")
    latest = _file(shown)
    other = _file(Evidence.objects.create(name="Unrelated", folder=corp))

    closed, _ = _share(client, audit)
    files_off = _open(closed).json()["requirements"]
    assert all(e["file"] is None for r in files_off for e in r["evidences"])
    resp = APIClient().post(
        "/api/audit-share/file/", {"token": closed, "file": str(latest.pk)}, format="json"
    )
    assert resp.status_code == 404

    token, share = _share(client, audit, include_evidence=True)
    listed = [e for r in _open(token).json()["requirements"] for e in r["evidences"]]
    assert listed == [
        {"name": "MFA report", "file": {"id": str(latest.pk), "filename": "proof.pdf", "size": latest.size}}
    ]
    got = APIClient().post("/api/audit-share/file/", {"token": token, "file": str(latest.pk)}, format="json")
    assert got.status_code == 200 and got["Content-Disposition"].startswith("attachment")
    for wrong in (old, other):
        bad = APIClient().post(
            "/api/audit-share/file/", {"token": token, "file": str(wrong.pk)}, format="json"
        )
        assert bad.status_code == 404
    assert AuditShareAccess.objects.filter(share_id=share["id"], kind="download").count() == 1


def test_expired_and_revoked_shares_answer_404(analyst: Any, audit: Any) -> None:
    _, client = analyst
    token, share = _share(client, audit)
    other, _ = _share(client, audit)
    assert client.post(f"/api/audit-shares/{share['id']}/revoke/").status_code == 200
    AuditShare.objects.exclude(pk=share["id"]).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert _open(token).status_code == 404 and _open(other).status_code == 404
    assert not AuditShareAccess.objects.exists()


def test_only_who_may_change_the_audit_shares_it(
    audit: Any, corp: Any, make_user: Any, client_for: Any, make_domain: Any
) -> None:
    reader = make_user()
    grant(reader, corp, "Reader")
    resp = client_for(reader).post(
        "/api/audit-shares/", {"compliance_assessment": str(audit.pk)}, format="json"
    )
    assert resp.status_code == 403
    outsider = make_user()
    grant(outsider, make_domain("Other"), "Analyst")
    resp = client_for(outsider).post(
        "/api/audit-shares/", {"compliance_assessment": str(audit.pk)}, format="json"
    )
    assert resp.status_code == 400
