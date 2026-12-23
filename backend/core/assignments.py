"""Requirement assignments: composition, overlap and the review state machine (Spec §6.5, §7.6, LG-13)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import transaction

from core.api import Conflict
from core.models import ComplianceAssessment, RequirementAssessment, RequirementAssignment
from iam.models import User

S = RequirementAssignment.Status

# action -> (target status, the states it may start from). Every other pair is a 409 (LG-13).
TRANSITIONS: dict[str, tuple[str, frozenset[str]]] = {
    "start": (S.IN_PROGRESS, frozenset({S.DRAFT})),
    "submit": (S.SUBMITTED, frozenset({S.IN_PROGRESS, S.CHANGES_REQUESTED})),
    "request_changes": (S.CHANGES_REQUESTED, frozenset({S.SUBMITTED})),
    "close": (S.CLOSED, frozenset({S.SUBMITTED})),
    "reopen": (S.SUBMITTED, frozenset({S.CLOSED})),
    "reopen_for_editing": (
        S.DRAFT,
        frozenset({S.IN_PROGRESS, S.SUBMITTED, S.CHANGES_REQUESTED, S.CLOSED}),
    ),
}
ASSIGNEE_ACTIONS = frozenset({"submit"})
HOLDER_ACTIONS = frozenset(TRANSITIONS) - ASSIGNEE_ACTIONS
NOTES_MAX = 2000

ASSIGNEES_REQUIRED = "An assignment needs at least one assignee."
REQUIREMENTS_REQUIRED = "Select at least one requirement."
OTHER_AUDIT = "Every requirement must belong to this audit."
SECTIONS_NOT_ASSIGNABLE = "Sections cannot be assigned: {}."
OVERLAP = "Already in an open assignment: {}."
EDIT_ONLY_DRAFT = "An assignment can be changed only while it is a draft."
SUBMIT_GAPS = "All assigned requirements must be assessed before submission."
NOTES_REQUIRED = "Say what needs to change."
ONLY_ASSIGNEES = "Only an assignee can submit this assignment."


def label(ra: RequirementAssessment) -> str:
    return ra.requirement.ref_id or ra.requirement.name or str(ra.pk)


def _labels(ras: Iterable[RequirementAssessment]) -> list[str]:
    return [label(ra) for ra in sorted(ras, key=lambda ra: ra.requirement.order_id)]


def overlapping(ras: Iterable[RequirementAssessment], exclude: Any = None) -> list[str]:
    """LG-13 overlap gate: requirements already in another assignment that is not closed."""
    ids = [ra.pk for ra in ras]
    open_links = RequirementAssignment.requirement_assessments.through.objects.filter(
        requirementassessment_id__in=ids
    ).exclude(requirementassignment__status=S.CLOSED)
    if exclude is not None:
        open_links = open_links.exclude(requirementassignment_id=exclude)
    busy = RequirementAssessment.objects.filter(
        pk__in=open_links.values("requirementassessment_id")
    ).select_related("requirement")
    return _labels(busy)


def composition_errors(
    audit: ComplianceAssessment, ras: Iterable[RequirementAssessment]
) -> dict[str, list[str]]:
    """LG-13 composition: same audit, assessable requirements only, at least one."""
    ras = list(ras)
    if not ras:
        return {"requirement_assessments": [REQUIREMENTS_REQUIRED]}
    if any(ra.compliance_assessment_id != audit.pk for ra in ras):
        return {"requirement_assessments": [OTHER_AUDIT]}
    sections = [ra for ra in ras if not ra.requirement.assessable]
    if sections:
        return {"requirement_assessments": [SECTIONS_NOT_ASSIGNABLE.format(", ".join(_labels(sections)))]}
    return {}


def target_of(action: str, current: str) -> str:
    """The state `action` leads to from `current`, or 409 (LG-13, 30 cells)."""
    target, sources = TRANSITIONS[action]
    if current not in sources:
        raise Conflict(f"Invalid transition from {current} to {target}.")
    return target


def missing_results(assignment: RequirementAssignment) -> list[str]:
    pending = assignment.requirement_assessments.filter(
        result=RequirementAssessment.Result.NOT_ASSESSED
    ).select_related("requirement")
    return _labels(pending)


def available_actions(assignment: RequirementAssignment, holder: bool, assignee: bool) -> list[str]:
    """Transitions this caller may try now, so the UI shows only valid buttons (§11.3 item 4)."""
    allowed = []
    for action, (_target, sources) in TRANSITIONS.items():
        may = assignee if action in ASSIGNEE_ACTIONS else holder
        if may and assignment.status in sources:
            allowed.append(action)
    return allowed


def record(assignment: RequirementAssignment, actor: User | None, notes: str = "") -> None:
    assignment.events.create(event_type=assignment.status, event_actor=actor, event_notes=notes)


def transition(
    assignment: RequirementAssignment, action: str, actor: User, notes: str = ""
) -> RequirementAssignment:
    """Guard order after permission: state (409) → preconditions (400) → apply + event, atomically."""
    from rest_framework.exceptions import ValidationError

    with transaction.atomic():
        locked = RequirementAssignment.objects.select_for_update().get(pk=assignment.pk)
        target = target_of(action, locked.status)
        notes = (notes or "").strip()
        if action == "start":
            if not locked.assignees.exists():
                raise ValidationError({"assignees": [ASSIGNEES_REQUIRED]})
            if not locked.requirement_assessments.exists():
                raise ValidationError({"requirement_assessments": [REQUIREMENTS_REQUIRED]})
        elif action == "submit":
            missing = missing_results(locked)
            if missing:
                raise ValidationError({"detail": SUBMIT_GAPS, "missing": missing})
        elif action == "request_changes":
            if not notes:
                raise ValidationError({"notes": [NOTES_REQUIRED]})
            if len(notes) > NOTES_MAX:
                raise ValidationError(
                    {"notes": [f"Ensure this field has no more than {NOTES_MAX} characters."]}
                )
        if locked.status == S.CLOSED:
            # Reopening must not make two open assignments share a requirement (FR-ASG-02).
            clash = overlapping(
                locked.requirement_assessments.select_related("requirement"), exclude=locked.pk
            )
            if clash:
                raise ValidationError({"requirement_assessments": [OVERLAP.format(", ".join(clash))]})
        locked.status = target
        locked.save(update_fields=["status", "updated_at"])
        record(locked, actor, notes if action == "request_changes" else "")
    return locked


def latest_notes(assignment: RequirementAssignment) -> str:
    """The reviewer's notes of the last change request, while changes are requested (§11.3 item 5)."""
    if assignment.status != S.CHANGES_REQUESTED:
        return ""
    event = assignment.events.filter(event_type=S.CHANGES_REQUESTED).order_by("-created_at").first()
    return event.event_notes if event else ""
