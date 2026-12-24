"""Quantitative risk analysis in the FAIR style (Factor Analysis of Information Risk).

Risk is the probable frequency and probable magnitude of future loss. Each factor is estimated as a
range (minimum, most likely, maximum), modelled as a PERT distribution, and a Monte Carlo simulation
of many years gives the distribution of annual loss:

    loss event frequency (LEF) = threat event frequency (TEF) x vulnerability (share of threat events
                                 that become loss events), or LEF estimated directly
    loss per event             = primary loss + secondary loss (which happens with a probability)
    annual loss                = the sum of the losses of a Poisson(LEF) number of events

This module uses only these general concepts; it contains no text of The Open Group's standard.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Any

ITERATIONS = 10_000
MAX_FREQUENCY = 1_000.0  # events a year
MAX_MONEY = 1e13
CURVE_POINTS = 25
# Above this many events in a year, the year's total is drawn from its normal approximation (sum
# of many independent losses), which keeps a simulation of frequent events fast and accurate.
DIRECT_SUM_LIMIT = 50
STAGES = ("current", "residual")


@dataclass(frozen=True)
class Range:
    """An estimate: minimum, most likely and maximum."""

    low: float
    likely: float
    high: float

    @classmethod
    def of(cls, data: dict[str, Any]) -> Range:
        return cls(float(data["min"]), float(data["likely"]), float(data["max"]))

    @property
    def mean(self) -> float:
        return (self.low + 4 * self.likely + self.high) / 6

    @property
    def variance(self) -> float:
        return (self.mean - self.low) * (self.high - self.mean) / 7

    def sample(self, rng: random.Random) -> float:
        if self.high <= self.low:
            return self.low
        span = self.high - self.low
        alpha = 1 + 4 * (self.likely - self.low) / span
        beta = 1 + 4 * (self.high - self.likely) / span
        return self.low + rng.betavariate(alpha, beta) * span


def range_errors(data: Any, *, maximum: float, label: str) -> list[str]:
    """Readable problems with one min/likely/max estimate."""
    if not isinstance(data, dict) or set(data) != {"min", "likely", "max"}:
        return [f"{label}: give min, likely and max."]
    try:
        values = [float(data[k]) for k in ("min", "likely", "max")]
    except TypeError, ValueError:
        return [f"{label}: min, likely and max must be numbers."]
    if any(math.isnan(v) or v < 0 for v in values):
        return [f"{label}: values cannot be negative."]
    if not values[0] <= values[1] <= values[2]:
        return [f"{label}: min ≤ likely ≤ max."]
    if values[2] > maximum:
        return [f"{label}: max cannot be above {maximum:g}."]
    return []


def stage_errors(data: Any, stage: str) -> list[str]:
    if not isinstance(data, dict):
        return [f"{stage}: give the estimates as an object."]
    errors = []
    allowed = {"lef", "tef", "vulnerability", "primary_loss", "secondary_probability", "secondary_loss"}
    unknown = sorted(set(data) - allowed)
    if unknown:
        errors.append(f"{stage}: unknown field(s) {', '.join(unknown)}.")
    if "lef" in data:
        if "tef" in data or "vulnerability" in data:
            errors.append(f"{stage}: give either lef, or tef and vulnerability.")
        errors += range_errors(data["lef"], maximum=MAX_FREQUENCY, label=f"{stage}.lef")
    elif "tef" in data and "vulnerability" in data:
        errors += range_errors(data["tef"], maximum=MAX_FREQUENCY, label=f"{stage}.tef")
        errors += range_errors(data["vulnerability"], maximum=100, label=f"{stage}.vulnerability")
    else:
        errors.append(f"{stage}: give the loss event frequency (lef), or tef and vulnerability.")
    if "primary_loss" not in data:
        errors.append(f"{stage}: primary_loss is required.")
    else:
        errors += range_errors(data["primary_loss"], maximum=MAX_MONEY, label=f"{stage}.primary_loss")
    if ("secondary_probability" in data) != ("secondary_loss" in data):
        errors.append(f"{stage}: give both secondary_probability and secondary_loss, or neither.")
    elif "secondary_loss" in data:
        errors += range_errors(
            data["secondary_probability"], maximum=100, label=f"{stage}.secondary_probability"
        )
        errors += range_errors(data["secondary_loss"], maximum=MAX_MONEY, label=f"{stage}.secondary_loss")
    return errors


def _poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 30:  # normal approximation, accurate at this size
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    pos = (len(sorted_values) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def simulate(data: dict[str, Any], *, seed: int, iterations: int = ITERATIONS) -> dict[str, Any]:
    """The annual loss distribution for one stage's estimates (already validated)."""
    rng = random.Random(seed)  # noqa: S311 - a simulation, not security; seeded to be repeatable
    direct = "lef" in data
    lef = Range.of(data["lef"]) if direct else None
    tef = None if direct else Range.of(data["tef"])
    vuln = None if direct else Range.of(data["vulnerability"])
    primary = Range.of(data["primary_loss"])
    sec_p = Range.of(data["secondary_probability"]) if "secondary_loss" in data else None
    secondary = Range.of(data["secondary_loss"]) if "secondary_loss" in data else None

    # Moments of one event's loss, for years with very many events.
    p_mean = sec_p.mean / 100 if sec_p else 0.0
    ev_mean = primary.mean + (p_mean * secondary.mean if secondary else 0.0)
    ev_var = primary.variance
    if secondary:
        ev_var += p_mean * (secondary.variance + secondary.mean**2) - (p_mean * secondary.mean) ** 2

    def event_loss() -> float:
        loss = primary.sample(rng)
        if secondary and sec_p and rng.random() < sec_p.sample(rng) / 100:
            loss += secondary.sample(rng)
        return loss

    years: list[float] = []
    frequencies: list[float] = []
    for _ in range(iterations):
        freq = lef.sample(rng) if lef else tef.sample(rng) * vuln.sample(rng) / 100  # type: ignore[union-attr]
        frequencies.append(freq)
        events = _poisson(rng, freq)
        if events <= DIRECT_SUM_LIMIT:
            years.append(sum(event_loss() for _ in range(events)))
        else:
            years.append(max(0.0, rng.gauss(events * ev_mean, math.sqrt(events * ev_var))))
    years.sort()
    top = _percentile(years, 0.999) or years[-1] or 1.0
    curve = []
    for i in range(CURVE_POINTS + 1):
        x = top * i / CURVE_POINTS
        above = len(years) - _bisect_right(years, x)
        curve.append([round(x, 2), round(above / len(years), 4)])
    return {
        "mean": round(sum(years) / len(years), 2),
        "p10": round(_percentile(years, 0.10), 2),
        "p50": round(_percentile(years, 0.50), 2),
        "p90": round(_percentile(years, 0.90), 2),
        "p95": round(_percentile(years, 0.95), 2),
        "p99": round(_percentile(years, 0.99), 2),
        "max": round(years[-1], 2),
        "loss_year_probability": round(sum(1 for y in years if y > 0) / len(years), 4),
        "lef_mean": round(sum(frequencies) / len(frequencies), 4),
        "loss_per_event_mean": round(ev_mean, 2),
        "exceedance": curve,
    }


def _bisect_right(values: list[float], x: float) -> int:
    lo, hi = 0, len(values)
    while lo < hi:
        mid = (lo + hi) // 2
        if x < values[mid]:
            hi = mid
        else:
            lo = mid + 1
    return lo


def seed_for(scenario_id: Any, stage: str, data: dict[str, Any]) -> int:
    """Same scenario, stage and estimates: same results, every time."""
    text = f"{scenario_id}|{stage}|{sorted((k, sorted(v.items())) for k, v in data.items())}"
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def analyse(scenario_id: Any, inputs: dict[str, Any], currency: str) -> dict[str, Any]:
    """Validated inputs for one or both stages → the stored analysis, with results."""
    return {
        "currency": currency,
        "iterations": ITERATIONS,
        **{
            stage: {
                "inputs": inputs[stage],
                "results": simulate(inputs[stage], seed=seed_for(scenario_id, stage, inputs[stage])),
            }
            for stage in STAGES
            if inputs.get(stage)
        },
    }
