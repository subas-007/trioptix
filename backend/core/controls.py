"""Applied-control rules (Spec §6.6, §7.9, §7.12; LG-14, LG-15)."""

from __future__ import annotations

import datetime
from typing import Any

from django.db import transaction
from django.db.models import Case, CharField, Q, Value, When
from django.db.models.functions import Lower

from core import clock
from core.models import AppliedControl
from core.services import next_ref_id

EFFORT_RANK = {"XS": 1, "S": 2, "M": 3, "L": 4, "XL": 5}
QUADRANTS = ("quick_win", "major_project", "questionable", "fill_in")
UPCOMING_DAYS = 30


def quadrant(effort: str | None, impact: int | None) -> str | None:
    """LG-14: the prioritisation quadrant, or None when effort or impact is missing."""
    e = EFFORT_RANK.get(effort or "")
    if e is None or impact is None:
        return None
    if impact >= 3:
        return "quick_win" if e <= 2 else "major_project"
    return "questionable" if e >= 4 else "fill_in"


def quadrant_expression() -> Case:
    """The same rule as `quadrant`, as SQL, so lists can filter on it."""
    low_effort = ["XS", "S"]
    high_effort = ["L", "XL"]
    has_both = Q(control_impact__isnull=False) & ~Q(effort="")
    return Case(
        When(has_both & Q(control_impact__gte=3, effort__in=low_effort), then=Value("quick_win")),
        When(has_both & Q(control_impact__gte=3), then=Value("major_project")),
        When(has_both & Q(effort__in=high_effort), then=Value("questionable")),
        When(has_both, then=Value("fill_in")),
        default=Value(None),
        output_field=CharField(),
    )


def is_overdue(eta: datetime.date | None, status: str, today: datetime.date | None = None) -> bool:
    """LG-15: eta strictly before today and not in a done status."""
    today = today or clock.today()
    return eta is not None and eta < today and status not in AppliedControl.DONE_STATUSES


def overdue_q(today: datetime.date | None = None) -> Q:
    today = today or clock.today()
    return Q(eta__lt=today) & ~Q(status__in=AppliedControl.DONE_STATUSES)


def upcoming_q(today: datetime.date | None = None) -> Q:
    today = today or clock.today()
    horizon = today + datetime.timedelta(days=UPCOMING_DAYS)
    return Q(eta__gte=today, eta__lte=horizon) & ~Q(status__in=AppliedControl.DONE_STATUSES)


def name_taken(folder_id: Any, name: str, exclude_pk: Any = None) -> bool:
    qs = AppliedControl.objects.annotate(lname=Lower("name")).filter(folder_id=folder_id, lname=name.lower())
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


def copy_name(control: AppliedControl) -> str:
    """`<name> (copy)`, then `(copy 2)`, … — the first one free in the folder."""
    base = f"{control.name} (copy)"
    candidate, n = base, 1
    while name_taken(control.folder_id, candidate):
        n += 1
        candidate = f"{control.name} (copy {n})"
    return candidate[:200]


@transaction.atomic
def create_control(data: dict[str, Any]) -> AppliedControl:
    """A new control with its ref_id (ADR-0005) and its many-to-many links."""
    many = {k: data.pop(k) for k in ("owner", "owner_teams", "filtering_labels", "evidences") if k in data}
    control = AppliedControl(**data)
    if not control.ref_id:
        control.ref_id = next_ref_id(AppliedControl, control.folder_id, AppliedControl.REF_ID_PREFIX)
    control.save()
    for name, values in many.items():
        getattr(control, name).set(values)
    return control


COPIED_FIELDS = (
    "description",
    "reference_control_id",
    "category",
    "csf_function",
    "status",
    "priority",
    "effort",
    "control_impact",
    "eta",
    "start_date",
    "expiry_date",
    "link",
    "cost",
    "progress_field",
    "observation",
)


@transaction.atomic
def duplicate(control: AppliedControl) -> AppliedControl:
    """FR-CTL-05: same folder and attributes, a new ref_id and a free name. Links to requirements stay
    with the original; owners and labels are copied."""
    data: dict[str, Any] = {f: getattr(control, f) for f in COPIED_FIELDS}
    data.update(folder_id=control.folder_id, name=copy_name(control))
    data["owner"] = list(control.owner.all())
    data["owner_teams"] = list(control.owner_teams.all())
    data["filtering_labels"] = list(control.filtering_labels.all())
    data["evidences"] = list(control.evidences.all())
    return create_control(data)


GAP_FIELDS = ("name", "description", "owner", "eta", "priority")


@transaction.atomic
def create_from_gap(folder: Any, link: Any, data: dict[str, Any]) -> AppliedControl:
    """§7.10: a `to_do` control in `folder`, linked through the `link` relation, in one transaction."""
    payload = {k: v for k, v in data.items() if k in GAP_FIELDS}
    control = create_control({**payload, "folder": folder, "status": AppliedControl.Status.TO_DO})
    link.add(control)
    return control
