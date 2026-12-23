# ADR-0007 — Half-up rounding everywhere

- **Status:** Accepted, 2026-12-21. **Spec:** §7.2–§7.4. **Resolves:** OQ-13.

## Context
Python's `round()` uses banker's rounding (`round(2.5) == 2`), while JavaScript's `Math.round(2.5) == 3`. Using both would make the backend values and the frontend previews disagree.

## Decision
The backend rounds with `Decimal.quantize(..., ROUND_HALF_UP)`. The frontend preview uses an equivalent half-up helper. Both are tested against the same JSON fixtures, including .5 cases.

## Consequences
Progress, percentages and scores match across layers. A lint or grep rule discourages a bare `round(` in `core/`.
