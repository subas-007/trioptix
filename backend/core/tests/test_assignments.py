"""AT-WF-* — assignments, state machine (LG-13) and the auditee edit gate (LG-04, ADR-0004)."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import grant
from core import assignments
from core.compliance import create_audit
from core.compliance_views import ASSIGNEE_FIELD_DENIED
from core.models import (
    Evidence,
    Perimeter,
    RequirementAssessment,
    RequirementAssignment,
)
from library import services
from library.models import Framework, StoredLibrary

pytestmark = pytest.mark.django_db

DEMO_URN = "urn:demo:risk:library:demo-security-baseline"
S = RequirementAssignment.Status
BASE = "/api/requirement-assignments/"


@pytest.fixture
def corp(make_domain: Any) -> Any:
    return make_domain("Corp")


@pytest.fixture
def audit(corp: Any) -> Any:
    services.import_library(StoredLibrary.objects.get(urn=DEMO_URN))
    perimeter = Perimeter.objects.create(name="Office", folder=corp)
    return create_audit({"name": "Q1", "perimeter": perimeter, "framework": Framework.objects.get()})


@pytest.fixture
def ras(audit: Any) -> list[RequirementAssessment]:
    found = list(
        RequirementAssessment.objects.filter(compliance_assessment=audit, requirement__assessable=True)
        .select_related("requirement")
        .order_by("requirement__order_id")
    )
    assert len(found) >= 4
    return found


@pytest.fixture
def analyst(corp: Any, make_user: Any) -> Any:
    user = make_user()
    grant(user, corp, "Analyst")
    return user


@pytest.fixture
def auditee(corp: Any, make_user: Any) -> Any:
    user = make_user()
    grant(user, corp, "Auditee")
    return user


def make_assignment(audit: Any, users: list[Any], items: list[Any], status: str = S.DRAFT) -> Any:
    assignment = RequirementAssignment.objects.create(
        compliance_assessment=audit, folder=audit.folder, status=status
    )
    assignment.assignees.set(users)
    assignment.requirement_assessments.set(items)
    return assignment


def assess(items: list[Any]) -> None:
    RequirementAssessment.objects.filter(pk__in=[ra.pk for ra in items]).update(result="compliant")


# --- the state machine: 30 cells (LG-13) -------------------------------------------------

ACTION_URLS = {
    "start": "start",
    "submit": "submit",
    "request_changes": "request-changes",
    "close": "close",
    "reopen": "reopen",
    "reopen_for_editing": "reopen-for-editing",
}
VALID = {
    (S.DRAFT, "start"): S.IN_PROGRESS,
    (S.IN_PROGRESS, "submit"): S.SUBMITTED,
    (S.CHANGES_REQUESTED, "submit"): S.SUBMITTED,
    (S.SUBMITTED, "request_changes"): S.CHANGES_REQUESTED,
    (S.SUBMITTED, "close"): S.CLOSED,
    (S.CLOSED, "reopen"): S.SUBMITTED,
    (S.IN_PROGRESS, "reopen_for_editing"): S.DRAFT,
    (S.SUBMITTED, "reopen_for_editing"): S.DRAFT,
    (S.CHANGES_REQUESTED, "reopen_for_editing"): S.DRAFT,
    (S.CLOSED, "reopen_for_editing"): S.DRAFT,
}
CELLS = [(state, action) for state in S.values for action in ACTION_URLS]


def test_matrix_has_30_cells_10_valid() -> None:
    assert len(CELLS) == 30 and len(VALID) == 10


@pytest.mark.parametrize(("state", "action"), CELLS)
def test_transition_cell(state, action, audit, ras, admin_user, admin_client):
    assignment = make_assignment(audit, [admin_user], ras[:2], status=state)
    assess(ras[:2])
    resp = admin_client.post(
        f"{BASE}{assignment.pk}/{ACTION_URLS[action]}/", {"notes": "Fix it"}, format="json"
    )
    expected = VALID.get((state, action))
    if expected is None:
        target = assignments.TRANSITIONS[action][0]
        assert resp.status_code == 409, resp.content
        assert resp.json() == {"detail": f"Invalid transition from {state} to {target}."}
        assignment.refresh_from_db()
        assert assignment.status == state and assignment.events.count() == 0
    else:
        assert resp.status_code == 200, resp.content
        assert resp.json()["status"] == expected
        event = assignment.events.get()
        assert event.event_type == expected and event.event_actor == admin_user
        assert event.event_notes == ("Fix it" if action == "request_changes" else "")


def test_full_cycle_writes_events_in_order(audit, ras, analyst, auditee, client_for):
    api = client_for(analyst)
    created = api.post(
        BASE,
        {
            "compliance_assessment": str(audit.pk),
            "assignees": [str(auditee.pk)],
            "requirement_assessments": [str(ras[0].pk), str(ras[1].pk)],
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["status"] == "draft" and body["folder"]["id"] == str(audit.folder_id)
    assert body["requirements_count"] == 2 and body["progress"] == 0
    pk = body["id"]
    assert api.post(f"{BASE}{pk}/start/").status_code == 200
    assess(ras[:2])
    assert client_for(auditee).post(f"{BASE}{pk}/submit/").status_code == 200
    assert (
        api.post(f"{BASE}{pk}/request-changes/", {"notes": "Add the policy"}, format="json").status_code
        == 200
    )
    mine = client_for(auditee).get(f"{BASE}mine/").json()
    assert [m["notes"] for m in mine] == ["Add the policy"] and mine[0]["progress"] == 100
    assert client_for(auditee).post(f"{BASE}{pk}/submit/").status_code == 200
    assert api.post(f"{BASE}{pk}/close/").status_code == 200
    events = api.get(f"{BASE}{pk}/events/").json()
    assert [e["event_type"] for e in events] == [
        "draft",
        "in_progress",
        "submitted",
        "changes_requested",
        "submitted",
        "closed",
    ]
    assert events[3]["event_notes"] == "Add the policy" and events[2]["event_actor"]["id"] == str(auditee.pk)


# --- preconditions (FR-ASG-04, 05) --------------------------------------------------------------


def test_submit_blocked_with_gaps_lists_ref_ids(audit, ras, admin_user, admin_client):
    assignment = make_assignment(audit, [admin_user], ras[:3], status=S.IN_PROGRESS)
    assess(ras[1:2])
    resp = admin_client.post(f"{BASE}{assignment.pk}/submit/")
    assert resp.status_code == 400
    assert resp.json() == {
        "detail": "All assigned requirements must be assessed before submission.",
        "missing": [assignments.label(ras[0]), assignments.label(ras[2])],
    }
    assignment.refresh_from_db()
    assert assignment.status == S.IN_PROGRESS and assignment.events.count() == 0


@pytest.mark.parametrize("notes", ["", "   ", "x" * 2001])
def test_request_changes_needs_notes(notes, audit, ras, admin_user, admin_client):
    assignment = make_assignment(audit, [admin_user], ras[:1], status=S.SUBMITTED)
    resp = admin_client.post(f"{BASE}{assignment.pk}/request-changes/", {"notes": notes}, format="json")
    assert resp.status_code == 400 and "notes" in resp.json()
    ok = admin_client.post(f"{BASE}{assignment.pk}/request-changes/", {"notes": "x" * 2000}, format="json")
    assert ok.status_code == 200


def test_start_needs_requirements_and_assignees(audit, ras, admin_user, admin_client):
    assignment = make_assignment(audit, [admin_user], ras[:1])
    assignment.requirement_assessments.clear()
    assert admin_client.post(f"{BASE}{assignment.pk}/start/").status_code == 400
    assignment.requirement_assessments.set(ras[:1])
    assignment.assignees.clear()
    assert admin_client.post(f"{BASE}{assignment.pk}/start/").status_code == 400


# --- composition, overlap, draft-only edits (FR-ASG-01, 02, 07) -----------------------------------


def _payload(audit: Any, users: list[Any], items: list[Any]) -> dict[str, Any]:
    return {
        "compliance_assessment": str(audit.pk),
        "assignees": [str(u.pk) for u in users],
        "requirement_assessments": [str(ra.pk) for ra in items],
    }


def test_create_validation(audit, ras, corp, admin_user, admin_client):
    post = lambda body: admin_client.post(BASE, body, format="json")  # noqa: E731
    assert "assignees" in post(_payload(audit, [], ras[:1])).json()
    assert "requirement_assessments" in post(_payload(audit, [admin_user], [])).json()
    section = RequirementAssessment.objects.filter(
        compliance_assessment=audit, requirement__assessable=False
    ).first()
    resp = post(_payload(audit, [admin_user], [section]))
    assert resp.status_code == 400 and "Sections cannot be assigned" in str(resp.json())
    other = create_audit(
        {"name": "Q2", "perimeter": Perimeter.objects.get(), "framework": Framework.objects.get()}
    )
    foreign = other.requirement_assessments.filter(requirement__assessable=True).first()
    resp = post(_payload(audit, [admin_user], [foreign]))
    assert resp.status_code == 400 and resp.json() == {"requirement_assessments": [assignments.OTHER_AUDIT]}


def test_overlap_lists_conflicts_and_ignores_closed(audit, ras, admin_user, admin_client):
    make_assignment(audit, [admin_user], ras[:2], status=S.IN_PROGRESS)
    resp = admin_client.post(BASE, _payload(audit, [admin_user], ras[1:3]), format="json")
    assert resp.status_code == 400
    assert resp.json() == {
        "requirement_assessments": [f"Already in an open assignment: {assignments.label(ras[1])}."]
    }
    closed = make_assignment(audit, [admin_user], ras[3:4], status=S.CLOSED)
    assert admin_client.post(BASE, _payload(audit, [admin_user], ras[3:4]), format="json").status_code == 201
    # Reopening the closed one would now overlap.
    resp = admin_client.post(f"{BASE}{closed.pk}/reopen/")
    assert resp.status_code == 400 and "requirement_assessments" in resp.json()


def test_edits_only_in_draft(audit, ras, admin_user, admin_client):
    assignment = make_assignment(audit, [admin_user], ras[:1])
    url = f"{BASE}{assignment.pk}/"
    resp = admin_client.patch(
        url, {"requirement_assessments": [str(ras[0].pk), str(ras[1].pk)]}, format="json"
    )
    assert resp.status_code == 200 and resp.json()["requirements_count"] == 2
    assert admin_client.patch(url, {"compliance_assessment": str(audit.pk)}, format="json").status_code == 200
    for state in (S.IN_PROGRESS, S.SUBMITTED, S.CHANGES_REQUESTED, S.CLOSED):
        RequirementAssignment.objects.filter(pk=assignment.pk).update(status=state)
        patch = admin_client.patch(url, {"assignees": [str(admin_user.pk)]}, format="json")
        assert patch.status_code == 409 and patch.json() == {"detail": assignments.EDIT_ONLY_DRAFT}
        assert admin_client.delete(url).status_code == 409
    RequirementAssignment.objects.filter(pk=assignment.pk).update(status=S.DRAFT)
    assert admin_client.delete(url).status_code == 204


# --- who may do what (LG-13 actor gate, ADR-0004) ------------------------------------------------


def test_actor_gates(audit, ras, corp, make_user, client_for, analyst, auditee):
    reader = make_user()
    grant(reader, corp, "Reader")
    outsider = make_user()
    assignment = make_assignment(audit, [auditee], ras[:1])
    url = f"{BASE}{assignment.pk}/"
    assert client_for(reader).get(url).status_code == 200
    assert (
        client_for(reader).post(BASE, _payload(audit, [auditee], ras[1:2]), format="json").status_code == 403
    )
    assert client_for(reader).post(f"{url}start/").status_code == 403
    assert client_for(outsider).get(url).status_code == 404
    # A draft is not shown to its assignees yet.
    assert client_for(auditee).get(url).status_code == 404
    assert client_for(analyst).post(f"{url}start/").status_code == 200
    detail = client_for(auditee).get(url).json()
    assert detail["permissions"]["actions"] == ["submit"] and detail["permissions"]["change"] is False
    assert client_for(auditee).post(f"{url}close/").status_code == 403
    assess(ras[:1])
    # Submit is for assignees only, even for a holder of the transition permission.
    resp = client_for(analyst).post(f"{url}submit/")
    assert resp.status_code == 403 and resp.json() == {"detail": assignments.ONLY_ASSIGNEES}
    assert client_for(auditee).get(url).json()["permissions"]["actions"] == ["submit"]
    assert client_for(auditee).post(f"{url}submit/").status_code == 200
    actions = client_for(analyst).get(url).json()["permissions"]["actions"]
    assert actions == ["request_changes", "close", "reopen_for_editing"]


def test_mine_lists_started_assignments_needing_attention_first(audit, ras, admin_user, auditee, client_for):
    make_assignment(audit, [auditee], ras[:1], status=S.DRAFT)
    first = make_assignment(audit, [auditee], ras[1:2], status=S.SUBMITTED)
    second = make_assignment(audit, [auditee], ras[2:3], status=S.CHANGES_REQUESTED)
    make_assignment(audit, [admin_user], ras[3:4], status=S.IN_PROGRESS)
    mine = client_for(auditee).get(f"{BASE}mine/").json()
    assert [m["id"] for m in mine] == [str(second.pk), str(first.pk)]
    assert mine[0]["compliance_assessment"]["id"] == str(audit.pk) and mine[0]["framework"]["str"]


# --- auditee edit gate on requirement assessments (LG-04) ----------------------------------------

RA_URL = "/api/requirement-assessments/{}/"


@pytest.mark.parametrize(
    ("state", "view", "edit"),
    [
        (S.DRAFT, 404, 404),
        (S.IN_PROGRESS, 200, 200),
        (S.SUBMITTED, 200, 403),
        (S.CHANGES_REQUESTED, 200, 200),
        (S.CLOSED, 200, 403),
    ],
)
def test_auditee_gate_by_assignment_state(state, view, edit, audit, ras, auditee, client_for):
    make_assignment(audit, [auditee], ras[:1], status=state)
    api = client_for(auditee)
    url = RA_URL.format(ras[0].pk)
    assert api.get(url).status_code == view
    assert api.patch(url, {"result": "compliant"}, format="json").status_code == edit


def test_auditee_fields_scope_and_lock(audit, ras, auditee, analyst, client_for):
    make_assignment(audit, [auditee], ras[:1], status=S.IN_PROGRESS)
    api = client_for(auditee)
    url = RA_URL.format(ras[0].pk)
    ok = api.patch(
        url,
        {"result": "partially_compliant", "observation": "Half done", "status": "in_progress"},
        format="json",
    )
    assert ok.status_code == 200, ok.content
    denied = api.patch(url, {"review_state": "accepted"}, format="json")
    assert denied.status_code == 403 and denied.json() == {"detail": ASSIGNEE_FIELD_DENIED}
    assert api.patch(url, {"eta": "2027-01-01"}, format="json").status_code == 403
    # Not assigned to them at all: not even visible (LG-04 row 6).
    assert api.get(RA_URL.format(ras[1].pk)).status_code == 404
    # Linking something they cannot view is the link gate's 400 (row 7).
    hidden = Evidence.objects.create(name="Secret", folder=audit.folder)
    link = api.patch(url, {"evidences": [str(hidden.pk)]}, format="json")
    assert link.status_code == 400 and link.json() == {"evidences": ["Object not found or not accessible."]}
    rights = api.get(url).json()["permissions"]
    assert (
        rights["change"] and rights["assignee_only"] and not rights["review"] and not rights["create_control"]
    )
    assert api.get(url).json()["assignment"]["status"] == "in_progress"
    # Analysts are not blocked by the assignment; they see it (FR-ASG-09).
    team = client_for(analyst).get(url).json()
    assert team["assignment"]["assignees"] == [str(auditee)] and team["permissions"]["assignee_only"] is False
    assert client_for(analyst).patch(url, {"review_state": "accepted"}, format="json").status_code == 200
    audit.is_locked = True
    audit.save()
    locked = api.patch(url, {"result": "compliant"}, format="json")
    assert locked.status_code == 403 and locked.json() == {"detail": "Audit is locked."}


def test_auditee_sees_only_assigned_audit_and_requirements(audit, ras, auditee, client_for):
    other = create_audit(
        {"name": "Q2", "perimeter": Perimeter.objects.get(), "framework": Framework.objects.get()}
    )
    api = client_for(auditee)
    assert api.get("/api/compliance-assessments/").json()["count"] == 0
    make_assignment(audit, [auditee], ras[1:3], status=S.IN_PROGRESS)
    listed = api.get("/api/compliance-assessments/").json()["results"]
    assert [a["id"] for a in listed] == [str(audit.pk)]
    assert api.get(f"/api/compliance-assessments/{other.pk}/").status_code == 404
    assert api.get("/api/requirement-assessments/").json()["count"] == 2
    tree = api.get(f"/api/compliance-assessments/{audit.pk}/tree/").json()

    def visible(items: list[dict[str, Any]]) -> list[str]:
        found = []
        for item in items:
            if item["assessment"] is not None:
                found.append(item["assessment"]["id"])
            found += visible(item["children"])
        return found

    assert sorted(visible(tree["children"])) == sorted([str(ras[1].pk), str(ras[2].pk)])
    # The team still sees the whole tree.


def test_auditee_evidence_on_assigned_items(audit, ras, auditee, client_for, tmp_path, settings):
    settings.ATTACHMENT_ROOT = tmp_path
    assignment = make_assignment(audit, [auditee], ras[:1], status=S.IN_PROGRESS)
    api = client_for(auditee)
    up = api.post(
        f"{RA_URL.format(ras[0].pk)}upload-evidence/",
        {"name": "Screenshot", "link": "https://example.test/proof"},
        format="multipart",
    )
    assert up.status_code == 201, up.content
    evidence_id = up.json()["id"]
    assert api.get(f"/api/evidences/{evidence_id}/").json()["permissions"]["add_revision"] is True
    rev = api.post(
        "/api/evidence-revisions/",
        {"evidence": evidence_id, "link": "https://example.test/v2"},
        format="multipart",
    )
    assert rev.status_code == 201, rev.content
    assert api.get("/api/evidence-revisions/").json()["count"] == 2
    # Outside the assignment's editable states, they keep read access only.
    RequirementAssignment.objects.filter(pk=assignment.pk).update(status=S.SUBMITTED)
    again = api.post(
        "/api/evidence-revisions/",
        {"evidence": evidence_id, "link": "https://example.test/v3"},
        format="multipart",
    )
    assert again.status_code == 403
    assert api.get(f"/api/evidences/{evidence_id}/").status_code == 200
    up2 = api.post(
        f"{RA_URL.format(ras[0].pk)}upload-evidence/",
        {"name": "Late", "link": "https://e.test/"},
        format="multipart",
    )
    assert up2.status_code == 403


def test_audit_move_carries_assignments(audit, ras, admin_user, admin_client, make_domain):
    assignment = make_assignment(audit, [admin_user], ras[:1])
    elsewhere = make_domain("Elsewhere")
    perimeter = Perimeter.objects.create(name="Lab", folder=elsewhere)
    resp = admin_client.patch(
        f"/api/compliance-assessments/{audit.pk}/", {"perimeter": str(perimeter.pk)}, format="json"
    )
    assert resp.status_code == 200, resp.content
    assignment.refresh_from_db()
    assert assignment.folder_id == elsewhere.pk


# --- the cross-audit list (docs/12 Compliance · Assignments, OQ-25) ----------------------------


def test_cross_audit_list_search_filters_and_scope(audit, ras, corp, make_domain, make_user, client_for):
    other_domain = make_domain("Other")
    other = create_audit(
        {
            "name": "Lab review",
            "perimeter": Perimeter.objects.create(name="Lab", folder=other_domain),
            "framework": Framework.objects.get(),
        }
    )
    other_ras = list(
        RequirementAssessment.objects.filter(compliance_assessment=other, requirement__assessable=True)
    )
    ann = make_user("ann.smith@example.test", first_name="Ann", last_name="Smith")
    bob = make_user("bob.smith@example.test", first_name="Bob", last_name="Smith")
    here = make_assignment(audit, [ann, bob], ras[:1], status=S.IN_PROGRESS)
    there = make_assignment(other, [bob], other_ras[:1])

    admin = make_user(superuser=True)
    api = client_for(admin)
    rows = api.get(BASE).json()
    assert {r["id"] for r in rows["results"]} == {str(here.pk), str(there.pk)}
    # Two matching assignees on one assignment still list it once.
    smith = api.get(BASE, {"search": "smith"}).json()
    assert smith["count"] == 2 and len({r["id"] for r in smith["results"]}) == 2
    assert [r["id"] for r in api.get(BASE, {"search": "ann"}).json()["results"]] == [str(here.pk)]
    assert [r["id"] for r in api.get(BASE, {"search": "lab rev"}).json()["results"]] == [str(there.pk)]
    assert [r["id"] for r in api.get(BASE, {"folder": str(other_domain.pk)}).json()["results"]] == [
        str(there.pk)
    ]
    ordered = api.get(BASE, {"ordering": "compliance_assessment__name"}).json()["results"]
    assert [r["compliance_assessment"]["str"] for r in ordered] == ["Lab review", "Q1"]

    # A reader of one domain sees only that domain's assignments, in the list and the export.
    reader = make_user()
    grant(reader, corp, "Reader")
    scoped = client_for(reader)
    assert [r["id"] for r in scoped.get(BASE).json()["results"]] == [str(here.pk)]
    csv = scoped.get(f"{BASE}export/csv/", {"search": "smith"})
    assert csv.status_code == 200
    body = b"".join(csv.streaming_content).decode()
    assert body.count("\n") == 2 and "Q1" in body and "Lab review" not in body
