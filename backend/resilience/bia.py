"""R3-3 BIA rules: the checks on time points and impacts, the tolerable downtime and the gaps.

**Tolerable downtime.** Walk the rated time points in order. The maximum tolerable downtime is
the last point whose impact is still below the tolerance, once a later point reaches it:

- impacts 1 h → 1, 4 h → 2, 1 day → 3 with tolerance 3: **4 h**;
- the first rated point already at the tolerance: **0** (under the first point);
- no rated point reaches it: none (`not_reached`, tolerable beyond the last point);
- nothing rated, or no tolerance set: none (`not_rated`, `no_tolerance`).

Points that are not rated are skipped. Impact can't fall as an outage goes on, so rated impacts
must not decrease over time.

**Gaps.** For each recovery objective the asset has (RTO, RPO, MTD, in seconds), there is a gap
when the objective is longer than the tolerable downtime. Without a tolerable downtime there is
no gap.
"""

from __future__ import annotations

from typing import Any

from core.models import Asset

MAX_POINTS = 20
MIN_POINT = 60
MAX_POINT = 366 * 24 * 3600
OBJECTIVES = ("rto", "rpo", "mtd")

POINTS_INVALID = f"Give 1 to {MAX_POINTS} different time points, in seconds, between one minute and one year."
NOT_PRIMARY = "Choose a primary asset: a BIA rates the business's own assets."
ASSET_TAKEN = "This asset is already in the analysis."
DEPENDENCY_NOT_SUPPORTING = "Dependencies are supporting assets."
POINTS_IN_USE = "Remove the ratings at the points you take away first: {points}."
MATRIX_IMMUTABLE = "The risk matrix of an analysis cannot be changed."
PERIMETER_IMMUTABLE = "The perimeter of an analysis cannot be changed."
DECREASING = "Impact can't fall as an outage goes on: {later} is rated lower than {earlier}."


def impact_size(definition: dict[str, Any]) -> int:
    return len(definition.get("impact") or [])


def check_points(value: Any) -> list[int]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_POINTS:
        raise ValueError(POINTS_INVALID)
    if any(isinstance(p, bool) or not isinstance(p, int) for p in value):
        raise ValueError(POINTS_INVALID)
    points = sorted(set(value))
    if len(points) != len(value) or points[0] < MIN_POINT or points[-1] > MAX_POINT:
        raise ValueError(POINTS_INVALID)
    return points


def label(seconds: int) -> str:
    """1 h, 4 h, 1 day, 3 days, 1 week, 30 days…: the shortest exact unit."""
    for size, one, many in ((7 * 86400, "week", "weeks"), (86400, "day", "days")):
        if seconds % size == 0:
            n = seconds // size
            return f"{n} {one if n == 1 else many}"
    if seconds % 3600 == 0:
        return f"{seconds // 3600} h"
    if seconds % 60 == 0:
        return f"{seconds // 60} min"
    return f"{seconds} s"


def check_impacts(value: Any, points: list[int], size: int) -> dict[str, int]:
    """Clean a {"<seconds>": index} map: known points, indexes on the scale, never decreasing."""
    if not isinstance(value, dict):
        raise ValueError("Give the impacts as an object of time point → impact.")
    known = {str(p) for p in points}
    out: dict[str, int] = {}
    for key, raw in value.items():
        if str(key) not in known:
            raise ValueError(f"{key} is not one of the analysis's time points.")
        if raw is None or raw == -1:
            continue
        if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw < size:
            raise ValueError(f"Choose an impact between 0 and {size - 1}, or -1 for not rated.")
        out[str(key)] = raw
    previous: tuple[int, int] | None = None
    for p in points:
        if str(p) not in out:
            continue
        if previous is not None and out[str(p)] < previous[1]:
            raise ValueError(DECREASING.format(later=label(p), earlier=label(previous[0])))
        previous = (p, out[str(p)])
    return out


def tolerable_downtime(
    impacts: dict[str, int], points: list[int], tolerance: int | None
) -> tuple[int | None, str]:
    """(seconds, state); state is `reached`, `not_reached`, `not_rated` or `no_tolerance`."""
    if tolerance is None:
        return None, "no_tolerance"
    rated = [(p, impacts[str(p)]) for p in sorted(points) if str(p) in impacts]
    if not rated:
        return None, "not_rated"
    last_ok = 0
    for p, value in rated:
        if value >= tolerance:
            return last_ok, "reached"
        last_ok = p
    return None, "not_reached"


def objectives(asset: Asset) -> dict[str, int]:
    """The asset's recovery objectives that are set, in seconds."""
    raw = (asset.disaster_recovery_objectives or {}).get("objectives") or {}
    out: dict[str, int] = {}
    for kind in OBJECTIVES:
        value = (raw.get(kind) or {}).get("value")
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            out[kind] = value
    return out


def gaps(asset: Asset, tolerable: int | None) -> list[dict[str, Any]]:
    return [
        {"objective": kind, "seconds": seconds, "gap": tolerable is not None and seconds > tolerable}
        for kind, seconds in objectives(asset).items()
    ]
