# ADR-0006 — A single patchable clock

- **Status:** Accepted, 2026-12-21. **Spec:** §7.12, §14 (E2E-3). **Resolves:** OQ-08.

## Context
Overdue and expiry rules depend on "today". E2E-3 needs a date to change inside a running system.

## Decision
Every "today" or "now" in business code calls `core.clock.today()` / `core.clock.now()`. Unit tests patch it. An admin-only endpoint for setting the clock exists only when `E2E_CLOCK_ENABLED=True`, and production images never set that flag. The fallback for E2E-3 is to seed a control whose ETA is today and edit it to yesterday.

## Consequences
Date tests are deterministic. A CI grep can flag `date.today()` / `timezone.now()` outside `core/clock.py`.
