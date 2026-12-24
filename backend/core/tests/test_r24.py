"""R2-4 compliance: questions and computed results, reviews, XLSX/PDF export, campaigns."""

from __future__ import annotations

import io
from typing import Any

import pytest

from conftest import grant
from core import questions as qa
from core.compliance import create_audit, metrics
from core.models import (
    Campaign,
    ComplianceAssessment,
    ComplianceAssessmentReview,
    Perimeter,
    RequirementAssessment,
)
from library import services
from library.models import Framework, StoredLibrary

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"

MFA = {
    "id": "mfa",
    "text": "Is MFA enforced?",
    "type": "single",
    "choices": [
        {"id": "yes", "label": "Yes", "result": "compliant", "score": 3},
        {"id": "partly", "label": "For admins", "result": "partially_compliant", "score": 1},
        {"id": "no", "label": "No", "result": "non_compliant", "score": 0},
        {"id": "na", "label": "No accounts", "result": "not_applicable"},
    ],
}
LOGS = {
    "id": "logs",
    "text": "Which logs are kept?",
    "type": "multiple",
    "choices": [
        {"id": "auth", "label": "Sign-ins", "result": "compliant", "score": 1},
        {"id": "admin", "label": "Admin actions", "result": "compliant", "score": 1},
        {"id": "none", "label": "None", "result": "non_compliant"},
    ],
}
NOTE = {"id": "note", "text": "Anything else?", "type": "text"}
QUESTIONS = [MFA, LOGS, NOTE]


# --- computed result and score (fixtures) --------------------------------------------------------


@pytest.mark.parametrize(
    ("answers", "result", "score"),
    [
        ({}, "not_assessed", None),
        ({"mfa": "yes"}, "not_assessed", None),  # a result-bearing question is still open
        ({"mfa": "yes", "logs": ["auth", "admin"]}, "compliant", 5),
        ({"mfa": "yes", "logs": ["auth"], "note": "ok"}, "compliant", 4),
        ({"mfa": "partly", "logs": ["auth"]}, "partially_compliant", 2),
        ({"mfa": "no", "logs": ["none"]}, "non_compliant", 0),
        ({"mfa": "yes", "logs": ["none"]}, "partially_compliant", 3),
        ({"mfa": "na", "logs": ["auth"]}, "compliant", 1),
        ({"mfa": "no", "logs": ["auth", "none"]}, "partially_compliant", 1),
    ],
)
def test_compute_fixtures(answers: dict[str, Any], result: str, score: int | None) -> None:
    assert qa.compute(QUESTIONS, answers, 0, 100) == (result, score)


def test_compute_all_not_applicable_and_score_bounds() -> None:
    only_na = [{**MFA, "choices": [c for c in MFA["choices"] if c["id"] in ("na", "no")]}]
    assert qa.compute(only_na, {"mfa": "na"}, 0, 100) == ("not_applicable", 0)
    assert qa.compute(QUESTIONS, {"mfa": "yes", "logs": ["auth", "admin"]}, 0, 4) == ("compliant", 4)
    assert qa.compute([NOTE], {"note": "x"}, 0, 100) == (None, None)  # nothing computes


def test_validate_questions_and_answers() -> None:
    assert qa.validate_questions(QUESTIONS)[0]["choices"][0] == MFA["choices"][0]
    with pytest.raises(qa.QuestionError) as err:
        qa.validate_questions([{"id": "a b", "text": "", "type": "radio"}])
    assert len(err.value.messages) == 3
    with pytest.raises(qa.QuestionError):
        qa.validate_questions([MFA, MFA])  # the id twice
    with pytest.raises(qa.QuestionError):
        qa.validate_questions([MFA], taken={"mfa"})
    with pytest.raises(qa.QuestionError):
        qa.validate_questions([{**MFA, "choices": MFA["choices"][:1]}])  # one choice
    assert qa.validate_answers(QUESTIONS, {"mfa": "", "logs": ["admin", "auth"]}) == {
        "logs": ["auth", "admin"]
    }
    for bad in ({"mfa": "maybe"}, {"logs": "auth"}, {"x": "1"}, {"note": 3}):
        with pytest.raises(qa.QuestionError):
            qa.validate_answers(QUESTIONS, bad)
    assert (
        qa.describe(QUESTIONS, {"mfa": "yes", "note": "fine"}) == "Is MFA enforced? Yes; Anything else? fine"
    )


def test_library_questions_checked_on_import() -> None:
    from library.services import LibraryError, _questions

    assert _questions({"urn": "u", "questions": [MFA]}) == [MFA]
    assert _questions({"urn": "u"}) is None
    with pytest.raises(LibraryError) as err:
        _questions({"urn": "urn:x", "questions": [{"id": "q", "text": "?", "type": "single"}]})
    assert err.value.errors[0].startswith("urn:x: ")


# --- the API ----------------------------------------------------------------------------------------

pytestmark = pytest.mark.django_db


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def framework(db: Any) -> Framework:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    return Framework.objects.get()


@pytest.fixture
def audit(corp: Any, framework: Framework) -> ComplianceAssessment:
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1 audit", "perimeter": perimeter, "framework": framework})


def _first(audit: ComplianceAssessment) -> RequirementAssessment:
    return (
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)
        .select_related("requirement")
        .order_by("requirement__order_id")
        .first()
    )


def _url(ra: RequirementAssessment) -> str:
    return f"/api/requirement-assessments/{ra.pk}/"


def test_library_questions_compute_on_answer(admin_client, audit):
    ra = _first(audit)
    node = ra.requirement
    node.questions = [MFA]
    node.save()
    body = admin_client.get(_url(ra)).json()
    assert body["questions"] == [MFA] and body["computed"] == {"result": True, "score": True}
    resp = admin_client.patch(_url(ra), {"answers": {"mfa": "partly"}}, format="json")
    assert resp.status_code == 200, resp.content
    got = resp.json()
    assert (got["result"], got["score"], got["is_scored"]) == ("partially_compliant", 1, True)
    # The result and score are the answers': a different value by hand is refused.
    assert admin_client.patch(_url(ra), {"result": "compliant"}, format="json").status_code == 400
    assert admin_client.patch(_url(ra), {"score": 9}, format="json").status_code == 400
    assert admin_client.patch(_url(ra), {"answers": {"mfa": "maybe"}}, format="json").status_code == 400
    # Clearing the answer brings the result back to not assessed.
    got = admin_client.patch(_url(ra), {"answers": {}}, format="json").json()
    assert (got["result"], got["score"], got["is_scored"]) == ("not_assessed", None, False)


def test_local_questions_and_assignee_limits(admin_client, audit, corp, make_user, client_for):
    ra = _first(audit)
    resp = admin_client.patch(_url(ra), {"local_questions": [LOGS, NOTE]}, format="json")
    assert resp.status_code == 200, resp.content
    got = admin_client.patch(_url(ra), {"answers": {"logs": ["auth"], "note": "ok"}}, format="json").json()
    assert got["result"] == "compliant" and got["score"] == 1
    # Removing a question drops its answer and recomputes.
    got = admin_client.patch(_url(ra), {"local_questions": [NOTE]}, format="json").json()
    assert got["answers"] == {"note": "ok"} and got["computed"] == {"result": False, "score": False}
    bad = admin_client.patch(_url(ra), {"local_questions": [{"id": "x", "type": "single"}]}, format="json")
    assert bad.status_code == 400 and "local_questions" in bad.json()
    # An assignee answers but cannot change the questions.
    from core.models import RequirementAssignment

    auditee = make_user()
    grant(auditee, corp, "Auditee")
    assignment = RequirementAssignment.objects.create(
        compliance_assessment=audit, folder=corp, status=RequirementAssignment.Status.IN_PROGRESS
    )
    assignment.assignees.add(auditee)
    assignment.requirement_assessments.add(ra)
    client = client_for(auditee)
    assert client.patch(_url(ra), {"answers": {"note": "done"}}, format="json").status_code == 200
    assert client.patch(_url(ra), {"local_questions": []}, format="json").status_code == 403


# --- reviews ------------------------------------------------------------------------------------------


def _assess_all(audit: ComplianceAssessment) -> None:
    RequirementAssessment.objects.filter(compliance_assessment=audit).update(result="compliant")


def test_review_round_gates_done(admin_client, audit, corp, make_user, client_for):
    reviewer = make_user()
    grant(reviewer, corp, "Approver")
    audit.reviewers.add(reviewer)
    _assess_all(audit)
    url = f"/api/compliance-assessments/{audit.pk}/"
    assert admin_client.patch(url, {"status": "in_review"}, format="json").status_code == 200
    review = ComplianceAssessmentReview.objects.get(compliance_assessment=audit)
    assert review.state == "submitted" and review.reviewer == reviewer
    blocked = admin_client.patch(url, {"status": "done", "force": True}, format="json")
    assert blocked.status_code == 400 and reviewer.email in blocked.json()["status"][0]
    # Someone else cannot decide; the reviewer must say what to change.
    rurl = f"/api/compliance-assessment-reviews/{review.pk}/"
    assert admin_client.post(rurl + "validate/", {}, format="json").status_code == 403
    them = client_for(reviewer)
    detail = them.get(rurl).json()
    assert detail["permissions"]["actions"] == ["validate", "request_changes"]
    assert them.post(rurl + "request-changes/", {}, format="json").status_code == 400
    got = them.post(rurl + "request-changes/", {"observation": "Add evidence for 1.1"}, format="json")
    assert got.status_code == 200 and got.json()["state"] == "changes_requested"
    # Fixing a requirement makes the review out of date; the next round asks again.
    ra = _first(audit)
    assert admin_client.patch(_url(ra), {"observation": "Evidence added"}, format="json").status_code == 200
    review.refresh_from_db()
    assert review.state == "deprecated"
    admin_client.patch(url, {"status": "in_progress"}, format="json")
    admin_client.patch(url, {"status": "in_review"}, format="json")
    fresh = ComplianceAssessmentReview.objects.get(compliance_assessment=audit, state="submitted")
    assert (
        them.post(f"/api/compliance-assessment-reviews/{fresh.pk}/validate/", {}, format="json").status_code
        == 200
    )
    assert (
        them.post(f"/api/compliance-assessment-reviews/{fresh.pk}/validate/", {}, format="json").status_code
        == 409
    )
    # Other edits in the same request as done void the validation.
    both = admin_client.patch(url, {"status": "done", "observation": "x"}, format="json")
    assert both.status_code == 400
    assert admin_client.patch(url, {"status": "done"}, format="json").status_code == 200


def test_no_reviewers_no_gate_and_reviews_are_read_only(admin_client, audit):
    _assess_all(audit)
    url = f"/api/compliance-assessments/{audit.pk}/"
    assert admin_client.patch(url, {"status": "done"}, format="json").status_code == 200
    resp = admin_client.post(
        "/api/compliance-assessment-reviews/", {"compliance_assessment": str(audit.pk)}, format="json"
    )
    assert resp.status_code in (403, 405)


# --- export -------------------------------------------------------------------------------------------


def test_xlsx_and_pdf_hold_the_screen_figures(admin_client, audit):
    from openpyxl import load_workbook

    items = list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)
        .select_related("requirement")
        .order_by("requirement__order_id")
    )
    items[0].result, items[0].is_scored, items[0].score = "compliant", True, 3
    items[0].save()
    items[1].result = "non_compliant"
    items[1].save()
    figures = metrics(audit)
    resp = admin_client.get(f"/api/compliance-assessments/{audit.pk}/export/xlsx/")
    assert resp.status_code == 200
    assert resp["Content-Disposition"].endswith('.xlsx"')
    book = load_workbook(io.BytesIO(resp.content))
    summary = {row[0].value: row[1].value for row in book["Summary"].iter_rows()}
    assert summary["Progress"] == f"{figures['progress']}%"
    assert summary["Compliance"] == f"{figures['compliance_percentage']}%"
    assert summary["Result: Compliant"] == "1" and summary["Result: Non compliant"] == "1"
    req = list(book["Requirements"].iter_rows(values_only=True))
    assert len(req) - 1 == len(items)
    assert req[1][0] == items[0].requirement.ref_id and req[1][3] == "Compliant" and req[1][5] == 3
    pdf = admin_client.get(f"/api/compliance-assessments/{audit.pk}/export/pdf/")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")


# --- campaigns ----------------------------------------------------------------------------------------


def test_campaign_creates_audits_and_sums_progress(admin_client, corp, framework, make_domain):
    sub = make_domain("Branch", parent=corp)
    a = Perimeter.objects.create(name="HQ", folder=corp)
    b = Perimeter.objects.create(name="Plant", folder=sub)
    resp = admin_client.post(
        "/api/campaigns/",
        {
            "name": "ISO 2027",
            "folder": str(corp.pk),
            "framework": str(framework.pk),
            "perimeters": [str(a.pk), str(b.pk)],
            "due_date": "2099-06-30",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["audits_count"] == 2 and body["progress"] == 0
    campaign = Campaign.objects.get()
    audits = list(campaign.audits.order_by("perimeter__name"))
    assert [x.perimeter for x in audits] == [a, b] and all(str(x.due_date) == "2099-06-30" for x in audits)
    assert audits[1].folder == sub
    # Progress over all audits together: assess every requirement of the first one.
    RequirementAssessment.objects.filter(compliance_assessment=audits[0]).update(result="compliant")
    m0, m1 = metrics(audits[0]), metrics(audits[1])
    total = m0["assessable_count"] + m1["assessable_count"]
    expected = round(100 * m0["assessable_count"] / total)
    got = admin_client.get(f"/api/campaigns/{campaign.pk}/").json()
    assert got["progress"] == expected
    listed = admin_client.get(f"/api/compliance-assessments/?campaign={campaign.pk}").json()
    assert listed["count"] == 2
    # Dates follow; a removed perimeter keeps its audit, detached; an added one gets an audit.
    c = Perimeter.objects.create(name="Shop", folder=corp)
    url = f"/api/campaigns/{campaign.pk}/"
    upd = admin_client.patch(url, {"perimeters": [str(a.pk), str(c.pk)], "eta": "2099-05-01"}, format="json")
    assert upd.status_code == 200, upd.content
    assert upd.json()["audits_count"] == 2
    assert ComplianceAssessment.objects.get(perimeter=b).campaign is None
    assert {str(x.eta) for x in campaign.audits.all()} == {"2099-05-01"}
    assert admin_client.patch(url, {"framework": str(framework.pk)}, format="json").status_code == 200


def test_campaign_rules(admin_client, corp, framework, make_domain, make_user, client_for):
    other = make_domain("Other")
    outside = Perimeter.objects.create(name="Away", folder=other)
    data = {
        "name": "C",
        "folder": str(corp.pk),
        "framework": str(framework.pk),
        "perimeters": [str(outside.pk)],
    }
    resp = admin_client.post("/api/campaigns/", data, format="json")
    assert resp.status_code == 400 and "perimeters" in resp.json()
    data["perimeters"] = []
    assert admin_client.post("/api/campaigns/", data, format="json").status_code == 400
    inside = Perimeter.objects.create(name="In", folder=corp)
    create_audit({"name": "C", "perimeter": inside, "framework": framework})
    data["perimeters"] = [str(inside.pk)]
    clash = admin_client.post("/api/campaigns/", data, format="json")
    assert clash.status_code == 400 and "already has an audit" in clash.json()["perimeters"][0]
    reader = make_user()
    grant(reader, corp, "Reader")
    data["name"] = "D"
    assert client_for(reader).post("/api/campaigns/", data, format="json").status_code == 403
