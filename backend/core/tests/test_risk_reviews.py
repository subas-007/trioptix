"""P1-1 (Spec §6.9): risk assessment reviews, with the same rules as audit reviews (R2-4)."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from core.models import Perimeter, RiskAssessment, RiskAssessmentReview, RiskScenario
from library import services
from library.models import RiskMatrix, StoredLibrary
from notifications.models import Notification

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
RA_URL = "/api/risk-assessments/"
RS_URL = "/api/risk-scenarios/"
RV_URL = "/api/risk-assessment-reviews/"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def assessment(admin_client: Any, root: Any, corp: Any) -> RiskAssessment:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    response = admin_client.post(
        RA_URL,
        {
            "name": "Risks 2027",
            "perimeter": str(perimeter.pk),
            "risk_matrix": str(RiskMatrix.objects.get().pk),
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    return RiskAssessment.objects.get(pk=response.json()["id"])


@pytest.fixture
def reviewer(make_user: Any, corp: Any, assessment: RiskAssessment) -> Any:
    user = make_user()
    grant(user, corp, "Approver")
    assessment.reviewers.add(user)
    return user


def _url(assessment: RiskAssessment) -> str:
    return f"{RA_URL}{assessment.pk}/"


def _into_review(client: Any, assessment: RiskAssessment, capture: Any = None) -> RiskAssessmentReview:
    if capture is None:
        assert client.patch(_url(assessment), {"status": "in_review"}, format="json").status_code == 200
    else:
        with capture(execute=True):
            assert client.patch(_url(assessment), {"status": "in_review"}, format="json").status_code == 200
    return RiskAssessmentReview.objects.get(risk_assessment=assessment, state="submitted")


def test_review_round_gates_done(
    admin_client, assessment, reviewer, client_for, django_capture_on_commit_callbacks
):
    review = _into_review(admin_client, assessment, django_capture_on_commit_callbacks)
    assert review.reviewer == reviewer
    assert Notification.objects.filter(user=reviewer, kind="risk_assessment.review_requested").exists()

    blocked = admin_client.patch(_url(assessment), {"status": "done"}, format="json")
    assert blocked.status_code == 400
    assert reviewer.email in blocked.json()["status"][0]
    assert "risk assessment" in blocked.json()["status"][0]

    # Only the reviewer decides, and a request for changes says what.
    rurl = f"{RV_URL}{review.pk}/"
    assert admin_client.post(rurl + "validate/", {}, format="json").status_code == 403
    them = client_for(reviewer)
    assert them.get(rurl).json()["permissions"]["actions"] == ["validate", "request_changes"]
    assert them.post(rurl + "request-changes/", {}, format="json").status_code == 400
    got = them.post(rurl + "request-changes/", {"observation": "Rate the residual risk"}, format="json")
    assert got.status_code == 200 and got.json()["state"] == "changes_requested"

    # The next round asks again; once validated, done goes through, and a second verdict conflicts.
    admin_client.patch(_url(assessment), {"status": "in_progress"}, format="json")
    fresh = _into_review(admin_client, assessment)
    assert fresh.pk == review.pk  # the live review waits again
    assert them.post(f"{RV_URL}{fresh.pk}/validate/", {}, format="json").status_code == 200
    assert them.post(f"{RV_URL}{fresh.pk}/validate/", {}, format="json").status_code == 409
    # Other edits in the same request as done void the validation.
    both = admin_client.patch(_url(assessment), {"status": "done", "observation": "x"}, format="json")
    assert both.status_code == 400
    assert admin_client.patch(_url(assessment), {"status": "done"}, format="json").status_code == 200


def test_validation_tells_the_authors(
    admin_client, assessment, reviewer, make_user, client_for, django_capture_on_commit_callbacks
):
    author = make_user()
    assessment.authors.add(author)
    review = _into_review(admin_client, assessment)
    with django_capture_on_commit_callbacks(execute=True):
        client_for(reviewer).post(f"{RV_URL}{review.pk}/validate/", {}, format="json")
    assert Notification.objects.filter(user=author, kind="risk_assessment.review_decided").exists()


def test_a_validation_survives_a_new_round(admin_client, assessment, reviewer, client_for):
    review = _into_review(admin_client, assessment)
    client_for(reviewer).post(f"{RV_URL}{review.pk}/validate/", {}, format="json")
    admin_client.patch(_url(assessment), {"status": "in_progress"}, format="json")
    admin_client.patch(_url(assessment), {"status": "in_review"}, format="json")
    review.refresh_from_db()
    assert review.state == "validated"


def _scenario(admin_client: Any, assessment: RiskAssessment) -> RiskScenario:
    response = admin_client.post(
        RS_URL, {"name": "Ransomware", "risk_assessment": str(assessment.pk)}, format="json"
    )
    assert response.status_code == 201, response.content
    return RiskScenario.objects.get(pk=response.json()["id"])


FAIR = {
    "current": {
        "lef": {"min": 0.1, "likely": 0.5, "max": 2},
        "primary_loss": {"min": 1, "likely": 5, "max": 20},
    }
}


@pytest.mark.parametrize(
    "change",
    ["assessment", "create", "update", "delete", "fair", "fair-delete", "control"],
)
def test_changes_make_the_reviews_out_of_date(admin_client, assessment, reviewer, change):
    scenario = _scenario(admin_client, assessment)
    review = _into_review(admin_client, assessment)
    surl = f"{RS_URL}{scenario.pk}/"
    response: Any
    if change == "assessment":
        response = admin_client.patch(_url(assessment), {"description": "Scope widened"}, format="json")
    elif change == "create":
        response = admin_client.post(
            RS_URL, {"name": "Phishing", "risk_assessment": str(assessment.pk)}, format="json"
        )
    elif change == "update":
        response = admin_client.patch(surl, {"description": "More detail"}, format="json")
    elif change == "delete":
        response = admin_client.delete(surl)
    elif change == "fair":
        response = admin_client.put(surl + "fair/", FAIR, format="json")
    elif change == "fair-delete":
        response = admin_client.delete(surl + "fair/")
    else:
        response = admin_client.post(surl + "create-applied-control/", {"name": "Backups"}, format="json")
    assert response.status_code < 300, response.content
    review.refresh_from_db()
    assert review.state == "deprecated"


def test_a_refused_change_keeps_the_reviews(admin_client, assessment, reviewer):
    scenario = _scenario(admin_client, assessment)
    review = _into_review(admin_client, assessment)
    bad = admin_client.put(f"{RS_URL}{scenario.pk}/fair/", {"current": {}}, format="json")
    assert bad.status_code == 400
    review.refresh_from_db()
    assert review.state == "submitted"


def test_no_reviewers_no_gate_and_reviews_are_read_only(admin_client, assessment):
    assert admin_client.patch(_url(assessment), {"status": "done"}, format="json").status_code == 200
    created = admin_client.post(RV_URL, {"risk_assessment": str(assessment.pk)}, format="json")
    assert created.status_code in (403, 405)


def test_reviews_follow_the_assessment_scope(
    admin_client, assessment, reviewer, make_user, make_domain, client_for
):
    review = _into_review(admin_client, assessment)
    outsider = make_user()
    grant(outsider, make_domain("Elsewhere"), "Reader")
    seen = client_for(outsider).get(RV_URL, {"risk_assessment": str(assessment.pk)}).json()
    assert seen["count"] == 0
    assert client_for(outsider).get(f"{RV_URL}{review.pk}/").status_code == 404
    reader = make_user()
    grant(reader, assessment.folder, "Reader")
    listed = client_for(reader).get(RV_URL, {"risk_assessment": str(assessment.pk)}).json()
    assert [r["id"] for r in listed["results"]] == [str(review.pk)]
    assert client_for(reader).get(f"{RV_URL}{review.pk}/").json()["permissions"]["actions"] == []
