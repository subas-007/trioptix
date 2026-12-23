# ADR-0005 — ref_id generation uses max+1, not count+1

- **Status:** Accepted, 2026-12-21. **Spec:** §5. **Resolves:** OQ-06.

## Context
`count+1` reuses a number after a deletion (AC-1, AC-2, delete AC-1, and the next one is AC-2 again).

## Decision
For a blank ref_id, generate `<PREFIX>-<max(n)+1>` per (model, folder). Compute it under `select_for_update()` on the folder row inside the create transaction.

## Consequences
Numbers are never reused within a folder. A test with two concurrent threads must produce distinct ids (§14).
