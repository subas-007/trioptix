# ADR-0002 — Folder hierarchy via a closure table

- **Status:** Accepted, 2026-12-21. **Spec:** §6.1, §6.3. **Pack:** 03-Architecture §7.

## Context
The resolver (§6.3) has to expand a role assignment on a folder to all its descendants, on almost every request. Walking the tree recursively for each request is slow and hard to index.

## Decision
Keep a `FolderAncestor(ancestor, descendant, depth)` closure table that is updated in the same transaction as every Folder create or move. The resolver reads only this table. A recursive-CTE query stays in the tests as an **oracle**: the property test checks that the closure table equals the CTE result over randomized trees.

## Consequences
Descendant queries need one indexed join. Writes to Folder cost a little more. Moving a folder must rewrite its subtree's rows, which is covered by a test.
