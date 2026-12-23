# ADR-0003 — Login throttle counters in the Django database cache

- **Status:** Accepted, 2026-12-21. **Spec:** §8.1. **Resolves:** OQ-16.

## Context
The login rule is 5 failures per 15 minutes per IP and email, then 429. Several gunicorn workers must share the counters, and R1 has no Redis.

## Decision
Use Django's `DatabaseCache` (`createcachetable`) as the cache backend that the login throttle uses.

## Consequences
The counters are shared and survive worker restarts, with no new service. The cost is a few DB writes per failed login. Switch to Redis in R2 if Huey brings it in.
