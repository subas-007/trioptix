"""Executive overview (release 2, request 7): the four charts above the dashboard.

- risk trend: scenarios, rated and high (LG-21) per day, from RiskSnapshot rows for past days and
  live counts for today;
- vulnerability aging: open vulnerabilities by age band and severity;
- patch compliance: deployed share of the patches that apply, and how many are overdue;
- third-party tiers: active and onboarding vendors by criticality.

Every figure is over what the caller may view, narrowed to a folder's subtree when one is given. A
block is None when the caller may view none of its model anywhere, so the page leaves it out.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from typing import Any

from django.db.models import Sum

from core import clock, risk
from core.analytics import scoped, subtree_ids
from core.models import RiskScenario, RiskSnapshot, Vulnerability
from iam import rbac
from iam.models import Folder

RANGES = (30, 90, 180, 365)
DEFAULT_RANGE = 90
AGE_BANDS: tuple[tuple[str, int, int | None], ...] = (
    ("0_30", 0, 30),
    ("31_60", 31, 60),
    ("61_90", 61, 90),
    ("over_90", 91, None),
)
OPEN_VULNERABILITY = (
    Vulnerability.Status.UNDEFINED,
    Vulnerability.Status.POTENTIAL,
    Vulnerability.Status.EXPLOITABLE,
)
SEVERITIES = (
    Vulnerability.Severity.CRITICAL,
    Vulnerability.Severity.HIGH,
    Vulnerability.Severity.MEDIUM,
    Vulnerability.Severity.LOW,
)


def risk_counts(scenarios: Any) -> dict[Any, list[int]]:
    """Per IAM folder: [scenarios, rated, high] for the given scenarios."""
    out: dict[Any, list[int]] = defaultdict(lambda: [0, 0, 0])
    for s in scenarios.select_related("risk_assessment__risk_matrix"):
        row = out[s.risk_assessment.folder_id]
        row[0] += 1
        if s.current_level == risk.NOT_RATED:
            continue
        row[1] += 1
        threshold = risk.high_threshold(
            s.risk_assessment.risk_matrix.json_definition, s.risk_assessment.risk_tolerance
        )
        if threshold is not None and s.current_level >= threshold:
            row[2] += 1
    return out


def record_snapshots(today: datetime.date | None = None) -> int:
    """Write today's rows once a day (the first analytics request of the day); returns rows written."""
    day = today or clock.today()
    if RiskSnapshot.objects.filter(date=day).exists():
        return 0
    rows = [
        RiskSnapshot(date=day, folder_id=folder, scenarios=n, rated=rated, high=high)
        for folder, (n, rated, high) in risk_counts(RiskScenario.objects.all()).items()
    ]
    RiskSnapshot.objects.bulk_create(rows, ignore_conflicts=True)
    return len(rows)


def risk_trend(user: Any, folders: set[Any] | None, today: datetime.date, days: int) -> dict[str, Any] | None:
    allowed = rbac.allowed_folder_ids(user, "view_riskscenario")
    if not allowed:
        return None
    if folders is not None:
        allowed = allowed & folders
    start = today - datetime.timedelta(days=days)
    history = (
        RiskSnapshot.objects.filter(date__gte=start, date__lt=today, folder_id__in=allowed)
        .values("date")
        .annotate(s=Sum("scenarios"), r=Sum("rated"), h=Sum("high"))
        .order_by("date")
    )
    points = [
        {"date": row["date"].isoformat(), "scenarios": row["s"], "rated": row["r"], "high": row["h"]}
        for row in history
    ]
    live = risk_counts(scoped(user, RiskScenario, folders))
    totals = [sum(col) for col in zip(*live.values(), strict=True)] if live else [0, 0, 0]
    points.append({"date": today.isoformat(), "scenarios": totals[0], "rated": totals[1], "high": totals[2]})
    return {"days": days, "points": points}


def vulnerability_aging(user: Any, folders: set[Any] | None, today: datetime.date) -> dict[str, Any] | None:
    if not rbac.holds_permission_anywhere(user, "view_vulnerability"):
        return None
    bands = {key: {str(int(sev)): 0 for sev in SEVERITIES} for key, _, _ in AGE_BANDS}
    open_ = scoped(user, Vulnerability, folders).filter(
        status__in=OPEN_VULNERABILITY, severity__in=SEVERITIES
    )
    for detected, created, severity in open_.values_list("detected_at", "created_at", "severity"):
        age = (today - (detected or created.date())).days
        for key, low, high in AGE_BANDS:
            if age >= low and (high is None or age <= high):
                bands[key][str(severity)] += 1
                break
        else:  # detected in the future: counts as new
            bands[AGE_BANDS[0][0]][str(severity)] += 1
    return {
        "bands": [{"band": key, "by_severity": bands[key]} for key, _, _ in AGE_BANDS],
        "total": sum(sum(b.values()) for b in bands.values()),
    }


def patch_compliance(user: Any, folders: set[Any] | None, today: datetime.date) -> dict[str, Any] | None:
    from secops.models import Patch

    if not rbac.holds_permission_anywhere(user, "view_patch"):
        return None
    applicable = scoped(user, Patch, folders).exclude(status=Patch.Status.NOT_APPLICABLE)
    total = applicable.count()
    deployed = applicable.filter(status=Patch.Status.DEPLOYED).count()
    overdue = applicable.exclude(status=Patch.Status.DEPLOYED).filter(due_date__lt=today).count()
    return {
        "total": total,
        "deployed": deployed,
        "overdue": overdue,
        "pending": total - deployed - overdue,
        "compliance": round(100 * deployed / total) if total else None,
    }


def vendor_tiers(user: Any, folders: set[Any] | None) -> dict[str, Any] | None:
    from vendors.models import Vendor

    if not rbac.holds_permission_anywhere(user, "view_vendor"):
        return None
    qs = scoped(user, Vendor, folders).exclude(status=Vendor.Status.OFFBOARDED)
    counts = {tier: 0 for tier, _ in Vendor.Tier.choices}
    for tier in qs.values_list("criticality", flat=True):
        counts[tier] = counts.get(tier, 0) + 1
    return {"by_tier": counts, "total": sum(counts.values())}


def executive(user: Any, folder: Folder | None = None, days: int = DEFAULT_RANGE) -> dict[str, Any]:
    today = clock.today()
    record_snapshots(today)
    folders = subtree_ids(folder) if folder is not None else None
    return {
        "today": today.isoformat(),
        "risk_trend": risk_trend(user, folders, today, days),
        "vulnerability_aging": vulnerability_aging(user, folders, today),
        "patch_compliance": patch_compliance(user, folders, today),
        "vendor_tiers": vendor_tiers(user, folders),
    }
