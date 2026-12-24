"""R3-2: quick forms sent by link, and the third-party portal (docs/14 exit gate)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import grant
from notifications.models import Notification
from questionnaires.models import QuestionnaireFile, QuestionnaireRequest
from vendors.models import Vendor, VendorReview

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
QUESTIONS = [
    {
        "id": "mfa",
        "text": "Is MFA enforced?",
        "type": "single",
        "choices": [
            {"id": "yes", "label": "Yes", "result": "compliant", "score": 5},
            {"id": "no", "label": "No", "result": "non_compliant", "score": 0},
        ],
    },
    {
        "id": "certs",
        "text": "Which certifications?",
        "type": "multiple",
        "choices": [
            {"id": "iso", "label": "ISO 27001", "score": 3},
            {"id": "soc2", "label": "SOC 2", "score": 2},
        ],
    },
    {"id": "notes", "text": "Anything else?", "type": "text"},
]


@pytest.fixture(autouse=True)
def _private_dir(settings: Any, tmp_path: Any) -> None:
    settings.ATTACHMENT_ROOT = tmp_path / "attachments"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def analyst(make_user: Any, corp: Any, client_for: Any) -> tuple[Any, APIClient]:
    user = make_user()
    grant(user, corp, "Analyst")
    return user, client_for(user)


@pytest.fixture
def form(analyst: Any, corp: Any) -> dict[str, Any]:
    _, client = analyst
    resp = client.post(
        "/api/questionnaires/",
        {
            "name": "Supplier security",
            "folder": str(corp.pk),
            "intro": "Ten minutes.",
            "questions": QUESTIONS,
        },
        format="json",
    )
    assert resp.status_code == 201, resp.content
    return dict(resp.json())


def _send(client: APIClient, form: dict[str, Any], **extra: Any) -> tuple[str, dict[str, Any]]:
    resp = client.post("/api/questionnaire-requests/", {"questionnaire": form["id"], **extra}, format="json")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    return str(body["link"].rsplit("/", 1)[-1]), body["request"]


def _public(path: str, body: dict[str, Any], **kw: Any) -> Any:
    return APIClient().post(f"/api/questionnaire-link/{path}", body, **({"format": "json"} | kw))


def test_questions_are_checked(analyst: Any, corp: Any) -> None:
    _, client = analyst
    bad = [{"id": "x", "text": "?", "type": "single", "choices": []}]
    resp = client.post(
        "/api/questionnaires/", {"name": "Bad", "folder": str(corp.pk), "questions": bad}, format="json"
    )
    assert resp.status_code == 400 and "questions" in resp.json()


def test_a_link_opens_only_its_own_form_and_submits(
    analyst: Any, form: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user, client = analyst
    token, request = _send(client, form, recipient_name="Pat", days=5)
    _send(client, form, recipient_name="Someone else")
    assert (
        request["link_state"] == "open"
        and QuestionnaireRequest.objects.get(pk=request["id"]).token_digest != token
    )

    opened = _public("", {"token": token})
    assert opened.status_code == 200
    assert opened.json()["recipient_name"] == "Pat" and opened.json()["editable"] is True
    assert [q["id"] for q in opened.json()["questions"]] == ["mfa", "certs", "notes"]

    # A draft keeps partial answers; submitting needs every question with choices.
    draft = _public("save/", {"token": token, "answers": {"mfa": "yes"}})
    assert draft.status_code == 200 and draft.json()["status"] == "draft"
    early = _public(
        "save/", {"token": token, "answers": {"mfa": "yes"}, "submit": True, "submitted_by": "Pat"}
    )
    assert early.status_code == 400 and "certs" in str(early.json())
    assert _public("save/", {"token": token, "answers": {"mfa": "maybe"}}).status_code == 400

    with django_capture_on_commit_callbacks(execute=True):
        done = _public(
            "save/",
            {
                "token": token,
                "answers": {"mfa": "yes", "certs": ["iso", "soc2"]},
                "submit": True,
                "submitted_by": "Pat",
            },
        )
    assert done.status_code == 200 and done.json()["editable"] is False
    saved = QuestionnaireRequest.objects.get(pk=request["id"])
    assert (saved.status, saved.result, saved.score, saved.submitted_by) == (
        "submitted",
        "compliant",
        10,
        "Pat",
    )
    assert Notification.objects.filter(user=user, kind="questionnaire.submitted").exists()

    # Submitted answers are read-only through the link, and still shown.
    again = _public("save/", {"token": token, "answers": {"mfa": "no"}})
    assert again.status_code == 400
    assert _public("", {"token": token}).json()["answers"]["mfa"] == "yes"
    assert _public("", {"token": "not-a-token"}).status_code == 404


def test_send_back_reopens_the_same_link(analyst: Any, form: Any) -> None:
    _, client = analyst
    token, request = _send(client, form)
    answers = {"mfa": "no", "certs": ["iso"]}
    _public("save/", {"token": token, "answers": answers, "submit": True, "submitted_by": "Pat"})
    assert (
        client.post(f"/api/questionnaire-requests/{request['id']}/send-back/", {}, format="json").status_code
        == 400
    )
    back = client.post(
        f"/api/questionnaire-requests/{request['id']}/send-back/", {"note": "Say why not MFA."}, format="json"
    )
    assert back.status_code == 200 and back.json()["status"] == "returned"
    opened = _public("", {"token": token}).json()
    assert opened["editable"] is True and opened["return_note"] == "Say why not MFA."
    answers["mfa"] = "yes"
    resubmitted = _public(
        "save/", {"token": token, "answers": answers, "submit": True, "submitted_by": "Pat"}
    )
    assert resubmitted.status_code == 200 and QuestionnaireRequest.objects.get().result == "compliant"


def test_expired_and_revoked_links_answer_404(analyst: Any, form: Any) -> None:
    _, client = analyst
    token, request = _send(client, form)
    other, _ = _send(client, form)
    assert client.post(f"/api/questionnaire-requests/{request['id']}/revoke/").status_code == 200
    QuestionnaireRequest.objects.exclude(pk=request["id"]).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    for t in (token, other):
        assert _public("", {"token": t}).status_code == 404
        assert _public("save/", {"token": t, "answers": {}}).status_code == 404


def test_files_attach_while_editable_and_download_for_the_sender(
    analyst: Any, form: Any, make_user: Any, client_for: Any
) -> None:
    _, client = analyst
    token, request = _send(client, form)
    up = APIClient().post(
        "/api/questionnaire-link/upload/",
        {"token": token, "attachment": SimpleUploadedFile("soc2.pdf", PDF, content_type="application/pdf")},
        format="multipart",
    )
    assert up.status_code == 201, up.content
    file_id = up.json()["files"][0]["id"]
    html = APIClient().post(
        "/api/questionnaire-link/upload/",
        {
            "token": token,
            "attachment": SimpleUploadedFile("x.html", b"<html><script>1</script>", content_type="text/html"),
        },
        format="multipart",
    )
    assert html.status_code == 400

    got = client.get(f"/api/questionnaire-requests/{request['id']}/files/{file_id}/")
    assert got.status_code == 200 and b"".join(got.streaming_content).startswith(b"%PDF")
    assert got["Content-Security-Policy"] == "sandbox"
    stranger = client_for(make_user())
    assert stranger.get(f"/api/questionnaire-requests/{request['id']}/files/{file_id}/").status_code == 404

    removed = _public("remove-file/", {"token": token, "file": file_id})
    assert removed.status_code == 200 and removed.json()["files"] == []
    assert not QuestionnaireFile.objects.exists()


def test_vendor_review_portal_moves_the_review(analyst: Any, corp: Any, form: Any) -> None:
    _, client = analyst
    vendor = Vendor.objects.create(name="Acme Hosting", folder=corp, contact_email="security@acme.test")
    review = VendorReview.objects.create(name="2027 review", vendor=vendor, folder=corp)
    token, request = _send(client, form, vendor_review=str(review.pk))
    assert request["recipient_email"] == "security@acme.test" and request["title"].endswith("Acme Hosting")
    review.refresh_from_db()
    assert review.status == "questionnaire_sent"
    _public(
        "save/",
        {"token": token, "answers": {"mfa": "no", "certs": []}, "submit": True, "submitted_by": "Acme"},
    )
    # A multiple-choice question answered with nothing is unanswered: submit refused.
    review.refresh_from_db()
    assert review.status == "questionnaire_sent"
    _public(
        "save/",
        {"token": token, "answers": {"mfa": "no", "certs": ["iso"]}, "submit": True, "submitted_by": "Acme"},
    )
    review.refresh_from_db()
    assert review.status == "under_review"
    listed = client.get(f"/api/questionnaire-requests/?vendor_review={review.pk}").json()["results"]
    assert [r["result"] for r in listed] == ["non_compliant"]


def test_rights_follow_the_domain(
    form: Any, make_user: Any, client_for: Any, make_domain: Any, corp: Any
) -> None:
    reader = make_user()
    grant(reader, corp, "Reader")
    client = client_for(reader)
    assert client.get(f"/api/questionnaires/{form['id']}/").status_code == 200
    assert (
        client.post("/api/questionnaire-requests/", {"questionnaire": form["id"]}, format="json").status_code
        == 403
    )
    elsewhere = make_user()
    grant(elsewhere, make_domain("Other"), "Analyst")
    other = client_for(elsewhere)
    assert other.get(f"/api/questionnaires/{form['id']}/").status_code == 404
    resp = other.post("/api/questionnaire-requests/", {"questionnaire": form["id"]}, format="json")
    assert resp.status_code == 400  # the questionnaire is not one they can see
